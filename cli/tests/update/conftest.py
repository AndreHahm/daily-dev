import json
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from daily_dev.core.editions import EDITIONS, Scope
from daily_dev.core.target import InstallTarget
from daily_dev.ops.base import Context, Workspace
from daily_dev.update import plan
from tests.fixtures import git
from tests.install.conftest import clone, install, load, save, tools  # noqa: F401 - the install fixtures, shared
from tests.uninstall.conftest import FULL, fallback_trash, snapshot_tree  # noqa: F401

IDENTITY = ("-c", "user.name=Test", "-c", "user.email=test@example.invalid")
OFF_MAIN = "v0.9.0"


def off_main(bare: Path, name: str, parent: str = "HEAD") -> str:
    """Tag a commit that is not on the default branch, as a stolen token could push; returns the commit."""
    base = git(bare, "rev-parse", parent)
    side = git(bare, *IDENTITY, "commit-tree", "-p", base, "-m", f"off main: {name}", f"{base}^{{tree}}")
    git(bare, "tag", name, side)
    return side


@pytest.fixture
def upstream(tmp_path, clone) -> Path:  # noqa: F811
    """A bare repository the clone's ``origin`` points at, as a clone install has.

    Its first commit, the clone's HEAD, is the release ``v0.1.0``; ``v0.9.0`` tags a commit off the default
    branch, which is no release.
    """
    bare = tmp_path / "upstream.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(clone), str(bare)], check=True)
    git(bare, "tag", "v0.1.0", "HEAD")
    off_main(bare, OFF_MAIN)
    git(clone, "remote", "add", "origin", str(bare))
    git(clone, "fetch", "-q", "origin")
    return bare


@pytest.fixture
def push(tmp_path, upstream) -> Callable[..., str]:
    """Commit a change upstream, as a later Daily-Dev release ``v0.1.<n>``; returns the new commit.

    ``tag`` names the release instead, and ``tag=None`` pushes a commit no release tags.
    """
    work = tmp_path / "upstream-work"
    subprocess.run(["git", "clone", "-q", str(upstream), str(work)], check=True)
    git(work, "config", "user.email", "test@example.invalid")
    git(work, "config", "user.name", "Test")
    patch = iter(range(1, 1000))

    def call(change: Callable[[Path], None], message: str = "change", *, tag: str | None | bool = True) -> str:
        change(work)
        git(work, "add", "-A")
        git(work, "commit", "-q", "-m", message)
        git(work, "push", "-q", "origin", "HEAD")
        if tag:
            name = f"v0.1.{next(patch)}" if tag is True else str(tag)
            git(work, "tag", name)
            git(work, "push", "-q", "origin", f"refs/tags/{name}")
        return git(work, "rev-parse", "HEAD")

    return call


@pytest.fixture
def update(run, tmp_path, tools):  # noqa: F811
    """Run ``daily-dev update --json`` with an answers file; returns the exit code and the envelope."""
    counter = iter(range(1000))

    def call(*args: str, answers: dict | None = None) -> tuple[int, dict]:
        argv = ["update", "--json", *args]
        if answers is not None:
            path = tmp_path / f"update-answers-{next(counter)}.json"
            path.write_text(json.dumps(answers), encoding="utf-8")
            argv += ["--answers", str(path)]
        result = run(*argv)
        return result.exit_code, json.loads(result.stdout)

    return call


def config(home: Path) -> Path:
    return home / ".daily-dev" / "config.json"


def legacy_claude(home: Path, head: str, **extra) -> None:
    """A Claude record from before Version 3, with its keys at the top level."""
    save(config(home), {"repoMode": "clone", "lastUpdateHead": head, "excludeSkills": [], **extra})


def migrate(home: Path, clone_path: Path, edition: str, answers: dict, *, dry_run: bool = False):
    """Run one User install's pending migrations through a workspace that writes, as the apply pass will."""
    ws = Workspace(home, dry_run=dry_run)
    target = InstallTarget(EDITIONS[edition], Scope.user, home, config(home))
    ctx = Context(ws, target, clone_path, answers, "clone")
    out = plan.migrate(ctx, git(clone_path, "rev-parse", "HEAD"))
    ws.apply()
    return out, ws


__all__ = ["FULL", "load", "save"]
