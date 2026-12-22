"""Ignore rules (I5, I16): a repository's ``.daily-dev/.gitignore``, and a Repository install's exclude lines.

Daily-Dev never writes the global gitignore. ``global_file`` and ``ENTRY`` only find the ``.daily-dev/`` line that
setup added there before, which doctor offers to remove.
"""

import os
from pathlib import Path

from daily_dev.core import gitops
from daily_dev.core import target as targets
from daily_dev.core.result import Action
from daily_dev.ops.base import Context, Workspace

ENTRY = ".daily-dev/"
TEMPLATE = ("config", "daily-dev.gitignore")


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


FOLDER_LINES = (ENTRY, f"/{ENTRY}", ".daily-dev", "/.daily-dev")


def _folder_lines(path: Path) -> list[str]:
    """The lines of ``path`` that ignore all of ``.daily-dev/``; empty when there are none or no file."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    return [line for line in text.splitlines() if line.strip() in FOLDER_LINES]


def global_lines(home: Path) -> list[str]:
    """The ``.daily-dev/`` lines in the global gitignore, as setup used to add them; empty when there are none."""
    return _folder_lines(global_file(home))


def repository_lines(root: Path) -> list[tuple[Path, list[str]]]:
    """The root ``.gitignore`` and exclude file of ``root`` with the lines that ignore all of ``.daily-dev/``.

    A Repository install used to add ``/.daily-dev/`` there; git then never reads ``.daily-dev/.gitignore``.
    """
    out: list[tuple[Path, list[str]]] = []
    for path in (root / ".gitignore", _exclude(root)):
        if path is None:
            continue
        lines = _folder_lines(path)
        if lines:
            out.append((path, lines))
    return out


def ignore_key(line: str) -> str | None:
    """The path an ignore line names, so ``/bin/``, ``/bin`` and ``bin`` count as one line; None for a comment."""
    text = line.strip()
    if not text or text.startswith("#"):
        return None
    return text.strip("/")


def template_lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if ignore_key(line)]


def folder_file(root: Path) -> Path:
    return root / ".daily-dev" / ".gitignore"


def folder_missing(root: Path, template: str) -> list[str]:
    """The template lines ``.daily-dev/.gitignore`` lacks; every line when the file does not exist."""
    try:
        have = {ignore_key(line) for line in folder_file(root).read_text(encoding="utf-8").splitlines()}
    except FileNotFoundError:
        return template_lines(template)
    return [line for line in template_lines(template) if ignore_key(line) not in have]


def write_folder(ws: Workspace, root: Path, template: str) -> None:
    """Write ``.daily-dev/.gitignore`` from ``template``, or add the lines it lacks; no line is ever removed."""
    path = folder_file(root)
    current = ws.read_text(path)
    if current is None:
        ws.write_text(path, template, root=root)
        for line in template_lines(template):
            ws.change(path, line, Action.added)
        return
    have = {ignore_key(line) for line in current.splitlines()}
    new = [line for line in template_lines(template) if ignore_key(line) not in have]
    if not new:
        return
    text = current if not current or current.endswith("\n") else current + "\n"
    ws.write_text(path, text + "".join(f"{line}\n" for line in new), root=root)
    for line in new:
        ws.change(path, line, Action.added)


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
    """Repository scope: ``.daily-dev/.gitignore`` keeps the personal and temporary paths out of git.

    The same for a committed and an uncommitted install; the rest of ``.daily-dev/`` is meant to be shared.
    """
    root = ctx.target.root
    if root is None:
        return
    # A release from before the template lacks it; the user copy or the clone then has the current list.
    for path in (
        ctx.source_base.joinpath(*TEMPLATE),
        ctx.ws.home / ".daily-dev" / "bin" / TEMPLATE[1],
        ctx.clone.joinpath(*TEMPLATE),
    ):
        if path.is_file():
            write_folder(ctx.ws, root, path.read_text(encoding="utf-8"))
            return
    ctx.ws.warnings.append(f"no {TEMPLATE[1]} was found, so {folder_file(root)} was not written")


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

    The lines for personal files stay, since those files stay behind.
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
