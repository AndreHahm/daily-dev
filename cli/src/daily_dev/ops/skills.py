"""Skills (I8, I9): copy or link each skill from the clone, skipping excluded ones and foreign links."""

import os
from pathlib import Path

from daily_dev.core import files
from daily_dev.core.result import Action
from daily_dev.ops import clone, record
from daily_dev.ops.base import Context, _differs, copy_tree


def names(ctx: Context) -> list[str]:
    """The skills this install puts in place: every skill in the clone minus the excluded ones."""
    skipped = set(record.excluded(ctx))
    folder = ctx.source("skills")
    return sorted(p.name for p in folder.iterdir() if (p / "SKILL.md").is_file() and p.name not in skipped)


def customized(ctx: Context) -> list[str]:
    """Copied skills that differ from the clone, which linking would replace."""
    found = []
    for name in names(ctx):
        dest = ctx.target.skills / name
        if dest.is_dir() and not dest.is_symlink() and _differs(ctx.source("skills", name), dest):
            found.append(name)
    return found


def plan(ctx: Context) -> None:
    ws, dest_root = ctx.ws, ctx.target.skills
    link = ctx.answer("skillMode") == "link"
    if ctx.add_only:
        add_missing(ctx, link=link)
        return
    keep = set(customized(ctx)) if link and ctx.answer("customized") == "keep" else set()
    root = ctx.root_for(dest_root)
    for name in names(ctx):
        source, dest = ctx.source("skills", name), dest_root / name
        if dest.is_symlink():
            if link and os.path.realpath(dest) == os.path.realpath(source):
                continue
            ws.warnings.append(f"kept existing link: {dest}")
            continue
        if name in keep:
            ws.warnings.append(f"kept your customized copy: {dest}")
            continue
        if link:
            if root is not None:
                files.write_target(dest, root, ws.home)  # refuse a linked folder on the way to the root
            if dest.exists():
                ws.remove(dest)
            ws.change(dest, "", Action.changed if dest.exists() else Action.added, str(source))
            ws.act(_linker(source, dest))
        elif copy_tree(ws, source, dest, root=root):
            ws.change(dest, "", Action.changed if dest.exists() else Action.added)


def add_missing(ctx: Context, *, link: bool, only: str | None = None) -> None:
    """Put each skill (or just ``only``) in place that has no entry at all; an entry that exists stays as it is."""
    root = ctx.root_for(ctx.target.skills)
    for name in [only] if only is not None else names(ctx):
        source, dest = ctx.source("skills", name), ctx.target.skills / name
        if (dest.exists() or dest.is_symlink()) and not ctx.ws.removed(dest):
            continue
        if link:
            if root is not None:
                files.write_target(dest, root, ctx.ws.home)
            ctx.ws.change(dest, "", Action.added, str(source))
            ctx.ws.act(_linker(source, dest))
        elif copy_tree(ctx.ws, source, dest, root=root):
            ctx.ws.change(dest, "", Action.added)


def _linker(source: Path, dest: Path):
    def link() -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.symlink_to(source, target_is_directory=True)

    return link


def _ours(ctx: Context, dest: Path) -> bool:
    """Whether a skill link points into the clone's skills folder."""
    return Path(os.path.realpath(dest)).is_relative_to(os.path.realpath(ctx.source("skills")))


def edited(ctx: Context) -> list[str]:
    """Copied skills that are not exactly the clone's, as ``diff -rq`` finds them; uninstall asks about each."""
    found = []
    for name in clone.skill_names(ctx.clone, ctx.edition.source):
        dest = ctx.target.skills / name
        if dest.is_dir() and not dest.is_symlink() and not files._same_tree(ctx.source("skills", name), dest):
            found.append(name)
    return found


def remove(ctx: Context, only: list[str] | None = None) -> None:
    """Move each of the clone's skills (or those in ``only``) to the trash: copies, and links into the clone; other
    links stay."""
    ws, folder = ctx.ws, ctx.target.skills
    root = ctx.root_for(folder)
    changed = set(edited(ctx))
    for name in clone.skill_names(ctx.clone, ctx.edition.source) if only is None else only:
        dest = folder / name
        if dest.is_symlink():
            if not _ours(ctx, dest):
                ws.warnings.append(f"kept a link that points outside the clone: {dest}")
                continue
        elif not dest.is_dir():
            continue
        elif name in changed and ctx.answer(f"removeCustomized.{name}") != "trash":
            ws.warnings.append(f"kept your customized skill: {dest}")
            continue
        ws.remove(dest, root=root)
        ws.change(dest, "", Action.removed)


def kept(ctx: Context) -> list[str]:
    """The skills uninstall would leave in place: customized copies the user keeps, and links outside the clone."""
    changed = set(edited(ctx))
    out = []
    for name in clone.skill_names(ctx.clone, ctx.edition.source):
        dest = ctx.target.skills / name
        if (
            dest.is_symlink()
            and not _ours(ctx, dest)
            or name in changed
            and ctx.answer(f"removeCustomized.{name}") != "trash"
        ):
            out.append(name)
    return out
