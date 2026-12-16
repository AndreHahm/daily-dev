"""Releases: stable ``v`` tags fetched from the upstream remote into their own namespace, on its default branch."""

import subprocess
from pathlib import Path

import pytest

from daily_dev.core import releases
from tests.fixtures import git, make_repo


@pytest.fixture(autouse=True)
def scratch_home(home) -> Path:
    """A scratch HOME, which also keeps the user's git settings out of these repositories."""
    return home


@pytest.fixture
def upstream(tmp_path) -> Path:
    """An upstream work tree with main and a side branch, pushed to a bare repository."""
    work = make_repo(tmp_path / "work")
    bare = tmp_path / "upstream.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(work), str(bare)], check=True)
    git(work, "remote", "add", "origin", str(bare))
    return work


@pytest.fixture
def clone(tmp_path, upstream) -> Path:
    path = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(tmp_path / "upstream.git"), str(path)], check=True)
    return path


def commit(work: Path, name: str) -> str:
    (work / name).write_text(f"{name}\n", encoding="utf-8")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", name)
    return git(work, "rev-parse", "HEAD")


def tag(work: Path, name: str, ref: str = "HEAD", *, annotated: bool = False) -> None:
    git(work, "tag", *(["-a", "-m", name] if annotated else []), "-f", name, ref)
    git(work, "push", "-q", "-f", "origin", f"refs/tags/{name}")


def test_only_stable_tags_on_the_default_branch_are_releases(upstream, clone):
    first = git(upstream, "rev-parse", "HEAD")
    tag(upstream, "v0.1.0", annotated=True)
    second = commit(upstream, "two")
    tag(upstream, "v0.1.1")
    tag(upstream, "v0.2.0-rc.1")
    tag(upstream, "release-1")
    git(upstream, "push", "-q", "origin", "main")
    git(upstream, "switch", "-q", "-c", "side")
    side = commit(upstream, "side")
    git(upstream, "push", "-q", "origin", "side")
    tag(upstream, "v9.0.0")  # a tag off main, as a stolen token could push
    git(clone, "tag", "v8.0.0", "HEAD")  # the clone's own tag never counts
    git(clone, "fetch", "-q", "--no-tags", "origin")
    assert releases.fetch(clone, "origin") == []
    found = releases.releases(clone, "origin", "main")
    assert [(r.tag, r.commit) for r in found] == [("v0.1.0", first), ("v0.1.1", second)]
    assert releases.version_of(clone, first, "origin", "main") == "0.1.0"
    assert releases.version_of(clone, second, "origin", "main") == "0.1.1"
    assert releases.version_of(clone, side, "origin", "main") is None
    assert git(clone, "tag", "-l") == "v8.0.0"  # the fetch wrote no tag of its own into refs/tags


def test_an_untagged_or_unknown_commit_has_no_version(upstream, clone):
    tag(upstream, "v0.1.0")
    later = commit(upstream, "later")
    git(upstream, "push", "-q", "origin", "main")
    git(clone, "fetch", "-q", "--no-tags", "origin")
    releases.fetch(clone, "origin")
    assert releases.version_of(clone, later, "origin", "main") is None
    assert releases.version_of(clone, "1" * 40, "origin", "main") is None


def test_no_fetched_default_branch_means_no_release(upstream, clone):
    tag(upstream, "v0.1.0")
    releases.fetch(clone, "origin")
    assert releases.releases(clone, "origin", "trunk") == []


def test_a_moved_tag_is_reported(upstream, clone):
    tag(upstream, "v0.1.0")
    releases.fetch(clone, "origin")
    moved = commit(upstream, "moved")
    git(upstream, "push", "-q", "origin", "main")
    tag(upstream, "v0.1.0")
    git(clone, "fetch", "-q", "--no-tags", "origin")
    (warning,) = releases.fetch(clone, "origin")
    assert "moved the tag v0.1.0" in warning and moved[:12] in warning
    assert releases.version_of(clone, moved, "origin", "main") == "0.1.0"


def test_a_fork_reads_the_upstream_remote():
    assert releases.remote_for("fork") == "upstream"
    assert releases.remote_for("clone") == releases.remote_for("source") == "origin"


def test_a_tag_deleted_upstream_is_no_release_any_more(upstream, clone):
    tag(upstream, "v0.1.0")
    tag(upstream, "v0.1.1")
    releases.fetch(clone, "origin")
    git(clone, "fetch", "-q", "--no-tags", "origin")
    assert [r.tag for r in releases.releases(clone, "origin", "main")] == ["v0.1.0", "v0.1.1"]
    git(upstream, "push", "-q", "origin", ":refs/tags/v0.1.1")  # a yanked release
    releases.fetch(clone, "origin")
    assert [r.tag for r in releases.releases(clone, "origin", "main")] == ["v0.1.0"]
    assert "v0.1.1" not in releases.tags(clone)


def test_a_fork_takes_its_releases_from_the_upstream_remote(tmp_path, upstream, clone):
    """A fork's origin is the user's own fork; only the upstream remote's tags count."""
    upstream_commit = git(upstream, "rev-parse", "HEAD")
    tag(upstream, "v0.1.0")
    own = tmp_path / "own-fork.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(tmp_path / "upstream.git"), str(own)], check=True)
    git(clone, "remote", "rename", "origin", "upstream")
    git(clone, "remote", "add", "origin", str(own))
    git(clone, "config", "user.email", "test@example.invalid")
    git(clone, "config", "user.name", "Test")
    mine = commit(clone, "mine")
    git(clone, "tag", "v5.0.0", mine)
    git(clone, "push", "-q", "origin", "HEAD:main", "refs/tags/v5.0.0")  # a tag only the user's fork has
    git(clone, "tag", "-d", "v5.0.0")
    remote = releases.remote_for("fork")
    git(clone, "fetch", "-q", "--no-tags", remote)
    releases.fetch(clone, remote)
    assert [(r.tag, r.commit) for r in releases.releases(clone, remote, "main")] == [("v0.1.0", upstream_commit)]
    assert releases.version_of(clone, mine, remote, "main") is None
