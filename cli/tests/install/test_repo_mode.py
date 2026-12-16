"""Install records a repo mode only together with the remotes it needs, on a clone that already exists."""

import subprocess
from pathlib import Path

import pytest

from tests.fixtures import git, make_full_clone
from tests.install.conftest import load, save
from tests.uninstall.conftest import fallback_trash  # noqa: F401 - never a system trash command
from tests.update.conftest import update, upstream  # noqa: F401 - the update fixtures, shared

FORK_URL = "https://github.com/someone/daily-dev.git"
CONTRIBUTE = "dd-contribute-daily-dev"
ANSWERS = {"claude.excludeSkills": [], "claude.agentBrowser": "skip", "codex.excludeSkills": []}
ARGS = ("--edition", "all", "--scope", "user", "--yes")


@pytest.fixture
def clone(home):
    return make_full_clone(home, ("dd-help", "dd-config", CONTRIBUTE))


def reach_fork_at(monkeypatch, path: Path) -> None:
    """Git reaches the fork's GitHub URL at ``path``, through url.insteadOf in the environment: no network."""
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{path}.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", FORK_URL)


@pytest.fixture
def fork(tmp_path, upstream, monkeypatch):  # noqa: F811
    bare = tmp_path / "fork.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(upstream), str(bare)], check=True)
    reach_fork_at(monkeypatch, bare)
    return bare


def remotes(repo: Path) -> dict[str, str]:
    """The stored URLs; get-url would show the url.insteadOf rewrite."""
    return {name: git(repo, "config", "--get", f"remote.{name}.url") for name in git(repo, "remote").splitlines()}


def config(home: Path) -> Path:
    return home / ".daily-dev" / "config.json"


def test_fork_on_a_plain_clone_asks_for_the_fork_before_any_write(home, clone, upstream, install):  # noqa: F811
    code, out = install(*ARGS, answers={**ANSWERS, "repoMode": "fork"})
    assert code == 4 and [q["id"] for q in out["questions"]] == ["githubUser"]
    assert remotes(clone) == {"origin": str(upstream)}
    assert not config(home).exists() and not (home / ".claude").exists()


def test_fork_on_a_plain_clone_becomes_a_fork_that_updates(home, clone, upstream, fork, install, update):  # noqa: F811
    answers = {**ANSWERS, "repoMode": "fork", "githubUser": "someone"}
    code, out = install(*ARGS, "--dry-run", answers=answers)
    assert code == 0, out["problems"]
    planned = {(c["file"], c["key"]) for c in out["changes"]}
    assert {(str(clone), "remote rename origin upstream"), (str(clone), f"remote add origin {FORK_URL}")} <= planned
    assert remotes(clone) == {"origin": str(upstream)} and not config(home).exists()

    code, out = install(*ARGS, answers=answers)
    assert code == 0, out["problems"]
    assert remotes(clone) == {"origin": FORK_URL, "upstream": str(upstream)}
    rec = load(config(home))
    assert rec["repoMode"] == "fork"
    for edition, folder in (("claude", ".claude/skills"), ("codex", ".agents/skills")):
        assert CONTRIBUTE not in rec[edition]["excludeSkills"]
        assert (home / folder / CONTRIBUTE / "SKILL.md").is_file()

    code, again = install(*ARGS, answers={**ANSWERS, "repoMode": "fork"})
    assert code == 0 and again["changes"] == [], "a fork's remotes are in place: no question, nothing to change"

    code, out = update("--yes")
    assert code == 0, out["problems"]
    assert out["run"]["remote"] == "upstream"
    assert [t["status"] for t in out["targets"]] == ["current", "current"]


def test_a_recorded_fork_on_a_plain_clone_asks_for_the_fork(home, clone, upstream, install):  # noqa: F811
    save(config(home), {"repoMode": "fork"})
    code, out = install(*ARGS, answers=ANSWERS)
    assert code == 4 and [q["id"] for q in out["questions"]] == ["githubUser"]
    assert remotes(clone) == {"origin": str(upstream)}


def test_an_unreachable_fork_refuses_and_changes_nothing(home, clone, upstream, install, tmp_path, monkeypatch):  # noqa: F811
    reach_fork_at(monkeypatch, tmp_path / "no-such-fork.git")
    code, out = install(*ARGS, answers={**ANSWERS, "repoMode": "fork", "githubUser": "someone"})
    assert code == 3 and "cannot reach the fork" in out["problems"][0]["message"]
    assert remotes(clone) == {"origin": str(upstream)}
    assert not config(home).exists() and not (home / ".claude").exists()


def test_a_dirty_plain_clone_refuses_the_fork(home, clone, upstream, fork, install):  # noqa: F811
    (clone / "README.md").write_text("changed\n", encoding="utf-8")
    code, out = install(*ARGS, answers={**ANSWERS, "repoMode": "fork", "githubUser": "someone"})
    assert code == 3 and "local changes" in out["problems"][0]["message"]
    assert remotes(clone) == {"origin": str(upstream)} and not config(home).exists()


def test_a_clone_without_origin_refuses_the_fork(home, clone, install):
    code, out = install(*ARGS, answers={**ANSWERS, "repoMode": "fork", "githubUser": "someone"})
    assert code == 3 and "no origin remote" in out["problems"][0]["message"]
    assert remotes(clone) == {} and not config(home).exists()


def test_an_upstream_without_origin_is_no_fork_and_refuses(home, clone, upstream, install):  # noqa: F811
    git(clone, "remote", "rename", "origin", "upstream")
    before = remotes(clone)
    code, out = install(*ARGS, answers={**ANSWERS, "repoMode": "fork", "githubUser": "someone"})
    assert code == 3 and "no origin for the fork" in out["problems"][0]["message"], out
    assert remotes(clone) == before and not config(home).exists()


def test_source_on_a_plain_clone_keeps_the_remotes_and_updates(home, clone, upstream, install, update):  # noqa: F811
    code, out = install(*ARGS, answers={**ANSWERS, "repoMode": "source"})
    assert code == 0, out["problems"]
    assert remotes(clone) == {"origin": str(upstream)}
    rec = load(config(home))
    assert rec["repoMode"] == "source"
    for edition, folder in (("claude", ".claude/skills"), ("codex", ".agents/skills")):
        assert CONTRIBUTE not in rec[edition]["excludeSkills"]
        assert (home / folder / CONTRIBUTE / "SKILL.md").is_file()
    code, out = update("--yes")
    assert code == 0, out["problems"]
    assert out["run"]["remote"] == "origin"


def test_clone_mode_leaves_out_the_contribute_skill_in_both_editions(home, clone, install):
    code, out = install(*ARGS, answers={**ANSWERS, "repoMode": "clone"})
    assert code == 0, out["problems"]
    rec = load(config(home))
    for edition, folder in (("claude", ".claude/skills"), ("codex", ".agents/skills")):
        assert rec[edition]["excludeSkills"] == [CONTRIBUTE]
        assert (home / folder / "dd-help/SKILL.md").is_file()
        assert not (home / folder / CONTRIBUTE).exists()
