"""Install takes the repo mode of an existing clone from the clone, never asks it, and never rewrites the remotes."""

import subprocess
from pathlib import Path

import pytest

from tests.fixtures import git, make_full_clone
from tests.install.conftest import load, save
from tests.uninstall.conftest import fallback_trash  # noqa: F401 - never a system trash command
from tests.update.conftest import update, upstream  # noqa: F401 - the update fixtures, shared

CONTRIBUTE = "dd-contribute-daily-dev"
ANSWERS = {"claude.excludeSkills": [], "claude.agentBrowser": "skip", "codex.excludeSkills": []}
ARGS = ("--edition", "all", "--scope", "user", "--yes")


@pytest.fixture
def clone(home):
    return make_full_clone(home, ("dd-help", "dd-config", CONTRIBUTE))


@pytest.fixture
def fork(tmp_path, clone, upstream):  # noqa: F811
    """The clone with a fork's remotes: upstream is the Daily-Dev repository, origin the user's own fork."""
    bare = tmp_path / "fork.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(upstream), str(bare)], check=True)
    git(clone, "remote", "rename", "origin", "upstream")
    git(clone, "remote", "add", "origin", str(bare))
    return bare


def remotes(repo: Path) -> dict[str, str]:
    return {name: git(repo, "config", "--get", f"remote.{name}.url") for name in git(repo, "remote").splitlines()}


def config(home: Path) -> Path:
    return home / ".daily-dev" / "config.json"


@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("recorded", ["clone", "source"])
def test_fork_remotes_with_a_recorded_clone_or_source_refuse_before_any_write(
    home, clone, fork, install, recorded, dry_run
):
    save(config(home), {"repoMode": recorded})
    before = remotes(clone)
    code, out = install(*ARGS, *(["--dry-run"] if dry_run else []), answers=ANSWERS)
    assert code == 3, out
    message = out["problems"][0]["message"]
    assert f"repoMode is {recorded}" in message and "origin and upstream" in message
    assert "daily-dev upstream mode fork" in message
    assert remotes(clone) == before and load(config(home)) == {"repoMode": recorded}
    assert not (home / ".claude").exists() and not (home / ".agents").exists()


@pytest.mark.parametrize("dry_run", [False, True])
def test_a_recorded_fork_on_plain_remotes_refuses_before_any_write(home, clone, upstream, install, dry_run):  # noqa: F811
    save(config(home), {"repoMode": "fork"})
    code, out = install(*ARGS, *(["--dry-run"] if dry_run else []), answers=ANSWERS)
    assert code == 3, out
    message = out["problems"][0]["message"]
    assert "repoMode is fork" in message and "daily-dev upstream mode clone" in message
    assert [q for q in out.get("questions", [])] == [], "the mismatch is reported, not asked about"
    assert remotes(clone) == {"origin": str(upstream)} and load(config(home)) == {"repoMode": "fork"}
    assert not (home / ".claude").exists()


@pytest.mark.parametrize("dry_run", [False, True])
def test_fork_remotes_without_a_record_record_fork(home, clone, fork, install, dry_run):
    code, out = install(*ARGS, *(["--dry-run"] if dry_run else []), answers=ANSWERS)
    assert code == 0, out["problems"]
    assert {(c["file"], c["key"], c["value"]) for c in out["changes"] if c["key"] == "repoMode"} == {
        (str(config(home)), "repoMode", "fork")
    }
    if dry_run:
        assert not config(home).exists()
        return
    assert load(config(home))["repoMode"] == "fork"
    for edition, folder in (("claude", ".claude/skills"), ("codex", ".agents/skills")):
        assert CONTRIBUTE not in load(config(home))[edition]["excludeSkills"]
        assert (home / folder / CONTRIBUTE / "SKILL.md").is_file()


def test_plain_remotes_without_a_record_record_clone_and_ask_nothing(home, clone, upstream, install):  # noqa: F811
    code, out = install("--edition", "claude", "--scope", "user", answers=ANSWERS)
    assert code == 4 and "repoMode" not in [q["id"] for q in out["questions"]], "the mode comes from the clone"
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=ANSWERS)
    assert code == 0, out
    assert load(config(home))["repoMode"] == "clone"
    assert any("daily-dev upstream mode source" in n for n in out["notes"]), out["notes"]
    assert remotes(clone) == {"origin": str(upstream)}


def test_a_recorded_fork_with_fork_remotes_changes_nothing_and_updates(home, clone, fork, upstream, install, update):  # noqa: F811
    save(config(home), {"repoMode": "fork"})
    before = remotes(clone)
    code, out = install(*ARGS, answers=ANSWERS)
    assert code == 0, out["problems"]
    assert remotes(clone) == before
    code, again = install(*ARGS, answers=ANSWERS)
    assert code == 0 and again["changes"] == [], "a second run adds nothing"
    code, out = update("--yes")
    assert code == 0, out["problems"]
    assert out["run"]["remote"] == "upstream"
    assert [t["status"] for t in out["targets"]] == ["current", "current"]


def test_source_on_a_plain_clone_keeps_the_remotes_and_updates(home, clone, upstream, install, update):  # noqa: F811
    save(config(home), {"repoMode": "source"})
    code, out = install(*ARGS, answers=ANSWERS)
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


def test_clone_mode_leaves_out_the_contribute_skill_in_both_editions(home, clone, upstream, install):  # noqa: F811
    code, out = install(*ARGS, answers=ANSWERS)
    assert code == 0, out["problems"]
    rec = load(config(home))
    for edition, folder in (("claude", ".claude/skills"), ("codex", ".agents/skills")):
        assert rec[edition]["excludeSkills"] == [CONTRIBUTE]
        assert (home / folder / "dd-help/SKILL.md").is_file()
        assert not (home / folder / CONTRIBUTE).exists()
