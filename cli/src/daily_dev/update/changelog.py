"""The changelog between two commits, as raw data: changed skills, commits, and changes to the additions.

The skill writes the prose summaries from it; the text output lists it as it is.
"""

from pathlib import Path
from typing import Any

from daily_dev.core import gitops


def _name_status(clone: Path, old: str, new: str, path: str) -> list[tuple[str, list[str]]]:
    out = gitops.git(["diff", "--name-status", "-M", "-z", "--end-of-options", old, new, "--", path], clone)
    parts = [p for p in out.split("\0") if p]
    entries, i = [], 0
    while i < len(parts):
        status = parts[i]
        width = 2 if status[:1] in ("R", "C") else 1
        entries.append((status[:1], parts[i + 1 : i + 1 + width]))
        i += 1 + width
    return entries


def _skill(path: str, prefix: str) -> str | None:
    rest = path.removeprefix(prefix)
    return rest.split("/", 1)[0] if rest != path and "/" in rest else None


def _moves(clone: Path, source: str, old: str, new: str) -> tuple[dict[str, str], set[str]]:
    """Skill folders git sees moved (new name to old), and every skill a change touched."""
    prefix = f"{source}/skills/"
    moves: dict[str, str] = {}
    touched: set[str] = set()
    for status, paths in _name_status(clone, old, new, prefix):
        names = [n for n in (_skill(p, prefix) for p in paths) if n]
        touched.update(names)
        if status == "R" and len(names) == 2 and names[0] != names[1] and paths[1].endswith("/SKILL.md"):
            moves[names[1]] = names[0]
    return moves, touched


def renames(clone: Path, source: str, old: str, new: str) -> dict[str, str]:
    """Skills renamed upstream, new name to old: a move only counts when the old folder is gone and the new one
    is new; otherwise it is a copy."""
    folder = f"{source}/skills"
    before, after = set(gitops.tree_names(clone, old, folder)), set(gitops.tree_names(clone, new, folder))
    moves, _ = _moves(clone, source, old, new)
    return {n: o for n, o in moves.items() if o not in after and n not in before}


def skills(clone: Path, source: str, old: str, new: str) -> list[dict[str, str]]:
    """Each changed skill once: added, removed, renamed (with its old name), or modified."""
    folder = f"{source}/skills"
    before, after = set(gitops.tree_names(clone, old, folder)), set(gitops.tree_names(clone, new, folder))
    _, touched = _moves(clone, source, old, new)
    renamed = renames(clone, source, old, new)
    out = []
    for name in sorted((touched - set(renamed.values())) | set(renamed)):
        if name in renamed:
            out.append({"name": name, "status": "renamed", "from": renamed[name]})
        elif name not in before:
            out.append({"name": name, "status": "added"})
        elif name not in after:
            out.append({"name": name, "status": "removed"})
        else:
            out.append({"name": name, "status": "modified"})
    return out


def commits(clone: Path, old: str, new: str, path: str) -> list[dict[str, str]]:
    out = gitops.git(["log", "--format=%h%x09%s", "--end-of-options", f"{old}..{new}", "--", path], clone)
    return [dict(zip(("commit", "subject"), line.split("\t", 1), strict=True)) for line in out.splitlines() if line]


def additions(clone: Path, source: str, old: str, new: str) -> dict[str, Any] | None:
    path = f"{source}/ADDITIONS.md"
    entries = _name_status(clone, old, new, path)
    if not entries:
        return None
    status = {"A": "added", "D": "removed"}.get(entries[0][0], "modified")
    return {"status": status, "diff": gitops.git(["diff", "--end-of-options", old, new, "--", path], clone)}


def build(clone: Path, source: str, old: str, new: str) -> dict[str, Any]:
    return {
        "from": old,
        "to": new,
        "skills": skills(clone, source, old, new),
        "commits": commits(clone, old, new, f"{source}/skills/"),
        "additions": additions(clone, source, old, new),
    }
