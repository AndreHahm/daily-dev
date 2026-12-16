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
from daily_dev.core.answers import Option, Question
from daily_dev.core.result import Action
from daily_dev.ops import record
from daily_dev.ops.base import Context, copy_tree
from daily_dev.update import changelog, merge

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


O = Option
# The choices of each category that needs one, the safe answer --yes takes first. Each maps to an action.
CHOICES: dict[str, tuple[tuple[Option, str], ...]] = {
    "modified, customized": (
        (
            O(
                "merge",
                "Merge",
                "Prepare a merge of upstream's changes into yours, which /dd-update-daily-dev completes",
            ),
            "merge",
        ),
        (O("overwrite", "Overwrite", "Replace yours with upstream's; your copy goes to the trash"), "replace"),
        (O("skip", "Skip", "Keep yours unchanged this time"), "none"),
        (O("exclude", "Exclude", "Keep yours and leave it out of future updates"), "exclude"),
    ),
    "renamed, customized": (
        (
            O(
                "migrate",
                "Migrate",
                "Prepare a merge of yours into the renamed skill, which /dd-update-daily-dev completes",
            ),
            "merge",
        ),
        (O("skip", "Skip", "Keep yours under the old name, without the renamed one"), "none"),
        (O("exclude", "Exclude", "Skip, and leave both names out of future updates"), "exclude"),
    ),
    "removed upstream, customized": (
        (O("keep", "Keep", "Leave your copy installed; later updates leave it alone as your own skill"), "none"),
        (O("remove", "Remove", "Move your customized copy to the trash"), "remove"),
        (O("exclude", "Exclude", "Leave it installed and out of future updates"), "exclude"),
    ),
    "collision": (
        (O("keep", "Keep", "Keep yours and skip the upstream skill of the same name"), "none"),
        (O("overwrite", "Overwrite", "Replace yours with the upstream skill; yours goes to the trash"), "replace"),
        (O("exclude", "Exclude", "Keep yours and leave this name out of future updates"), "exclude"),
    ),
}
TEXT = {
    "modified, customized": "{name} changed upstream, and you customized your copy.",
    "renamed, customized": "{old} was renamed upstream to {name}, and you customized your copy.",
    "removed upstream, customized": "{name} was removed upstream, and you customized your copy.",
    "collision": "{name} is installed, and upstream now has a different skill of the same name.",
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

    def question(self, ctx: Context) -> Question | None:
        choices = CHOICES.get(self.category)
        if choices is None:
            return None
        text = TEXT[self.category].format(name=self.name, old=self.renamed_from)
        return Question(f"{ctx.prefix}.skill.{self.name}", text, tuple(o for o, _ in choices))

    def resolved(self, answer: Any) -> str:
        """The action once the user chose: a choice's action, or pending without one."""
        for option, action in CHOICES.get(self.category, ()):
            if option.value == answer:
                return action
        return self.action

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


def _pending(ctx: Context) -> dict[str, dict[str, Any]]:
    obj = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    value = obj.get("pendingMerges") if isinstance(obj, dict) else None
    return {k: v for k, v in value.items() if isinstance(v, dict)} if isinstance(value, dict) else {}


def _reusable(earlier: dict[str, Any] | None, merges: "Merges", installed: Path) -> bool:
    """A merge prepared for this same head from the copy still installed, which may hold the user's edits."""
    if earlier is None or earlier.get("head") != merges.head:
        return False
    prepared = Path(str(earlier.get("folder")))
    return (prepared / "manifest.json").is_file() and same_tree(prepared / "ours", installed)


def _drop_merge(ctx: Context, name: str, entry: dict[str, Any]) -> None:
    """Forget a pending merge the user no longer wants; its folder goes to the trash."""
    folder = Path(str(entry.get("folder")))
    if merge.inside(ctx.home, folder) and folder.exists():
        ctx.ws.remove(folder)
        ctx.ws.change(folder, "", Action.removed)
    merge.forget(ctx, name)
    ctx.ws.apply()


@dataclass(frozen=True)
class Merges:
    """Where the merges of one install go, and the trees they are made from."""

    run_id: str
    install: str
    old: Path
    new: Path
    head: str
    base_ref: str | None


def apply(ctx: Context, entries: list[Entry], new_skills: Path, merges: Merges | None = None) -> list[str]:
    """Stage each skill's action, the user's choice included; return the skills that keep the install waiting.

    Each action is safe to repeat: a run that resumes the same entries finishes a skill whose old folder went to
    the trash before its new one was copied, instead of seeing it as uninstalled. A merge leaves the installed
    copy as it is and waits until ``update --finish-merges`` installs its result.
    """
    ws, folder = ctx.ws, ctx.target.skills
    root = ctx.root_for(folder)
    waiting, excluded = [], []
    pending = _pending(ctx)
    for entry in entries:
        action = entry.resolved(ctx.answer(f"skill.{entry.name}"))
        dest, source = folder / entry.name, new_skills / entry.name
        if action == "pending":
            waiting.append(entry.name)
            continue
        if action != "merge" and entry.name in pending:
            _drop_merge(ctx, entry.name, pending[entry.name])  # the user chose otherwise this time
        if action == "exclude":
            excluded += [n for n in (entry.name, entry.renamed_from) if n]
            continue
        if action == "merge":
            earlier = pending.get(entry.name)
            old_name = entry.renamed_from or entry.name
            if merges is not None and not _reusable(earlier, merges, folder / old_name):
                if earlier is not None:
                    ws.warnings.append(
                        f"the merge of {entry.name} prepared before stays in {earlier.get('folder')}; a new one "
                        "is prepared from the copy installed now"
                    )
                trees = (merges.old / old_name, folder / old_name, merges.new / entry.name)
                merge.hand_off(
                    ctx,
                    merges.run_id,
                    merges.install,
                    entry.name,
                    trees,
                    merges.head,
                    base_ref=merges.base_ref,
                    renamed_from=entry.renamed_from,
                )
                ws.apply()
            waiting.append(entry.name)
            continue
        if action not in ("replace", "rename", "remove", "copy"):
            continue
        if action != "remove" and dest.is_dir() and not dest.is_symlink() and same_tree(source, dest):
            gone = folder / entry.renamed_from if action == "rename" and entry.renamed_from else None
            if gone is None or not gone.exists():
                continue  # done by a run before this one
        gone = folder / entry.renamed_from if action == "rename" and entry.renamed_from else dest
        if action != "copy" and (gone.exists() or gone.is_symlink()):
            ws.remove(gone, root=root)
            ws.change(gone, "", Action.removed)
            if entry.category == "removed upstream, clean":
                ws.warnings.append(f"{entry.name} was removed upstream, so it was moved to the trash: {gone}")
            ws.apply()
        if action != "remove":
            copy_tree(ws, source, dest, root=root)
            ws.change(dest, "", Action.changed if action == "replace" else Action.added)
            ws.apply()
    if excluded:
        names = list(dict.fromkeys([*record.excluded(ctx), *excluded]))
        ws.record(ctx.target.record, [ctx.edit(("excludeSkills",), names)])
        ws.apply()
    return waiting
