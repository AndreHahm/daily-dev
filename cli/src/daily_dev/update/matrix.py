"""The audit matrix: every skill in the union of the old upstream, the new upstream, and the installed folder.

Each skill falls in one of UPDATE.md's categories, from the old tree (the install's ``lastUpdateHead``), the new
tree (the pinned head), and the installed copy. Destructive actions follow the category alone. The categories
that need a user's choice (customized skills, collisions) are left as they are here, and the install keeps its
``lastUpdateHead`` until they are resolved.
"""

import io
import stat
import subprocess
import tarfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from daily_dev.core import gitops
from daily_dev.core.result import Action
from daily_dev.ops import record
from daily_dev.ops.base import Context, copy_tree
from daily_dev.update import changelog

# The categories, and the action each takes without a user's choice.
ACTIONS = {
    "user-managed link": "none",
    "already current": "none",
    "no-op": "none",
    "renamed, clean": "rename",
    "renamed, customized": "pending",
    "modified, clean": "replace",
    "modified, customized": "pending",
    "removed upstream, clean": "remove",
    "removed upstream, customized": "pending",
    "collision": "pending",
    "new upstream": "copy",
    "user-local": "none",
    "user-uninstalled": "none",
    "already gone": "none",
    "excluded": "none",
}


@dataclass(frozen=True)
class Entry:
    name: str
    category: str
    renamed_from: str | None = None

    @property
    def action(self) -> str:
        return ACTIONS[self.category]

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Entry":
        return cls(str(data["name"]), str(data["category"]), data.get("from"))

    def to_json(self) -> dict[str, Any]:
        out = {"name": self.name, "category": self.category, "action": self.action}
        return out | ({"from": self.renamed_from} if self.renamed_from else {})


def extract(clone: Path, ref: str | None, folder: str, dest: Path) -> Path:
    """Write ``folder`` at commit ``ref`` under ``dest``; a commit without it, or no commit, gives an empty folder."""
    out = dest / folder
    out.mkdir(parents=True, exist_ok=True)
    if ref is None or not gitops.has_commit(clone, ref):
        return out
    result = subprocess.run(  # noqa: S603 - list arguments, never a shell
        ["git", "archive", "--format=tar", ref, "--", f"{folder}/"],  # noqa: S607 - ref is a commit has_commit checked
        cwd=clone,
        capture_output=True,
        check=False,
    )
    if result.returncode == 0:
        with tarfile.open(fileobj=io.BytesIO(result.stdout)) as archive:
            archive.extractall(dest, filter="data")
    return out


def same_tree(a: Path, b: Path) -> bool:
    """Whether two skill folders hold the same files, links, and executable bits, as ``git diff --no-index`` sees."""
    if a.is_symlink() or b.is_symlink():
        return a.is_symlink() and b.is_symlink() and a.readlink() == b.readlink()
    if a.is_dir() != b.is_dir():
        return False
    if not a.is_dir():
        return (
            b.is_file()
            and a.read_bytes() == b.read_bytes()
            and bool(a.stat().st_mode & stat.S_IXUSR) == bool(b.stat().st_mode & stat.S_IXUSR)
        )
    names = {p.name for p in a.iterdir()}
    if names != {p.name for p in b.iterdir()}:
        return False
    return all(same_tree(a / n, b / n) for n in names)


def build(ctx: Context, old_ref: str | None, head: str, trees: Path) -> list[Entry]:
    """Every skill's category for one install; ``trees`` holds the old and new trees after ``extract``."""
    folder = f"{ctx.edition.source}/skills"
    old_root, new_root = trees / "old" / folder, trees / "new" / folder
    installed = ctx.target.skills
    excluded = set(record.excluded(ctx))
    old = {p.name for p in old_root.iterdir() if (p / "SKILL.md").is_file()} if old_root.is_dir() else set()
    new = {p.name for p in new_root.iterdir() if (p / "SKILL.md").is_file()} if new_root.is_dir() else set()
    present = {p.name for p in installed.iterdir() if p.is_dir() or p.is_symlink()} if installed.is_dir() else set()
    links = {n for n in present if (installed / n).is_symlink()}
    renamed = changelog.renames(ctx.clone, ctx.edition.source, old_ref, head) if old_ref else {}
    # A user-managed link at either name keeps it out of the rename; the other name is then matched on its own.
    renamed = {n: o for n, o in renamed.items() if n not in links and o not in links}
    out: list[Entry] = []
    seen: set[str] = set()
    for new_name, old_name in sorted(renamed.items()):
        seen |= {new_name, old_name}
        if new_name in excluded or old_name in excluded:
            out.append(Entry(new_name, "excluded", old_name))
        elif (installed / new_name).is_dir() and same_tree(new_root / new_name, installed / new_name):
            out.append(Entry(new_name, "already current", old_name))
        elif new_name in present:
            out.append(Entry(new_name, "collision", old_name))  # a folder of the user's own at the new name
        elif not (installed / old_name).is_dir():
            out.append(Entry(new_name, "user-uninstalled", old_name))
        elif same_tree(old_root / old_name, installed / old_name):
            out.append(Entry(new_name, "renamed, clean", old_name))
        else:
            out.append(Entry(new_name, "renamed, customized", old_name))
    for name in sorted((old | new | present) - seen):
        out.append(Entry(name, _category(name, old, new, present, links, excluded, old_root, new_root, installed)))
    return sorted(out, key=lambda e: e.name)


def _category(
    name: str,
    old: set[str],
    new: set[str],
    present: set[str],
    links: set[str],
    excluded: set[str],
    old_root: Path,
    new_root: Path,
    installed: Path,
) -> str:
    if name in links:
        return "user-managed link"
    if name in excluded:
        return "excluded"
    o, n, i = name in old, name in new, name in present
    if n and i and same_tree(new_root / name, installed / name):
        return "already current"
    if o and n and same_tree(old_root / name, new_root / name):
        return "no-op"
    if o and i:
        clean = same_tree(old_root / name, installed / name)
        if n:
            return "modified, clean" if clean else "modified, customized"
        return "removed upstream, clean" if clean else "removed upstream, customized"
    if n and i:
        return "collision"
    if n:
        return "user-uninstalled" if o else "new upstream"
    if i:
        return "user-local"
    return "already gone"


def apply(ctx: Context, entries: list[Entry], new_skills: Path) -> list[str]:
    """Stage the actions that need no choice, from the new tree; return the skills still waiting for one.

    Each action is safe to repeat: a run that resumes the same entries finishes a skill whose old folder went to
    the trash before its new one was copied, instead of seeing it as uninstalled.
    """
    ws, folder = ctx.ws, ctx.target.skills
    root = ctx.root_for(folder)
    waiting = []
    for entry in entries:
        dest, source = folder / entry.name, new_skills / entry.name
        if entry.action == "pending":
            waiting.append(entry.name)
            continue
        if entry.action not in ("replace", "rename", "remove", "copy"):
            continue
        if entry.action != "remove" and dest.is_dir() and not dest.is_symlink() and same_tree(source, dest):
            gone = folder / entry.renamed_from if entry.action == "rename" and entry.renamed_from else None
            if gone is None or not gone.exists():
                continue  # done by a run before this one
        gone = folder / entry.renamed_from if entry.action == "rename" and entry.renamed_from else dest
        if entry.action != "copy" and (gone.exists() or gone.is_symlink()):
            ws.remove(gone, root=root)
            ws.change(gone, "", Action.removed)
            if entry.action == "remove":
                ws.warnings.append(f"{entry.name} was removed upstream, so it was moved to the trash: {gone}")
            ws.apply()
        if entry.action != "remove":
            copy_tree(ws, source, dest, root=root)
            ws.change(dest, "", Action.changed if entry.action == "replace" else Action.added)
            ws.apply()
    return waiting
