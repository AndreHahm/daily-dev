"""upstream and contribute, on local bare repositories: no network, and a stub gh."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from tests.fixtures import git, install_stubs, make_full_clone
from tests.install.conftest import install, load, save, tools  # noqa: F401 - the install fixtures, shared
from tests.uninstall.conftest import FULL, fallback_trash  # noqa: F401

FORK_URL = "https://github.com/someone/daily-dev.git"
CONTRIBUTE = "dd-contribute-daily-dev"
GH = """#!/bin/sh
echo "gh $*" >> "{log}"
case "$*" in
  *nameWithOwner*) echo "AndreHahm/daily-dev" ;;
  *owner.login*) echo "someone" ;;
  "pr create"*) cat > /dev/null; echo "https://github.com/AndreHahm/daily-dev/pull/1" ;;
  "api user"*) echo "someone" ;;
esac
"""


@pytest.fixture
def clone(home):
    return make_full_clone(home, ("dd-help", "dd-config", CONTRIBUTE))


@pytest.fixture
def upstream(tmp_path, clone):
    """The clone's origin: a bare repository standing in for upstream."""
    bare = tmp_path / "upstream.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(clone), str(bare)], check=True)
    git(clone, "remote", "add", "origin", str(bare))
    git(clone, "fetch", "-q", "origin")
    git(clone, "branch", "-q", "--set-upstream-to=origin/main")
    git(clone, "remote", "set-head", "origin", "main")
    return bare


@pytest.fixture
def fork(tmp_path, upstream, monkeypatch):
    """A bare fork that git reaches under its GitHub URL, through url.insteadOf in the environment."""
    bare = tmp_path / "fork.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(upstream), str(bare)], check=True)
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{bare}.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", FORK_URL)
    return bare


@pytest.fixture
def gh(tmp_path, monkeypatch, tools):  # noqa: F811
    log = tmp_path / "gh.log"
    folder = tmp_path / "gh-bin"
    folder.mkdir()
    (folder / "gh").write_text(GH.format(log=log), encoding="utf-8")
    (folder / "gh").chmod(0o755)
    install_stubs(tmp_path / "jq-bin", tmp_path / "jq.log", ("jq",))
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{tmp_path / 'jq-bin'}{os.pathsep}{os.environ['PATH']}")
    return log


@pytest.fixture
def installed(home, clone, upstream, install, gh, tmp_path, monkeypatch):  # noqa: F811
    code, out = install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out
    monkeypatch.chdir(tmp_path)
    return home


@pytest.fixture
def cli(run, tmp_path):
    counter = iter(range(1000))

    def call(*args: str, answers: dict | None = None):
        argv = [*args, "--json"]
        if answers is not None:
            path = tmp_path / f"answers-{next(counter)}.json"
            path.write_text(json.dumps(answers), encoding="utf-8")
            argv += ["--answers", str(path), "--confirm-user-answers"]
        result = run(*argv)
        return result.exit_code, json.loads(result.stdout)

    return call


def remotes(clone: Path) -> dict[str, str]:
    """The stored URLs; get-url would show the url.insteadOf rewrite the fork fixture sets."""
    return {name: git(clone, "config", "--get", f"remote.{name}.url") for name in git(clone, "remote").splitlines()}


def config(home: Path) -> dict:
    return load(home / ".daily-dev" / "config.json")


# upstream


def test_upstream_shows_the_mode_and_the_remotes(installed, clone, upstream, cli):
    code, out = cli("upstream")
    assert code == 0, out
    assert out["repoMode"] == "clone"
    [origin] = out["remotes"]
    assert (origin["name"], origin["url"], origin["defaultBranch"]) == ("origin", str(upstream), "main")
    assert (origin["ahead"], origin["behind"]) == (0, 0)


def test_clone_to_fork_and_back(installed, clone, upstream, fork, cli):
    assert CONTRIBUTE in config(installed)["claude"]["excludeSkills"]
    assert not (installed / ".claude" / "skills" / CONTRIBUTE).exists()
    code, out = cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
    assert code == 0, out
    assert remotes(clone) == {"origin": FORK_URL, "upstream": str(upstream)}
    assert out["remotes"]["before"] == {"origin": str(upstream)}
    shared = config(installed)
    assert shared["repoMode"] == "fork"
    for edition, folder in (("claude", ".claude/skills"), ("codex", ".agents/skills")):
        assert CONTRIBUTE not in shared[edition]["excludeSkills"]
        assert (installed / folder / CONTRIBUTE / "SKILL.md").is_file()
    assert f"Skill({CONTRIBUTE})" in load(installed / ".claude" / "settings.json")["permissions"]["allow"]

    code, out = cli("upstream", "mode", "clone")
    assert code == 0, out
    assert remotes(clone) == {"origin": str(upstream)}
    shared = config(installed)
    assert shared["repoMode"] == "clone"
    assert CONTRIBUTE in shared["claude"]["excludeSkills"]
    assert not (installed / ".claude" / "skills" / CONTRIBUTE).exists()
    assert f"Skill({CONTRIBUTE})" not in load(installed / ".claude" / "settings.json")["permissions"]["allow"]


def test_a_mode_switch_keeps_installed_in_step_with_the_contribute_skill(installed, clone, upstream, fork, cli):
    for edition in ("claude", "codex"):
        assert CONTRIBUTE not in config(installed)[edition]["installed"]["skills"]
    code, out = cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
    assert code == 0, out
    for edition in ("claude", "codex"):
        assert config(installed)[edition]["installed"]["skills"] == sorted(["dd-config", "dd-help", CONTRIBUTE])
    code, out = cli("upstream", "mode", "clone")
    assert code == 0, out
    for edition in ("claude", "codex"):
        assert config(installed)[edition]["installed"]["skills"] == ["dd-config", "dd-help"]


def test_the_fork_user_defaults_to_the_gh_login(installed, clone, fork, run):
    result = run("upstream", "mode", "fork", "--yes", "--json")
    assert result.exit_code == 0, result.stdout
    assert remotes(clone)["origin"] == FORK_URL


def test_a_customized_contribute_skill_stays_when_switching_back_to_clone(installed, fork, cli):
    cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
    skill = installed / ".claude" / "skills" / CONTRIBUTE / "SKILL.md"
    skill.write_text("mine\n", encoding="utf-8")
    code, out = cli("upstream", "mode", "clone")
    assert code == 0
    assert skill.read_text(encoding="utf-8") == "mine\n"
    assert any("you changed" in w for w in out["warnings"])


def test_clone_to_source_keeps_the_remotes(installed, clone, upstream, cli):
    code, out = cli("upstream", "mode", "source")
    assert code == 0, out
    assert remotes(clone) == {"origin": str(upstream)}
    assert config(installed)["repoMode"] == "source"
    assert (installed / ".claude" / "skills" / CONTRIBUTE).is_dir()


def test_a_dirty_clone_or_an_unreachable_fork_is_refused(installed, clone, cli, monkeypatch, tmp_path):
    (clone / "stray.txt").write_text("x\n", encoding="utf-8")
    code, out = cli("upstream", "mode", "source")
    assert code == 3
    assert "local changes" in out["problems"][0]["message"]
    (clone / "stray.txt").unlink()
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{tmp_path / 'missing.git'}.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", FORK_URL)
    code, out = cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
    assert code == 3
    assert "cannot reach the fork" in out["problems"][0]["message"]
    assert config(installed)["repoMode"] == "clone"


def test_a_dry_run_switch_changes_nothing(installed, clone, upstream, fork, cli):
    code, out = cli("upstream", "mode", "fork", "--dry-run", answers={"githubUser": "someone"})
    assert code == 0, out
    assert out["dryRun"] is True and out["changes"]
    assert remotes(clone) == {"origin": str(upstream)}
    assert config(installed)["repoMode"] == "clone"


def commit_upstream(tmp_path: Path, upstream: Path, name: str) -> str:
    work = tmp_path / f"work-{name}"
    subprocess.run(["git", "clone", "-q", str(upstream), str(work)], check=True)
    git(work, "config", "user.email", "t@example.invalid")
    git(work, "config", "user.name", "T")
    (work / f"{name}.txt").write_text(name, encoding="utf-8")
    git(work, "add", f"{name}.txt")
    git(work, "commit", "-q", "-m", name)
    git(work, "push", "-q", "origin", "main")
    return git(work, "rev-parse", "HEAD")


def test_sync_fast_forwards_a_fork_and_refuses_a_diverged_one(installed, clone, upstream, fork, cli, tmp_path):
    cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
    new = commit_upstream(tmp_path, upstream, "one")
    code, out = cli("upstream", "sync")
    assert code == 0, out
    assert git(clone, "rev-parse", "HEAD") == new
    assert git(fork, "rev-parse", "main") == new
    commit_upstream(tmp_path, upstream, "two")
    (clone / "local.txt").write_text("x", encoding="utf-8")
    git(clone, "add", "local.txt")
    git(clone, "commit", "-q", "-m", "local")
    code, out = cli("upstream", "sync")
    assert code == 3
    assert "cannot fast-forward" in out["problems"][0]["message"]


def test_sync_is_for_a_fork(installed, cli):
    code, out = cli("upstream", "sync")
    assert code == 3
    assert "is for a fork" in out["problems"][0]["message"]


# contribute


def test_status_lists_each_installed_skill_that_differs(installed, cli):
    skill = installed / ".claude" / "skills" / "dd-help"
    (skill / "SKILL.md").write_text("changed\n", encoding="utf-8")
    (skill / "extra.md").write_text("new\n", encoding="utf-8")
    code, out = cli("contribute", "status", "--edition", "claude")
    assert code == 0, out
    [install_] = out["installs"]
    [entry] = install_["skills"]
    assert (entry["name"], entry["added"], entry["changed"], entry["removed"]) == (
        "dd-help",
        ["extra.md"],
        ["SKILL.md"],
        [],
    )


def body(tmp_path: Path) -> str:
    path = tmp_path / "body.md"
    path.write_text("Why the change helps.\n", encoding="utf-8")
    return str(path)


def test_submit_in_fork_mode_commits_only_the_named_skill_and_opens_a_pr(installed, clone, fork, cli, gh, tmp_path):
    cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
    (clone / "claude" / "skills" / "dd-help" / "SKILL.md").write_text("fixed\n", encoding="utf-8")
    (clone / "codex" / "skills" / "dd-help" / "SKILL.md").write_text("fixed\n", encoding="utf-8")
    (clone / "claude" / "skills" / "dd-config" / "SKILL.md").write_text("unrelated\n", encoding="utf-8")
    args = (
        "contribute",
        "submit",
        "--skill",
        "dd-help",
        "--title",
        "Fix the help skill",
        "--body-file",
        body(tmp_path),
    )
    code, out = cli(*args)
    assert code == 4
    [question] = out["questions"]
    assert question["userOnly"] and "claude/skills/dd-help/SKILL.md" in question["text"]
    code, out = cli(*args, answers={"contribute.confirm": "submit"})
    assert code == 0, out
    branch = out["branch"]
    assert branch.startswith("improve/help-fix-the-help-skill")
    assert out["pullRequest"] == "https://github.com/AndreHahm/daily-dev/pull/1"
    files = git(fork, "show", "--name-only", "--format=", branch).splitlines()
    assert sorted(files) == ["claude/skills/dd-help/SKILL.md", "codex/skills/dd-help/SKILL.md"]
    assert git(clone, "branch", "--show-current") == "main"
    assert "claude/skills/dd-config/SKILL.md" in git(clone, "status", "--porcelain")
    assert "pr create --repo AndreHahm/daily-dev --base main --head someone:" + branch in gh.read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["../etc", "dd-nope", "help"])
def test_submit_refuses_a_name_that_is_not_a_clone_skill(installed, clone, fork, cli, tmp_path, name):
    cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
    code, out = cli("contribute", "submit", "--skill", name, "--title", "x", "--body-file", body(tmp_path))
    assert code == 2
    assert out["problems"][0]["code"] == "usage"


def test_submit_refuses_a_symlink_and_clone_mode(installed, clone, fork, cli, tmp_path):
    args = ("contribute", "submit", "--skill", "dd-help", "--title", "x", "--body-file", body(tmp_path))
    code, out = cli(*args)
    assert code == 3
    assert "needs a fork" in out["problems"][0]["message"]
    cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
    (clone / "claude" / "skills" / "dd-help" / "link.md").symlink_to("/etc/hostname")
    code, out = cli(*args, answers={"contribute.confirm": "submit"})
    assert code == 3
    assert "symbolic link" in out["problems"][0]["message"]


def test_submit_in_source_mode_pushes_and_leaves_the_installs_at_their_ref(installed, clone, upstream, cli, tmp_path):
    cli("upstream", "mode", "source")
    before = git(clone, "rev-parse", "HEAD")
    assert config(installed)["claude"]["ref"] == before
    (clone / "claude" / "skills" / "dd-help" / "SKILL.md").write_text("fixed\n", encoding="utf-8")
    args = ("contribute", "submit", "--skill", "dd-help", "--title", "Fix help", "--body-file", body(tmp_path))
    code, out = cli(*args, answers={"contribute.confirm": "submit"})
    assert code == 0, out
    head = git(clone, "rev-parse", "HEAD")
    assert git(upstream, "rev-parse", "main") == head != before
    assert config(installed)["claude"]["ref"] == before
    assert config(installed)["codex"]["ref"] == before
    assert not any(c["file"].endswith("config.json") for c in out["changes"])


def test_a_source_push_waits_while_upstream_has_new_commits(installed, clone, upstream, cli, tmp_path):
    cli("upstream", "mode", "source")
    other = commit_upstream(tmp_path, upstream, "other")
    (clone / "claude" / "skills" / "dd-help" / "SKILL.md").write_text("fixed\n", encoding="utf-8")
    args = ("contribute", "submit", "--skill", "dd-help", "--title", "Fix help", "--body-file", body(tmp_path))
    code, out = cli(*args, answers={"contribute.confirm": "submit"})
    assert code == 0, out
    assert out["heldBack"] is True
    assert git(upstream, "rev-parse", "main") == other
    assert git(clone, "rev-parse", "HEAD~1") == other
    # As daily-dev update would after bringing in the other commit.
    rec = config(installed)
    rec["claude"]["ref"] = rec["codex"]["ref"] = other
    save(installed / ".daily-dev" / "config.json", rec)
    code, out = cli("contribute", "submit", "--push-only")
    assert code == 0, out
    assert git(upstream, "rev-parse", "main") == git(clone, "rev-parse", "HEAD")
    assert config(installed)["claude"]["ref"] == other  # the push-only run moves no install either


# Regressions from review


def test_two_round_trips_keep_the_clone_tracking_upstream(installed, clone, upstream, fork, cli):
    for _ in range(2):
        code, out = cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
        assert code == 0, out
        code, out = cli("upstream", "mode", "clone")
        assert code == 0, out
    assert remotes(clone) == {"origin": str(upstream)}
    code, out = cli("upstream")
    [origin] = out["remotes"]
    assert (origin["ahead"], origin["behind"]) == (0, 0)
    assert git(clone, "rev-parse", "--abbrev-ref", "main@{upstream}") == "origin/main"


def test_a_failed_reconcile_is_finished_by_running_the_switch_again(installed, cli):
    folder = installed / ".agents" / "skills"
    folder.chmod(0o555)
    try:
        code, out = cli("upstream", "mode", "source")
        assert code == 3
        assert "again to finish" in out["problems"][0]["message"]
    finally:
        folder.chmod(0o755)
    code, out = cli("upstream", "mode", "source")
    assert code == 0, out
    assert (folder / CONTRIBUTE / "SKILL.md").is_file()


def test_sync_refuses_a_fork_branch_upstream_does_not_have(installed, clone, upstream, fork, cli, tmp_path):
    cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
    commit_upstream(tmp_path, fork, "fork-only")
    code, out = cli("upstream", "sync")
    assert code == 3
    assert "would not fast-forward" in out["problems"][0]["message"]


def fix_help(clone: Path) -> None:
    (clone / "claude" / "skills" / "dd-help" / "SKILL.md").write_text("fixed\n", encoding="utf-8")


def submit_args(tmp_path: Path, title: str = "Fix help") -> tuple[str, ...]:
    return ("contribute", "submit", "--skill", "dd-help", "--title", title, "--body-file", body(tmp_path))


def test_a_fork_pull_request_holds_only_the_skill_changes(installed, clone, upstream, fork, cli, tmp_path):
    cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
    (clone / "unrelated.txt").write_text("x\n", encoding="utf-8")
    git(clone, "add", "unrelated.txt")
    git(clone, "commit", "-q", "-m", "unrelated local")
    fix_help(clone)
    code, out = cli(*submit_args(tmp_path), answers={"contribute.confirm": "submit"})
    assert code == 0, out
    log = git(fork, "log", "--format=%s", f"main..{out['branch']}").splitlines()
    assert log == ["Fix help"]


def test_a_failed_fork_push_puts_the_changes_back(installed, clone, upstream, fork, cli, tmp_path):
    cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
    hook = fork / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho rejected >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    fix_help(clone)
    code, out = cli(*submit_args(tmp_path), answers={"contribute.confirm": "submit"})
    assert code == 3
    assert "back in the clone" in out["problems"][0]["message"]
    assert git(clone, "branch", "--show-current") == "main"
    assert (clone / "claude" / "skills" / "dd-help" / "SKILL.md").read_text(encoding="utf-8") == "fixed\n"
    assert git(clone, "branch", "--list", "improve/*") == ""


def test_a_source_rebase_conflict_is_undone(installed, clone, upstream, cli, tmp_path):
    cli("upstream", "mode", "source")
    work = tmp_path / "work-conflict"
    subprocess.run(["git", "clone", "-q", str(upstream), str(work)], check=True)
    git(work, "config", "user.email", "t@example.invalid")
    git(work, "config", "user.name", "T")
    (work / "claude" / "skills" / "dd-help" / "SKILL.md").write_text("theirs\n", encoding="utf-8")
    git(work, "commit", "-q", "-am", "theirs")
    git(work, "push", "-q", "origin", "main")
    fix_help(clone)
    code, out = cli(*submit_args(tmp_path), answers={"contribute.confirm": "submit"})
    assert code == 3
    assert "the rebase is undone" in out["problems"][0]["message"]
    assert not (clone / ".git" / "rebase-merge").exists() and not (clone / ".git" / "rebase-apply").exists()
    assert git(clone, "log", "-1", "--format=%s") == "Fix help"


def test_source_mode_refuses_other_changes_before_committing(installed, clone, cli, tmp_path):
    cli("upstream", "mode", "source")
    head = git(clone, "rev-parse", "HEAD")
    (clone / "stray.txt").write_text("x\n", encoding="utf-8")
    fix_help(clone)
    code, out = cli(*submit_args(tmp_path), answers={"contribute.confirm": "submit"})
    assert code == 3
    assert "other changes" in out["problems"][0]["message"]
    assert git(clone, "rev-parse", "HEAD") == head


def test_yes_cancels_a_submit(installed, clone, fork, run, tmp_path):
    run("upstream", "mode", "fork", "--yes", "--json")
    fix_help(clone)
    result = run(*submit_args(tmp_path), "--yes", "--json")
    assert result.exit_code == 0
    assert json.loads(result.stdout)["notes"] == ["Cancelled; nothing changed."]
    assert git(clone, "status", "--porcelain")


def test_push_only_takes_no_submit_options(installed, cli, tmp_path):
    cli("upstream", "mode", "source")
    code, out = cli("contribute", "submit", "--push-only", "--title", "x")
    assert code == 2
    assert "takes no --skill" in out["problems"][0]["message"]
    code, out = cli(*submit_args(tmp_path, "two\nlines"))
    assert code == 2
    assert "one line" in out["problems"][0]["message"]


def test_an_empty_fork_is_reachable(installed, clone, upstream, tmp_path, monkeypatch, cli):
    empty = tmp_path / "empty-fork.git"
    subprocess.run(["git", "init", "-q", "--bare", str(empty)], check=True)
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{empty}.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", FORK_URL)
    code, out = cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
    assert code == 0, out


def test_a_remote_rewrite_that_fails_partway_is_undone(installed, clone, upstream, fork, cli, monkeypatch):
    from daily_dev.core import gitops

    real = gitops.git

    def failing(args, cwd, **kw):
        if list(args[:2]) == ["remote", "add"]:
            raise gitops.GitError("simulated")
        return real(args, cwd, **kw)

    monkeypatch.setattr(gitops, "git", failing)
    code, out = cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
    assert code == 3
    assert "the remotes are as they were" in out["problems"][0]["message"]
    assert remotes(clone) == {"origin": str(upstream)}
    assert config(installed)["repoMode"] == "clone"


def test_a_file_edited_while_the_question_is_open_is_refused(installed, clone, fork, cli, tmp_path):
    from daily_dev.commands.contribute import submit_report
    from daily_dev.core.answers import Answers

    cli("upstream", "mode", "fork", answers={"githubUser": "someone"})
    skill = clone / "claude" / "skills" / "dd-help" / "SKILL.md"
    skill.write_text("first\n", encoding="utf-8")

    def ask(question):
        skill.write_text("edited while asking\n", encoding="utf-8")
        return "submit"

    answers = Answers(interactive=True, ask=ask)
    with pytest.raises(Exception, match="changed after the question"):
        submit_report(["dd-help"], "Fix help", Path(body(tmp_path)), answers, push_only=False, home=installed)
    assert git(clone, "branch", "--list", "improve/*") == ""
