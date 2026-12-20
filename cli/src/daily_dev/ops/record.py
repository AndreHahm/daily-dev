"""The install record (I7, I14): written first, and marked complete (``ref``) last, with what it installed."""

import os
from pathlib import Path
from typing import Any

from daily_dev.core import gitops, records
from daily_dev.core.records import REMOVE, TOP_LEVEL_KEYS, top_level_legacy
from daily_dev.core.result import Action
from daily_dev.core.target import config_override
from daily_dev.core.validate import SKILL_NAME
from daily_dev.ops import instructions
from daily_dev.ops.base import Context, _differs
from daily_dev.ops.instructions import files

CONTRIBUTE = "dd-contribute-daily-dev"


def start(ctx: Context) -> None:
    """The choices later steps read: excluded skills, and in Repository scope the root, tracking, and file.

    It also records the config home the install writes to when the variable named one (``configHome``), so a later
    run with another value refuses instead of writing where the harness does not read.
    """
    edits = [ctx.edit(("excludeSkills",), excluded(ctx))]
    if ctx.target.uses_config_home:
        override = config_override(ctx.edition)
        edits.append(ctx.edit(("configHome",), str(override) if override is not None else REMOVE))
    auto = ctx.answer("autoMode")
    if isinstance(auto, str):
        edits.append(ctx.edit(("autoMode",), auto))
    if ctx.repository:
        edits.append(ctx.edit(("root",), str(ctx.target.root)))
        tracked = ctx.answer("skillsTracked")
        if tracked is not None:
            edits.append(ctx.edit(("skillsTracked",), tracked == "commit"))
        name = ctx.answer("instructions")
        if isinstance(name, str):
            edits.append(ctx.edit(("instructions",), name))
    target = ctx.answer("instructionsTarget")
    if not ctx.repository and target in ("user", "project", "both"):
        edits.append(ctx.edit(("instructionsTarget",), target))  # an update writes to the same files
    if not ctx.repository and target in ("project", "both"):
        # A repository's own file, which uninstall finds only through the record.
        own = ctx.target.instructions
        written = sorted({*_strings(_current(ctx).get("instructionsFiles")), *(str(p) for p, _ in files(ctx))})
        edits.append(ctx.edit(("instructionsFiles",), [p for p in written if p != str(own)]))
    ctx.ws.record(ctx.target.record, edits)


def _strings(value: object) -> list[str]:
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def excluded(ctx: Context) -> list[str]:
    """The recorded exclusion list, else the answer (the answer first when reconfiguring); clone mode always
    leaves out the contribute skill."""
    current = _current(ctx).get("excludeSkills")
    chosen = ctx.answer("excludeSkills")
    if ctx.reconfigure and isinstance(chosen, list):
        current = None
    names = list(current) if isinstance(current, list) else list(chosen) if isinstance(chosen, list) else []
    if ctx.repo_mode == "clone" and CONTRIBUTE not in names:
        names.append(CONTRIBUTE)
    return names


def _current(ctx: Context) -> dict:
    obj = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    return obj if isinstance(obj, dict) else {}


def _link_mode(ctx: Context) -> bool:
    answer = ctx.answer("skillMode")
    return answer == "link" if answer is not None else _current(ctx).get("linkSkills") is True


def owned(ctx: Context, name: str, *, present_only: bool = True) -> bool:
    """Whether the install's entry for skill ``name`` is Daily-Dev's, so uninstall may remove it.

    A link counts only when it points into the clone's skills, and a real folder only in copy mode, since link
    mode leaves a folder there as the user's own. Without ``present_only``, a missing entry counts, and in link
    mode so does a folder install replaces with a link, but not a customized copy the user chose to keep.
    """
    dest = ctx.target.skills / name
    if dest.is_symlink():
        clone_skills = os.path.realpath(ctx.clone / ctx.edition.source / "skills")
        return Path(os.path.realpath(dest)).is_relative_to(clone_skills)
    if dest.is_dir():
        if not _link_mode(ctx):
            return True
        if ctx.add_only:
            return False  # an add-only run never replaces a folder with a link
        kept = ctx.answer("customized") == "keep" and _differs(ctx.source("skills", name), dest)
        return not present_only and not kept
    return not present_only


def installed(ctx: Context, *, present_only: bool = True) -> dict[str, Any]:
    """What the install has in place from its source: its skills, and the sections in its instructions files.

    The skills are the source's, without the excluded ones, and only those whose entry is Daily-Dev's
    (``owned``). Install puts every missing one in place, so it passes ``present_only=False``, which a dry run
    reports the same; the others count only what the install's skills folder holds.
    """
    skipped = set(excluded(ctx))
    source = ctx.source("skills")
    names = sorted(
        p.name
        for p in (source.iterdir() if source.is_dir() else [])
        if (p / "SKILL.md").is_file()
        and p.name not in skipped
        and SKILL_NAME.fullmatch(p.name)
        and owned(ctx, p.name, present_only=present_only)
    )
    sections = [{"file": str(path), "title": title} for path, title in instructions.present(ctx)]
    return {"skills": names, "sections": sections}


def complete(ctx: Context, ref: str, *, present_only: bool = True) -> list:
    """The record edits that mark the install as at ``ref``, with what it installed from there.

    A ``lastUpdateHead`` the migration could not convert goes now, since ``ref`` replaces it.
    """
    return [
        ctx.edit(("ref",), ref),
        ctx.edit(("installed",), installed(ctx, present_only=present_only)),
        ctx.edit(("lastUpdateHead",), REMOVE),
    ]


def finish(ctx: Context) -> None:
    """Mark the install as existing, only after every other step succeeded.

    ``ref`` is the commit the install read its parts from: the release a new install lands on, the commit an
    existing one is at, which an add-only run never moves, or for a link-mode install the clone's HEAD, which it
    follows. An add-only run leaves ``configVersion`` too: the migrations up to the current one are the update's.
    """
    link = ctx.answer("skillMode") == "link"
    ref = gitops.head(ctx.clone) if link or ctx.ref is None else ctx.ref
    edits = [ctx.edit(("linkSkills",), True if link else REMOVE)]
    if not ctx.add_only or not isinstance(_current(ctx).get("configVersion"), int):
        edits.append(ctx.edit(("configVersion",), ctx.edition.config_version))
    ctx.ws.record(ctx.target.record, [*edits, *complete(ctx, ref, present_only=False)])


def claim_only(ctx: Context) -> bool:
    """Whether the edition's record is only the claim an earlier uninstall kept on shared settings it left."""
    return records.claim_only((ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name))


def remove(ctx: Context, keep: dict[str, Any] | None = None) -> None:
    """Remove the edition's object from its record (D8), and a Repository record once it holds nothing else.

    With ``keep``, the claim on the shared settings the uninstall left in place, the object keeps only that, and in
    Repository scope its ``root``, so a later uninstall finds those settings and asks about them again.
    """
    ws, path = ctx.ws, ctx.target.record
    raw = ws.read_json(path) or {}
    # A User install an earlier daily-dev recorded with its keys at the top level goes with those keys.
    legacy = not ctx.repository and top_level_legacy(raw, ctx.edition.name)
    if ctx.edition.name not in raw and not legacy:
        return
    top: list = [((key,), REMOVE) for key in TOP_LEVEL_KEYS if legacy and key in raw]
    if keep is not None:
        claim = {**keep, **({"root": str(ctx.target.root)} if ctx.repository else {})}
        edits = [ctx.edit((key,), REMOVE) for key in _current(ctx) if key not in claim]
        ws.record(path, [*edits, *(ctx.edit((key,), value) for key, value in claim.items()), *top])
    elif ctx.repository and set(raw) == {ctx.edition.name}:
        ws.remove(path)
        ws.change(path, "", Action.removed)
    else:
        edits: list = [ctx.edit((), REMOVE)] if ctx.edition.name in raw else []
        ws.record(path, [*edits, *top])
