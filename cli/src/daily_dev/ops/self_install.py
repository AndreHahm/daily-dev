"""The CLI itself: reinstall daily-dev from ``cli/`` of one commit, read from that commit's source tree.

The tree hash of ``cli/`` at that commit is recorded as ``cli.buildTree`` and the commit as ``cli.buildRef``. A
reinstall is offered only when the tree differs and the commit is not one the installed CLI was built past, so the
CLI never moves backwards. The update builds from its pin; install and doctor judge against the newest commit the
install records name (the clone's HEAD before any install), never the clone's checkout once an install exists. ``uv tool install`` ignores ``uv.lock``, so the install pins the dependencies with ``constraints.txt``.
"""

import os
import shutil
import subprocess
from collections.abc import Iterable, Sequence
from pathlib import Path

from daily_dev.core import gitops, source_tree
from daily_dev.core.result import Action
from daily_dev.ops.base import StepFailed, Workspace


def build_tree(clone: Path, ref: str = "HEAD") -> str | None:
    return gitops.try_git(["rev-parse", "--verify", "--end-of-options", f"{ref}:cli"], clone)


def _cli(ws: Workspace, config: Path) -> dict:
    value = (ws.read_json(config) or {}).get("cli")
    return value if isinstance(value, dict) else {}


def recorded(ws: Workspace, config: Path) -> str | None:
    value = _cli(ws, config).get("buildTree")
    return value if isinstance(value, str) else None


def built_from(ws: Workspace, clone: Path, config: Path, refs: Sequence[str] = ()) -> str | None:
    """The commit the installed CLI was built from: ``cli.buildRef``, or else one of ``refs`` whose ``cli/`` is the
    recorded tree, as for a CLI an older daily-dev installed."""
    value = _cli(ws, config).get("buildRef")
    if isinstance(value, str) and gitops.has_commit(clone, value):
        return gitops.head(clone, value)
    tree = recorded(ws, config)
    for ref in refs:
        if tree is not None and gitops.has_commit(clone, ref) and build_tree(clone, ref) == tree:
            return gitops.head(clone, ref)
    return None


def backwards(clone: Path, ref: str, built: str | None) -> bool:
    """Whether building from ``ref`` would replace a CLI built from a later commit."""
    if built is None or not gitops.has_commit(clone, ref):
        return False
    commit = gitops.head(clone, ref)
    return commit != built and gitops.is_ancestor(clone, commit, built)


def newest(clone: Path, refs: Iterable[str]) -> str | None:
    """The newest of ``refs`` the clone has: one every other comes before, else the first found."""
    best = None
    for ref in sorted(refs):
        if not gitops.has_commit(clone, ref):
            continue
        if best is None or gitops.is_ancestor(clone, best, ref):
            best = ref
    return best


def reference(ws: Workspace, clone: Path) -> str:
    """The commit install and doctor judge the CLI against: the newest commit an install record names, or the
    clone's HEAD before any install exists."""
    return newest(clone, source_tree.referenced(ws.home)) or "HEAD"


def needed(ws: Workspace, clone: Path, config: Path, *, ref: str | None = None) -> bool:
    """Whether to offer a reinstall from ``ref``, by default the commit ``reference`` names."""
    ref = ref or reference(ws, clone)
    tree = build_tree(clone, ref)
    refs = sorted(source_tree.referenced(ws.home))
    if tree is None or tree == recorded(ws, config):
        return False
    return not backwards(clone, ref, built_from(ws, clone, config, refs))


def plan(ws: Workspace, clone: Path, config: Path, *, ref: str = "HEAD", source: Path | None = None) -> bool:
    """Stage the reinstall from ``cli/`` at ``ref``, whose files are under ``source`` (the clone by default)."""
    tree = build_tree(clone, ref)
    if tree is None or tree == recorded(ws, config):
        return False
    if shutil.which("uv") is None:
        ws.warnings.append("uv is missing, so daily-dev keeps running from where it was installed")
        return False
    cli = (source or clone) / "cli"
    command = ["uv", "tool", "install", "--reinstall", "--constraints", str(cli / "constraints.txt"), str(cli)]
    ws.change("uv tool daily-dev", "", Action.changed, tree)

    def install() -> None:
        result = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603
        if result.returncode != 0:
            msg = f"uv tool install failed: {result.stderr.strip() or result.stdout.strip()}"
            raise StepFailed(msg)

    ws.act(install)
    ws.record(config, [(("cli", "buildTree"), tree), (("cli", "buildRef"), gitops.head(clone, ref))])
    return True


def path_hint() -> str | None:
    """How to put uv's tool folder on PATH, when it is not there."""
    if shutil.which("uv") is None:
        return None
    result = subprocess.run(["uv", "tool", "dir", "--bin"], capture_output=True, text=True, check=False)  # noqa: S607
    folder = result.stdout.strip()
    if result.returncode != 0 or not folder:
        return None
    on_path = any(os.path.realpath(p) == os.path.realpath(folder) for p in os.environ.get("PATH", "").split(os.pathsep))
    return None if on_path else f"{folder} is not on PATH; run uv tool update-shell, then open a new shell"


def remove(ws: Workspace) -> None:
    """Uninstall the CLI itself with ``uv tool uninstall daily-dev``; it runs last."""
    if shutil.which("uv") is None:
        ws.warnings.append("uv is missing, so daily-dev itself stays installed; remove it the way you installed it")
        return
    ws.change("uv tool daily-dev", "", Action.removed)

    def uninstall() -> None:
        result = subprocess.run(
            ["uv", "tool", "uninstall", "daily-dev"],  # noqa: S607
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            msg = f"uv tool uninstall failed: {result.stderr.strip() or result.stdout.strip()}"
            raise StepFailed(msg)

    ws.act(uninstall)
