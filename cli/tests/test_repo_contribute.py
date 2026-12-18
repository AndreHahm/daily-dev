"""repo and contribute, on local bare repositories: no network, and a stub gh."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from tests.fixtures import git, install_stubs, make_full_clone, publish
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
    bare = publish(clone, tmp_path / "upstream.git")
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


# repo


def test_repo_shows_the_mode_and_the_remotes(installed, clone, upstream, cli):
    code, out = cli("repo")
    assert code == 0, out
    assert out["repoMode"] == "clone"
    [origin] = out["remotes"]
    assert (origin["name"], origin["url"], origin["defaultBranch"]) == ("origin", str(upstream), "main")
    assert (origin["ahead"], origin["behind"]) == (0, 0)


def test_repo_counts_how_far_the_clone_is_ahead_and_behind(installed, clone, upstream, cli, run, tmp_path):
    commit_upstream(tmp_path, upstream, "theirs")
    commit_upstream(tmp_path, upstream, "theirs-again")
    git(clone, "fetch", "-q", "origin")
    (clone / "mine.txt").write_text("mine\n", encoding="utf-8")
    git(clone, "add", "mine.txt")
    git(clone, "commit", "-q", "-m", "mine")
    code, out = cli("repo")
    assert code == 0, out
    [origin] = out["remotes"]
    assert (origin["ahead"], origin["behind"]) == (1, 2)
    assert "1 ahead and 2 behind" in run("repo").stdout


def test_repo_without_a_clone_refuses_and_names_install(installed, clone, cli, tmp_path):
    clone.rename(tmp_path / "moved-clone")
    code, out = cli("repo")
    assert code == 3, out
    assert "does not exist; run daily-dev install" in out["problems"][0]["message"]


def test_repo_with_the_remote_out_of_reach_shows_the_last_fetch(installed, clone, upstream, cli, tmp_path):
    git(clone, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    code, out = cli("repo")
    assert code == 0, out
    [origin] = out["remotes"]
    assert (origin["url"], origin["defaultBranch"]) == (str(tmp_path / "gone.git"), "main"), "as last fetched"
    assert (origin["ahead"], origin["behind"]) == (0, 0)


def test_fork_to_source_and_source_to_clone(installed, clone, upstream, fork, cli):
    code, out = cli("repo", "mode", "fork", answers={"githubUser": "someone"})
    assert code == 0, out
    code, out = cli("repo", "mode", "source")
    assert code == 0, out
    assert remotes(clone) == {"origin": str(upstream)}, "source mode pushes to upstream as origin"
    assert config(installed)["repoMode"] == "source"
    assert (installed / ".claude" / "skills" / CONTRIBUTE / "SKILL.md").is_file()
    code, out = cli("repo", "mode", "clone")
    assert code == 0, out
    assert remotes(clone) == {"origin": str(upstream)}
    shared = config(installed)
    assert shared["repoMode"] == "clone" and CONTRIBUTE in shared["claude"]["excludeSkills"]
    assert not (installed / ".claude" / "skills" / CONTRIBUTE).exists()


def test_clone_to_fork_and_back(installed, clone, upstream, fork, cli):
    assert CONTRIBUTE in config(installed)["claude"]["excludeSkills"]
    assert not (installed / ".claude" / "skills" / CONTRIBUTE).exists()
    code, out = cli("repo", "mode", "fork", answers={"githubUser": "someone"})
    assert code == 0, out
    assert remotes(clone) == {"origin": FORK_URL, "upstream": str(upstream)}
    assert out["remotes"]["before"] == {"origin": str(upstream)}
    shared = config(installed)
    assert shared["repoMode"] == "fork"
    for edition, folder in (("claude", ".claude/skills"), ("codex", ".agents/skills")):
        assert CONTRIBUTE not in shared[edition]["excludeSkills"]
        assert (installed / folder / CONTRIBUTE / "SKILL.md").is_file()
    assert f"Skill({CONTRIBUTE})" in load(installed / ".claude" / "settings.json")["permissions"]["allow"]

    code, out = cli("repo", "mode", "clone")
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
    code, out = cli("repo", "mode", "fork", answers={"githubUser": "someone"})
    assert code == 0, out
    for edition in ("claude", "codex"):
        assert config(installed)[edition]["installed"]["skills"] == sorted(["dd-config", "dd-help", CONTRIBUTE])
    code, out = cli("repo", "mode", "clone")
    assert code == 0, out
    for edition in ("claude", "codex"):
        assert config(installed)[edition]["installed"]["skills"] == ["dd-config", "dd-help"]


def test_the_fork_user_defaults_to_the_gh_login(installed, clone, fork, run):
    result = run("repo", "mode", "fork", "--yes", "--json")
    assert result.exit_code == 0, result.stdout
    assert remotes(clone)["origin"] == FORK_URL


def test_a_customized_contribute_skill_stays_when_switching_back_to_clone(installed, fork, cli):
    cli("repo", "mode", "fork", answers={"githubUser": "someone"})
    skill = installed / ".claude" / "skills" / CONTRIBUTE / "SKILL.md"
    skill.write_text("mine\n", encoding="utf-8")
    code, out = cli("repo", "mode", "clone")
    assert code == 0
    assert skill.read_text(encoding="utf-8") == "mine\n"
    assert any("you changed" in w for w in out["warnings"])


def test_clone_to_source_keeps_the_remotes(installed, clone, upstream, cli):
    code, out = cli("repo", "mode", "source")
    assert code == 0, out
    assert remotes(clone) == {"origin": str(upstream)}
    assert config(installed)["repoMode"] == "source"
    assert (installed / ".claude" / "skills" / CONTRIBUTE).is_dir()


def test_a_dirty_clone_or_an_unreachable_fork_is_refused(installed, clone, cli, monkeypatch, tmp_path):
    (clone / "stray.txt").write_text("x\n", encoding="utf-8")
    code, out = cli("repo", "mode", "source")
    assert code == 3
    assert "local changes" in out["problems"][0]["message"]
    (clone / "stray.txt").unlink()
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{tmp_path / 'missing.git'}.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", FORK_URL)
    code, out = cli("repo", "mode", "fork", answers={"githubUser": "someone"})
    assert code == 3
    assert "cannot reach the fork" in out["problems"][0]["message"]
    assert config(installed)["repoMode"] == "clone"


def test_a_dry_run_switch_changes_nothing(installed, clone, upstream, fork, cli):
    code, out = cli("repo", "mode", "fork", "--dry-run", answers={"githubUser": "someone"})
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
    cli("repo", "mode", "fork", answers={"githubUser": "someone"})
    new = commit_upstream(tmp_path, upstream, "one")
    code, out = cli("repo", "sync")
    assert code == 0, out
    assert git(clone, "rev-parse", "HEAD") == new
    assert git(fork, "rev-parse", "main") == new
    commit_upstream(tmp_path, upstream, "two")
    (clone / "local.txt").write_text("x", encoding="utf-8")
    git(clone, "add", "local.txt")
    git(clone, "commit", "-q", "-m", "local")
    code, out = cli("repo", "sync")
    assert code == 3
    assert "cannot fast-forward" in out["problems"][0]["message"]


def test_sync_is_for_a_fork(installed, cli):
    code, out = cli("repo", "sync")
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
    cli("repo", "mode", "fork", answers={"githubUser": "someone"})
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
    cli("repo", "mode", "fork", answers={"githubUser": "someone"})
    code, out = cli("contribute", "submit", "--skill", name, "--title", "x", "--body-file", body(tmp_path))
    assert code == 2
    assert out["problems"][0]["code"] == "usage"


def test_submit_refuses_a_symlink(installed, clone, fork, cli, tmp_path):
    args = ("contribute", "submit", "--skill", "dd-help", "--title", "x", "--body-file", body(tmp_path))
    cli("repo", "mode", "fork", answers={"githubUser": "someone"})
    (clone / "claude" / "skills" / "dd-help" / "link.md").symlink_to("/etc/hostname")
    code, out = cli(*args, answers={"contribute.confirm": "submit"})
    assert code == 3
    assert "symbolic link" in out["problems"][0]["message"]


def test_submit_in_source_mode_pushes_and_leaves_the_installs_at_their_ref(installed, clone, upstream, cli, tmp_path):
    cli("repo", "mode", "source")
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
    assert any(
        "the change arrives with the next release" in note and f"daily-dev update --to {head}" in note
        for note in out["notes"]
    ), out["notes"]


def test_a_source_push_waits_while_upstream_has_new_commits(installed, clone, upstream, cli, tmp_path):
    cli("repo", "mode", "source")
    other = commit_upstream(tmp_path, upstream, "other")
    (clone / "claude" / "skills" / "dd-help" / "SKILL.md").write_text("fixed\n", encoding="utf-8")
    args = ("contribute", "submit", "--skill", "dd-help", "--title", "Fix help", "--body-file", body(tmp_path))
    code, out = cli(*args, answers={"contribute.confirm": "submit"})
    assert code == 0, out
    assert out["heldBack"] is True
    assert f"daily-dev update --to {git(clone, 'rev-parse', 'HEAD')}" in out["notes"][0]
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
        code, out = cli("repo", "mode", "fork", answers={"githubUser": "someone"})
        assert code == 0, out
        code, out = cli("repo", "mode", "clone")
        assert code == 0, out
    assert remotes(clone) == {"origin": str(upstream)}
    code, out = cli("repo")
    [origin] = out["remotes"]
    assert (origin["ahead"], origin["behind"]) == (0, 0)
    assert git(clone, "rev-parse", "--abbrev-ref", "main@{upstream}") == "origin/main"


def test_a_failed_reconcile_is_finished_by_running_the_switch_again(installed, cli):
    folder = installed / ".agents" / "skills"
    folder.chmod(0o555)
    try:
        code, out = cli("repo", "mode", "source")
        assert code == 3
        assert "again to finish" in out["problems"][0]["message"]
    finally:
        folder.chmod(0o755)
    code, out = cli("repo", "mode", "source")
    assert code == 0, out
    assert (folder / CONTRIBUTE / "SKILL.md").is_file()


def test_sync_refuses_a_fork_branch_upstream_does_not_have(installed, clone, upstream, fork, cli, tmp_path):
    cli("repo", "mode", "fork", answers={"githubUser": "someone"})
    commit_upstream(tmp_path, fork, "fork-only")
    code, out = cli("repo", "sync")
    assert code == 3
    assert "would not fast-forward" in out["problems"][0]["message"]


def fix_help(clone: Path) -> None:
    (clone / "claude" / "skills" / "dd-help" / "SKILL.md").write_text("fixed\n", encoding="utf-8")


def submit_args(tmp_path: Path, title: str = "Fix help") -> tuple[str, ...]:
    return ("contribute", "submit", "--skill", "dd-help", "--title", title, "--body-file", body(tmp_path))


def test_a_fork_pull_request_holds_only_the_skill_changes(installed, clone, upstream, fork, cli, tmp_path):
    cli("repo", "mode", "fork", answers={"githubUser": "someone"})
    (clone / "unrelated.txt").write_text("x\n", encoding="utf-8")
    git(clone, "add", "unrelated.txt")
    git(clone, "commit", "-q", "-m", "unrelated local")
    fix_help(clone)
    code, out = cli(*submit_args(tmp_path), answers={"contribute.confirm": "submit"})
    assert code == 0, out
    log = git(fork, "log", "--format=%s", f"main..{out['branch']}").splitlines()
    assert log == ["Fix help"]


def test_a_failed_fork_push_puts_the_changes_back(installed, clone, upstream, fork, cli, tmp_path):
    cli("repo", "mode", "fork", answers={"githubUser": "someone"})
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
    cli("repo", "mode", "source")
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
    cli("repo", "mode", "source")
    head = git(clone, "rev-parse", "HEAD")
    (clone / "stray.txt").write_text("x\n", encoding="utf-8")
    fix_help(clone)
    code, out = cli(*submit_args(tmp_path), answers={"contribute.confirm": "submit"})
    assert code == 3
    assert "other changes" in out["problems"][0]["message"]
    assert git(clone, "rev-parse", "HEAD") == head


def test_yes_cancels_a_submit(installed, clone, fork, run, tmp_path):
    run("repo", "mode", "fork", "--yes", "--json")
    fix_help(clone)
    result = run(*submit_args(tmp_path), "--yes", "--json")
    assert result.exit_code == 0
    assert json.loads(result.stdout)["notes"] == ["Cancelled; nothing changed."]
    assert git(clone, "status", "--porcelain")


def test_push_only_takes_no_submit_options(installed, cli, tmp_path):
    cli("repo", "mode", "source")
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
    code, out = cli("repo", "mode", "fork", answers={"githubUser": "someone"})
    assert code == 0, out


def test_a_remote_rewrite_that_fails_partway_is_undone(installed, clone, upstream, fork, cli, monkeypatch):
    from daily_dev.core import gitops

    real = gitops.git

    def failing(args, cwd, **kw):
        if list(args[:2]) == ["remote", "add"]:
            raise gitops.GitError("simulated")
        return real(args, cwd, **kw)

    monkeypatch.setattr(gitops, "git", failing)
    code, out = cli("repo", "mode", "fork", answers={"githubUser": "someone"})
    assert code == 3
    assert "the remotes are as they were" in out["problems"][0]["message"]
    assert remotes(clone) == {"origin": str(upstream)}
    assert config(installed)["repoMode"] == "clone"


def test_a_file_edited_while_the_question_is_open_is_refused(installed, clone, fork, cli, tmp_path):
    from daily_dev.commands.contribute import submit_report
    from daily_dev.core.answers import Answers

    cli("repo", "mode", "fork", answers={"githubUser": "someone"})
    skill = clone / "claude" / "skills" / "dd-help" / "SKILL.md"
    skill.write_text("first\n", encoding="utf-8")

    def ask(question):
        skill.write_text("edited while asking\n", encoding="utf-8")
        return "submit"

    answers = Answers(interactive=True, ask=ask)
    with pytest.raises(Exception, match="changed after the question"):
        submit_report(["dd-help"], "Fix help", Path(body(tmp_path)), answers, push_only=False, home=installed)
    assert git(clone, "branch", "--list", "improve/*") == ""


# The rename


@pytest.mark.parametrize("args", [("upstream",), ("upstream", "mode", "fork"), ("upstream", "sync")])
def test_upstream_is_an_unknown_command(run, args):
    result = run(*args)
    assert result.exit_code == 2
    assert "No such command 'upstream'" in result.stderr


def test_repo_without_json_prints_the_mode_and_remotes(installed, upstream, run):
    result = run("repo")
    assert result.exit_code == 0, result.stdout
    assert "Repo mode: clone" in result.stdout and str(upstream) in result.stdout


# contribute status against the install's ref


def advance_clone(clone: Path, name: str = "dd-help") -> str:
    """A newer upstream commit in the clone that changes a skill, as a pull would bring it."""
    for edition in ("claude", "codex"):
        (clone / edition / "skills" / name / "SKILL.md").write_text("newer upstream\n", encoding="utf-8")
    git(clone, "commit", "-q", "-am", "newer upstream")
    return git(clone, "rev-parse", "HEAD")


def test_status_does_not_show_a_newer_clone_as_the_users_edit(installed, clone, cli):
    ref = config(installed)["claude"]["ref"]
    assert advance_clone(clone) != ref
    code, out = cli("contribute", "status", "--edition", "claude")
    assert code == 0, out
    [install_] = out["installs"]
    assert install_["ref"] == ref and install_["skills"] == []
    assert out["warnings"] == []
    skill = installed / ".claude" / "skills" / "dd-help" / "SKILL.md"
    skill.write_text("my fix\n", encoding="utf-8")
    code, out = cli("contribute", "status", "--edition", "claude")
    [entry] = out["installs"][0]["skills"]
    assert (entry["name"], entry["changed"]) == ("dd-help", ["SKILL.md"])
    assert entry["base"] == str(installed / ".daily-dev" / "trees" / ref / "claude" / "skills" / "dd-help")
    assert entry["clone"] == str(clone / "claude" / "skills" / "dd-help")


def test_status_without_a_usable_ref_compares_with_the_clone_and_warns(installed, clone, cli):
    advance_clone(clone)
    rec = config(installed)
    rec["claude"]["ref"] = "0" * 40
    save(installed / ".daily-dev" / "config.json", rec)
    code, out = cli("contribute", "status", "--edition", "claude")
    assert code == 0, out
    [install_] = out["installs"]
    assert install_["ref"] is None
    assert [s["name"] for s in install_["skills"]] == ["dd-help"]
    assert any("compares it with the clone" in w and "records a release" in w for w in out["warnings"])
    rec["claude"]["ref"] = "v0.1.0"
    save(installed / ".daily-dev" / "config.json", rec)
    code, out = cli("contribute", "status", "--edition", "claude")
    assert code == 0, out
    assert any("v0.1.0, which is not a commit" in w for w in out["warnings"]), out["warnings"]
    del rec["claude"]["ref"]  # a User record without a ref is an unfinished install, which status leaves out
    save(installed / ".daily-dev" / "config.json", rec)
    code, out = cli("contribute", "status", "--edition", "claude")
    assert code == 0, out
    assert out["installs"] == []


def test_status_of_a_link_mode_install_compares_with_the_clone(installed, clone, cli):
    rec = config(installed)
    rec["claude"]["linkSkills"] = True
    save(installed / ".daily-dev" / "config.json", rec)
    advance_clone(clone)
    code, out = cli("contribute", "status", "--edition", "claude")
    assert code == 0, out
    [install_] = out["installs"]
    assert install_["ref"] is None and out["warnings"] == []
    [entry] = install_["skills"]
    assert entry["name"] == "dd-help" and entry["base"] == entry["clone"]


# contribute submit --dry-run


def clone_state(clone: Path) -> tuple[str, str, str, str]:
    """The clone's refs, index, working tree, and remotes."""
    return (
        git(clone, "for-each-ref", "--format=%(refname) %(objectname)"),
        git(clone, "ls-files", "--stage"),
        git(clone, "status", "--porcelain"),
        git(clone, "remote", "-v"),
    )


def gh_calls(log: Path) -> str:
    return log.read_text(encoding="utf-8") if log.exists() else ""


def test_a_fork_dry_run_lists_the_submit_and_changes_nothing(installed, clone, fork, cli, gh, tmp_path):
    cli("repo", "mode", "fork", answers={"githubUser": "someone"})
    fix_help(clone)
    before, calls, forked = clone_state(clone), gh_calls(gh), git(fork, "for-each-ref")
    code, out = cli(*submit_args(tmp_path), "--dry-run")
    assert code == 4 and [q["id"] for q in out["questions"]] == ["contribute.confirm"], "asked as the real run asks"
    code, out = cli(*submit_args(tmp_path), "--dry-run", answers={"contribute.confirm": "cancel"})
    assert code == 0 and out["notes"] == ["Cancelled; nothing changed."], out
    code, out = cli(*submit_args(tmp_path), "--dry-run", answers={"contribute.confirm": "submit"})
    assert code == 0, out
    assert out["dryRun"] is True and out["changes"] == []
    assert out["files"] == ["claude/skills/dd-help/SKILL.md"]
    assert "SKILL.md" in out["diffStat"]
    assert out["branch"].startswith("improve/help-fix-help") and out["title"] == "Fix help"
    assert clone_state(clone) == before
    assert gh_calls(gh) == calls
    assert git(fork, "for-each-ref") == forked


def test_a_source_dry_run_names_the_base_branch(installed, clone, upstream, cli, tmp_path):
    cli("repo", "mode", "source")
    fix_help(clone)
    before, published = clone_state(clone), git(upstream, "rev-parse", "main")
    code, out = cli(*submit_args(tmp_path), "--dry-run")
    assert code == 4 and [q["id"] for q in out["questions"]] == ["contribute.confirm"], "asked as the real run asks"
    code, out = cli(*submit_args(tmp_path), "--dry-run", answers={"contribute.confirm": "submit"})
    assert code == 0, out
    assert out["branch"] == "main" and out["files"] == ["claude/skills/dd-help/SKILL.md"]
    assert clone_state(clone) == before and git(upstream, "rev-parse", "main") == published


def test_a_clone_mode_dry_run_offers_the_switch_without_making_it(installed, clone, upstream, cli, gh, tmp_path):
    fix_help(clone)
    before, calls = clone_state(clone), gh_calls(gh)
    code, out = cli(*submit_args(tmp_path), "--dry-run")
    assert code == 0, out
    assert any("make the clone a fork" in n for n in out["notes"]), out["notes"]
    assert out["branch"].startswith("improve/help-fix-help") and out["title"] == "Fix help"
    assert out["files"] == ["claude/skills/dd-help/SKILL.md"] and "SKILL.md" in out["diffStat"]
    assert config(installed)["repoMode"] == "clone"
    assert clone_state(clone) == before and gh_calls(gh) == calls


def test_a_push_only_dry_run_pushes_nothing(installed, clone, upstream, cli, tmp_path):
    cli("repo", "mode", "source")
    fix_help(clone)
    git(clone, "commit", "-q", "-am", "Fix help")
    published = git(upstream, "rev-parse", "main")
    code, out = cli("contribute", "submit", "--push-only", "--dry-run")
    assert code == 0, out
    assert out["heldBack"] is False and "Would push 1 commit" in out["notes"][0]
    assert git(upstream, "rev-parse", "main") == published


# contribute submit in clone mode


def test_clone_mode_submit_asks_to_make_the_clone_a_fork(installed, clone, upstream, fork, cli, tmp_path):
    fix_help(clone)
    code, out = cli(*submit_args(tmp_path))
    assert code == 4
    [question] = out["questions"]
    assert question["id"] == "contribute.fork" and question["userOnly"]
    code, out = cli(*submit_args(tmp_path), answers={"contribute.fork": "fork"})
    assert code == 4
    assert [q["id"] for q in out["questions"]] == ["githubUser"]
    assert config(installed)["repoMode"] == "clone"


def test_clone_mode_submit_switches_to_a_fork_and_opens_the_pr(installed, clone, upstream, fork, cli, gh, tmp_path):
    fix_help(clone)
    answers = {"contribute.fork": "fork", "githubUser": "someone", "contribute.confirm": "submit"}
    code, out = cli(*submit_args(tmp_path), answers=answers)
    assert code == 0, out
    assert remotes(clone) == {"origin": FORK_URL, "upstream": str(upstream)}
    assert config(installed)["repoMode"] == "fork"
    assert (installed / ".claude" / "skills" / CONTRIBUTE / "SKILL.md").is_file()
    assert out["switched"]["from"] == "clone" and out["switched"]["to"] == "fork"
    assert out["pullRequest"] == "https://github.com/AndreHahm/daily-dev/pull/1"
    assert git(fork, "show", "--name-only", "--format=", out["branch"]).splitlines() == [
        "claude/skills/dd-help/SKILL.md"
    ]
    assert "Switched the repo mode from clone to fork" in out["notes"][0]
    assert git(clone, "branch", "--show-current") == "main" and git(clone, "status", "--porcelain") == ""


def test_clone_mode_submit_cancelled_after_the_offer_switches_nothing(installed, clone, upstream, fork, cli, tmp_path):
    fix_help(clone)
    answers = {"contribute.fork": "fork", "githubUser": "someone", "contribute.confirm": "cancel"}
    code, out = cli(*submit_args(tmp_path), answers=answers)
    assert code == 0, out
    assert remotes(clone) == {"origin": str(upstream)} and config(installed)["repoMode"] == "clone"


def test_clone_mode_submit_refuses_on_no_and_on_yes(installed, clone, upstream, fork, cli, run, tmp_path):
    fix_help(clone)
    code, out = cli(*submit_args(tmp_path), answers={"contribute.fork": "stop"})
    assert code == 3
    assert "daily-dev repo mode fork" in out["problems"][0]["message"]
    result = run(*submit_args(tmp_path), "--yes", "--json")
    assert result.exit_code == 3
    assert "daily-dev repo mode fork" in json.loads(result.stdout)["problems"][0]["message"]
    assert remotes(clone) == {"origin": str(upstream)} and config(installed)["repoMode"] == "clone"
    assert git(clone, "branch", "--list", "improve/*") == ""


def test_the_switch_still_refuses_other_local_changes(installed, clone, upstream, fork, cli, tmp_path):
    fix_help(clone)
    (clone / "stray.txt").write_text("x\n", encoding="utf-8")
    answers = {"contribute.fork": "fork", "githubUser": "someone", "contribute.confirm": "submit"}
    code, out = cli(*submit_args(tmp_path), answers=answers)
    assert code == 3
    assert "stray.txt" in out["problems"][0]["message"]
    assert remotes(clone) == {"origin": str(upstream)} and config(installed)["repoMode"] == "clone"


def test_the_switch_still_refuses_a_change_under_a_skill_folder_that_is_not_submitted(
    installed, clone, upstream, fork, cli, tmp_path
):
    fix_help(clone)
    (clone / "claude" / "skills" / "dd-config" / "SKILL.md").write_text("not submitted\n", encoding="utf-8")
    answers = {"contribute.fork": "fork", "githubUser": "someone", "contribute.confirm": "submit"}
    code, out = cli(*submit_args(tmp_path), answers=answers)
    assert code == 3, out
    assert "dd-config" in out["problems"][0]["message"]
    assert remotes(clone) == {"origin": str(upstream)} and config(installed)["repoMode"] == "clone"


# Fix round


def test_a_clone_mode_submit_that_would_fail_refuses_before_the_switch(installed, clone, upstream, fork, cli, tmp_path):
    fix_help(clone)
    git(clone, "branch", "improve/help-fix-help")
    answers = {"contribute.fork": "fork", "githubUser": "someone", "contribute.confirm": "submit"}
    code, out = cli(*submit_args(tmp_path), answers=answers)
    assert code == 3
    message = out["problems"][0]["message"]
    assert "exists already" in message and "is a fork now" not in message
    assert remotes(clone) == {"origin": str(upstream)} and config(installed)["repoMode"] == "clone"


def test_a_clone_mode_submit_without_gh_refuses_before_the_switch(
    installed, clone, upstream, fork, cli, tmp_path, monkeypatch
):
    from daily_dev.ops import remotes as remote_ops

    fix_help(clone)
    monkeypatch.setattr(remote_ops, "gh_repo", lambda *_: None)
    answers = {"contribute.fork": "fork", "githubUser": "someone", "contribute.confirm": "submit"}
    code, out = cli(*submit_args(tmp_path), answers=answers)
    assert code == 3
    assert "gh cannot read the upstream repository" in out["problems"][0]["message"]
    assert remotes(clone) == {"origin": str(upstream)} and config(installed)["repoMode"] == "clone"


def test_a_rename_into_a_skill_folder_still_keeps_the_switch_from_running(
    installed, clone, upstream, fork, cli, tmp_path
):
    (clone / "outside.txt").write_text("x\n", encoding="utf-8")
    git(clone, "add", "outside.txt")
    git(clone, "commit", "-q", "-m", "outside")
    git(clone, "push", "-q", "origin", "main")
    fix_help(clone)
    git(clone, "mv", "outside.txt", "claude/skills/dd-help/outside.txt")
    answers = {"contribute.fork": "fork", "githubUser": "someone", "contribute.confirm": "submit"}
    code, out = cli(*submit_args(tmp_path), answers=answers)
    assert code == 3
    assert "outside.txt" in out["problems"][0]["message"] and "local changes" in out["problems"][0]["message"]
    assert remotes(clone) == {"origin": str(upstream)} and config(installed)["repoMode"] == "clone"


def test_a_record_that_does_not_parse_is_named_in_the_warning(installed, clone):
    from daily_dev.commands.contribute import _base
    from daily_dev.core import target
    from daily_dev.core.result import Report

    [t] = [t for t in target.installs(installed) if t.edition.name == "claude"]
    t.record.write_text("{not json", encoding="utf-8")
    report = Report()
    assert _base(t, clone, installed, report) == (clone, None)
    [warning] = report.warnings
    assert "does not parse" in warning and "may include upstream changes" in warning


# Fix round 2


def test_a_fork_gh_cannot_read_refuses_before_the_switch(installed, clone, upstream, fork, cli, tmp_path, monkeypatch):
    from daily_dev.ops import remotes as remote_ops

    real = remote_ops.gh_repo
    monkeypatch.setattr(remote_ops, "gh_repo", lambda url, field, jq: None if url == FORK_URL else real(url, field, jq))
    fix_help(clone)
    answers = {"contribute.fork": "fork", "githubUser": "someone", "contribute.confirm": "submit"}
    code, out = cli(*submit_args(tmp_path), answers=answers)
    assert code == 3
    assert f"gh cannot read the fork {FORK_URL}" in out["problems"][0]["message"]
    assert remotes(clone) == {"origin": str(upstream)} and config(installed)["repoMode"] == "clone"


def test_a_failure_after_the_switch_keeps_the_fork_and_a_rerun_continues(
    installed, clone, upstream, fork, cli, tmp_path
):
    hook = fork / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho rejected >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    fix_help(clone)
    answers = {"contribute.fork": "fork", "githubUser": "someone", "contribute.confirm": "submit"}
    code, out = cli(*submit_args(tmp_path), answers=answers)
    assert code == 3
    message = out["problems"][0]["message"]
    assert "is a fork now and stays one" in message and "daily-dev contribute submit again continues" in message
    assert config(installed)["repoMode"] == "fork"
    assert remotes(clone) == {"origin": FORK_URL, "upstream": str(upstream)}
    hook.unlink()
    code, out = cli(*submit_args(tmp_path), answers={"contribute.confirm": "submit"})
    assert code == 0, out
    assert out["pullRequest"] == "https://github.com/AndreHahm/daily-dev/pull/1"
