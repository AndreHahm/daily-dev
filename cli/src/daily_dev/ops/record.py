"""The install record (I7, I14): written first, and marked complete (``lastUpdateHead``) last."""

import re

from daily_dev.core import gitops
from daily_dev.core.records import REMOVE
from daily_dev.core.result import Action
from daily_dev.ops.base import Context
from daily_dev.ops.instructions import files

CONTRIBUTE = "dd-contribute-daily-dev"


def start(ctx: Context) -> None:
    """The choices later steps read: excluded skills, and in Repository scope the root, tracking, and file."""
    edits = [ctx.edit(("excludeSkills",), excluded(ctx))]
    if ctx.repository:
        edits.append(ctx.edit(("root",), str(ctx.target.root)))
        tracked = ctx.answer("skillsTracked")
        if tracked is not None:
            edits.append(ctx.edit(("skillsTracked",), tracked == "commit"))
        name = ctx.answer("instructions")
        if isinstance(name, str):
            edits.append(ctx.edit(("instructions",), name))
    elif ctx.answer("instructionsTarget") in ("project", "both"):
        # A repository's own file, which uninstall finds only through the record.
        own = ctx.target.instructions
        written = sorted({*_strings(_current(ctx).get("instructionsFiles")), *(str(p) for p, _ in files(ctx))})
        edits.append(ctx.edit(("instructionsFiles",), [p for p in written if p != str(own)]))
    ctx.ws.record(ctx.target.record, edits)


def _strings(value: object) -> list[str]:
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def excluded(ctx: Context) -> list[str]:
    """The recorded exclusion list, else the answer; clone mode always leaves out the contribute skill."""
    current = _current(ctx).get("excludeSkills")
    chosen = ctx.answer("excludeSkills")
    names = list(current) if isinstance(current, list) else list(chosen) if isinstance(chosen, list) else []
    if ctx.repo_mode == "clone" and CONTRIBUTE not in names:
        names.append(CONTRIBUTE)
    return names


def _current(ctx: Context) -> dict:
    obj = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    return obj if isinstance(obj, dict) else {}


def config_version(ctx: Context) -> int:
    text = ctx.source("MIGRATION.md").read_text(encoding="utf-8")
    return max((int(n) for n in re.findall(r"^## Version (\d+):", text, re.MULTILINE)), default=0)


def finish(ctx: Context) -> None:
    """Mark the install as existing, only after every other step succeeded."""
    link = ctx.answer("skillMode") == "link"
    ctx.ws.record(
        ctx.target.record,
        [
            ctx.edit(("linkSkills",), True if link else REMOVE),
            ctx.edit(("configVersion",), config_version(ctx)),
            ctx.edit(("lastUpdateHead",), gitops.head(ctx.clone)),
        ],
    )


def remove(ctx: Context) -> None:
    """Remove the edition's object from its record (D8), and a Repository record once it holds nothing else."""
    ws, path = ctx.ws, ctx.target.record
    raw = ws.read_json(path) or {}
    if ctx.edition.name not in raw:
        return
    if ctx.repository and set(raw) == {ctx.edition.name}:
        ws.remove(path)
        ws.change(path, "", Action.removed)
    else:
        ws.record(path, [ctx.edit((), REMOVE)])
