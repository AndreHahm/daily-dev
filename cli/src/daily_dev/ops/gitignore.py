"""Ignore rules (I5, I16): the global ``.daily-dev/`` entry, and a Repository install's exclude lines."""

import os
from pathlib import Path

from daily_dev.core import gitops
from daily_dev.core.result import Action
from daily_dev.ops.base import Context, Workspace

ENTRY = ".daily-dev/"
REPOSITORY_ENTRY = "/.daily-dev/"


def append_lines(ws: Workspace, path: Path, lines: list[str], *, root: Path | None) -> None:
    """Append each line not already present, as ``grep -qxF line || echo line >>`` does."""
    current = ws.read_text(path)
    text = current or ""
    have = set(text.splitlines())
    new = [line for line in lines if line not in have]
    if not new:
        return
    if text and not text.endswith("\n"):
        text += "\n"
    ws.write_text(path, text + "".join(f"{line}\n" for line in new), root=root)
    for line in new:
        ws.change(path, line, Action.added)


def global_file(home: Path) -> Path:
    """``core.excludesfile`` when set, else Git's XDG ignore file."""
    configured = gitops.try_git(["config", "--global", "core.excludesfile"], home)
    if configured:
        return Path(configured).expanduser()
    config = os.environ.get("XDG_CONFIG_HOME") or str(home / ".config")
    return Path(config) / "git" / "ignore"


def user_scope(ws: Workspace) -> None:
    append_lines(ws, global_file(ws.home), [ENTRY], root=None)


def exclude_lines(ctx: Context) -> None:
    """Repository scope: personal settings always, and the skills and hooks when they stay out of git."""
    if not ctx.repository:
        return
    lines = list(ctx.edition.exclude_always)
    if ctx.answer("skillsTracked") != "commit":
        lines += ctx.edition.exclude_untracked
    personal = ctx.edition.personal_instructions
    if personal and ctx.target.instructions == ctx.target.base / personal:
        lines.append(f"/{personal}")
    if lines and ctx.target.exclude is not None:
        append_lines(ctx.ws, ctx.target.exclude, lines, root=None)


def daily_dev_folder(ctx: Context) -> None:
    """Repository scope: ignore ``/.daily-dev/`` unless the repository already tracks files there."""
    root = ctx.target.root
    if root is None:
        return
    if gitops.ls_files(root, ".daily-dev"):
        ctx.ws.warnings.append(f"git tracks files in {root}/.daily-dev, so the repository's .gitignore decides there")
        return
    if ctx.answer("skillsTracked") == "commit":
        append_lines(ctx.ws, root / ".gitignore", [REPOSITORY_ENTRY], root=root)
    elif ctx.target.exclude is not None:
        append_lines(ctx.ws, ctx.target.exclude, [REPOSITORY_ENTRY], root=None)
