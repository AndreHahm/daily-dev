"""The CLI itself: reinstall daily-dev from the clone's ``cli/`` so it matches the clone.

The tree hash of ``cli/`` at the clone's HEAD, recorded as ``cli.buildTree``, decides whether a reinstall is
needed. ``uv tool install`` ignores ``uv.lock``, so the install pins the dependencies with ``constraints.txt``.
"""

import os
import shutil
import subprocess
from pathlib import Path

from daily_dev.core import gitops
from daily_dev.core.result import Action
from daily_dev.ops.base import StepFailed, Workspace


def build_tree(clone: Path) -> str | None:
    return gitops.try_git(["rev-parse", "HEAD:cli"], clone)


def recorded(ws: Workspace, config: Path) -> str | None:
    value = ((ws.read_json(config) or {}).get("cli") or {}).get("buildTree")
    return value if isinstance(value, str) else None


def needed(ws: Workspace, clone: Path, config: Path) -> bool:
    tree = build_tree(clone)
    return tree is not None and tree != recorded(ws, config)


def plan(ws: Workspace, clone: Path, config: Path) -> bool:
    """Stage the reinstall; return whether one is staged."""
    tree = build_tree(clone)
    if tree is None or tree == recorded(ws, config):
        return False
    if shutil.which("uv") is None:
        ws.warnings.append("uv is missing, so daily-dev keeps running from where it was installed")
        return False
    source = clone / "cli"
    command = ["uv", "tool", "install", "--reinstall", "--constraints", str(source / "constraints.txt"), str(source)]
    ws.change("uv tool daily-dev", "", Action.changed, tree)

    def install() -> None:
        result = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603
        if result.returncode != 0:
            msg = f"uv tool install failed: {result.stderr.strip() or result.stdout.strip()}"
            raise StepFailed(msg)

    ws.act(install)
    ws.record(config, [(("cli", "buildTree"), tree)])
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
