"""Ignore rules (I5, I16): the global ``.daily-dev/`` entry, and a Repository install's exclude lines."""

import os
from pathlib import Path

from daily_dev.core import gitops
from daily_dev.core import target as targets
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


def remove_lines(ws: Workspace, path: Path, lines: list[str], *, root: Path | None) -> None:
    """Remove each of ``lines`` from the file; every other line stays as it is."""
    current = ws.read_text(path)
    if current is None:
        return
    drop = set(lines)
    every = current.splitlines(keepends=True)
    kept = [line for line in every if line.rstrip("\r\n") not in drop]
    if len(kept) == len(every):
        return
    for line in current.splitlines():
        if line in drop:
            ws.change(path, line, Action.removed)
    ws.write_text(path, "".join(kept), root=root)


def _shares_exclude(ctx: Context, exclude: Path) -> list[Path]:
    """Other installs of this edition in a worktree of the same repository, which share its exclude file.

    An install whose record this run already removed no longer counts, so removing several in one run plans
    what the real run does.
    """
    out = []
    for other in targets.installs(ctx.home, partial=True):
        if other.edition != ctx.edition or other.root is None or other.root == ctx.target.root:
            continue
        try:
            still = isinstance((ctx.ws.read_json(other.record) or {}).get(other.edition.name), dict)
        except ValueError:
            still = True
        if not still:
            continue
        if _exclude(other.root) == exclude:
            out.append(other.root)
    return out


def _exclude(root: Path) -> Path | None:
    """The exclude file of ``root``, or None when the folder is gone or no longer a git repository."""
    if not root.is_dir():
        return None
    found = gitops.try_git(["rev-parse", "--path-format=absolute", "--git-path", "info/exclude"], root)
    return Path(found) if found else None


def remove_exclude_lines(ctx: Context) -> None:
    """Repository scope: remove the skills and hooks lines (D8), unless a worktree's install still needs them.

    The ``/.daily-dev/`` line and the lines for personal files stay, since those files stay behind.
    """
    exclude = _exclude(ctx.target.root) if ctx.target.root is not None else None
    if exclude is None:
        return
    sharing = _shares_exclude(ctx, exclude)
    if sharing:
        ctx.ws.warnings.append(
            f"kept the skill and hook lines in {exclude}: the install in {', '.join(map(str, sharing))} shares it"
        )
        return
    remove_lines(ctx.ws, exclude, list(ctx.edition.exclude_untracked), root=None)
