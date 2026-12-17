"""Source trees: one commit's files under ``~/.daily-dev/trees/<sha>/``, reused, and pruned once unreferenced."""

import json
from pathlib import Path

import pytest

from daily_dev.core import gitops, source_tree
from daily_dev.core.editions import EDITIONS, Scope
from daily_dev.core.target import InstallTarget
from daily_dev.ops.base import Context, Workspace
from tests.fixtures import git, make_clone


@pytest.fixture
def clone(home: Path) -> Path:
    path = make_clone(home)
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "skills")
    return path


def commit(clone: Path, name: str, text: str) -> str:
    (clone / name).write_text(text, encoding="utf-8")
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "-m", name)
    return git(clone, "rev-parse", "HEAD")


def record(home: Path, data: dict) -> None:
    path = home / ".daily-dev/config.json"
    path.write_text(json.dumps(data), encoding="utf-8")


def test_a_tree_holds_the_commit_not_the_working_tree(home, clone):
    first = git(clone, "rev-parse", "HEAD")
    commit(clone, "README.md", "second\n")
    (clone / "README.md").write_text("uncommitted\n", encoding="utf-8")
    tree = source_tree.extract(clone, first, home)
    assert tree == home / ".daily-dev/trees" / first
    assert (tree / "README.md").read_text(encoding="utf-8") == "test\n"  # as first committed
    assert (tree / "claude/skills/dd-alpha/SKILL.md").is_file()


def test_an_existing_tree_is_reused(home, clone):
    head = git(clone, "rev-parse", "HEAD")
    tree = source_tree.extract(clone, "HEAD", home)
    marker = tree / "marker"
    marker.write_text("kept\n", encoding="utf-8")
    assert source_tree.extract(clone, head, home) == tree
    assert marker.read_text(encoding="utf-8") == "kept\n"  # not extracted again
    assert [p.name for p in (home / ".daily-dev/trees").iterdir()] == [head]


def test_an_unknown_commit_fails_and_leaves_nothing(home, clone):
    with pytest.raises(gitops.GitError):
        source_tree.extract(clone, "1" * 40, home)
    trees = home / ".daily-dev/trees"
    assert not trees.exists() or not any(trees.iterdir())


def test_a_failed_archive_leaves_no_temporary_tree(home, clone, monkeypatch):
    real = source_tree.subprocess.run

    def failing(args, **kwargs):
        if args[:2] == ["git", "archive"]:
            return real(["git", "archive", "--format=tar", "no-such-ref"], **kwargs)
        return real(args, **kwargs)

    monkeypatch.setattr(source_tree.subprocess, "run", failing)
    with pytest.raises(gitops.GitError):
        source_tree.extract(clone, "HEAD", home)
    assert list((home / ".daily-dev/trees").iterdir()) == []


def test_a_linked_tree_is_refused(home, clone, tmp_path):
    head = git(clone, "rev-parse", "HEAD")
    trees = home / ".daily-dev/trees"
    trees.mkdir(parents=True)
    (trees / head).symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(source_tree.Refused, match="symbolic link"):
        source_tree.extract(clone, head, home)


def test_prune_removes_only_unreferenced_trees(home, clone):
    first = git(clone, "rev-parse", "HEAD")
    second = commit(clone, "a.txt", "a\n")
    third = commit(clone, "b.txt", "b\n")
    fourth = commit(clone, "c.txt", "c\n")
    for ref in (first, second, third, fourth):
        source_tree.extract(clone, ref, home)
    # One install at a migrated ref, one not migrated yet, whose tree stays until update migrates it; the third
    # tree is kept on request.
    record(home, {"claude": {"ref": first}, "codex": {"lastUpdateHead": second}})
    other = home / ".daily-dev/trees" / "not-a-tree"
    other.mkdir()
    removed = source_tree.prune(home, keep={third})
    assert removed == [home / ".daily-dev/trees" / fourth]
    left = {p.name for p in (home / ".daily-dev/trees").iterdir()}
    assert left == {first, second, third, "not-a-tree"}
    assert source_tree.prune(home) == [home / ".daily-dev/trees" / third]


def test_prune_keeps_the_tree_of_a_top_level_legacy_record(home, clone):
    first = git(clone, "rev-parse", "HEAD")
    second = commit(clone, "a.txt", "a\n")
    for ref in (first, second):
        source_tree.extract(clone, ref, home)
    # Claude's keys from before its object existed, and a Codex install at its ref.
    record(home, {"lastUpdateHead": first, "configVersion": 2, "codex": {"ref": second}})
    assert source_tree.prune(home) == []


def test_prune_without_trees_does_nothing(home):
    assert source_tree.prune(home) == []


def test_a_context_reads_from_its_source_root_and_runs_git_in_the_clone(home, clone):
    first = git(clone, "rev-parse", "HEAD")
    (clone / "claude/skills/dd-gamma").mkdir()
    (clone / "claude/skills/dd-gamma/SKILL.md").write_text("x\n", encoding="utf-8")
    commit(clone, "README.md", "later\n")
    tree = source_tree.extract(clone, first, home)
    target = InstallTarget(EDITIONS["claude"], Scope.user, home, home / ".daily-dev/config.json")
    plain = Context(Workspace(home), target, clone, {}, "clone")
    pinned = Context(Workspace(home), target, clone, {}, "clone", source_root=tree)
    assert plain.source("skills") == clone / "claude/skills"
    assert pinned.source("skills") == tree / "claude/skills"
    assert not pinned.source("skills", "dd-gamma").exists()
    assert gitops.head(pinned.clone) != first


def test_prune_removes_the_temporary_tree_an_interrupted_extraction_left(home, clone):
    head = git(clone, "rev-parse", "HEAD")
    source_tree.extract(clone, head, home)
    record(home, {"claude": {"ref": head}})
    leftover = home / ".daily-dev/trees" / f".{head}.abc123"
    leftover.mkdir()
    (leftover / "partial").write_text("x\n", encoding="utf-8")
    assert source_tree.prune(home) == [leftover]
    assert [p.name for p in (home / ".daily-dev/trees").iterdir()] == [head]


def test_extract_runs_git_without_a_credential_prompt(home, clone, monkeypatch):
    seen = []
    real = source_tree.subprocess.run

    def spy(args, **kwargs):
        seen.append(kwargs.get("env") or {})
        return real(args, **kwargs)

    monkeypatch.setattr(source_tree.subprocess, "run", spy)
    source_tree.extract(clone, "HEAD", home)
    assert seen and seen[-1].get("GIT_TERMINAL_PROMPT") == "0"
