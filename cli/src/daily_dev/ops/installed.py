"""What an install's record says it put in place (``installed``), checked before uninstall acts on it.

Uninstall removes the skills and instruction sections the record names, so it works without the clone. A
record whose names would point anywhere else is refused as a whole, never skipped in part.
"""

import os
from pathlib import Path

from pydantic import ValidationError

from daily_dev.core import gitops, records
from daily_dev.core.result import Refused
from daily_dev.ops.base import Context


class BadRecord(Refused):
    code = "bad-record"


def _object(ctx: Context) -> dict:
    obj = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    return obj if isinstance(obj, dict) else {}


def instruction_files(ctx: Context) -> list[str]:
    """The instruction files install recorded besides the edition's own one."""
    value = _object(ctx).get("instructionsFiles")
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def _problems(error: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, e['loc'])) or 'the record'}: {e['msg']}" for e in error.errors())


def recorded(ctx: Context) -> records.Installed | None:
    """The validated ``installed`` object, or None for a record without one (an older or interrupted install).

    Raises BadRecord when a skill name is not a Daily-Dev one, or a section names a file the record does not.
    """
    value = _object(ctx).get("installed")
    if value is None:
        return None
    try:
        found = records.Installed.model_validate(value)
    except ValidationError as error:
        msg = f"the {ctx.edition.title} record in {ctx.target.record} is not valid ({_problems(error)}); nothing was removed"
        raise BadRecord(msg) from error
    named = {str(ctx.target.instructions), *instruction_files(ctx)}
    stray = sorted({s.file for s in found.sections if s.file not in named})
    if stray:
        msg = (
            f"the {ctx.edition.title} record in {ctx.target.record} lists instruction sections in "
            f"{', '.join(stray)}, which is not one of its instruction files, as an interrupted install or "
            "install --reconfigure leaves it; nothing was removed. Run daily-dev install to finish that run, then "
            "uninstall again"
        )
        raise BadRecord(msg)
    return found


def check(ctx: Context) -> None:
    """Refuse a record file that does not validate, since every record write would fail on it, and a bad
    ``installed``."""
    path = ctx.target.record
    try:
        raw = ctx.ws.read_json(path) or {}
        records.model_for(path).model_validate(raw)
    except ValidationError as error:
        msg = f"the record {path} is not valid ({_problems(error)}); nothing was removed"
        raise BadRecord(msg) from error
    except ValueError as error:
        msg = f"the record {path} cannot be read ({error}); nothing was removed"
        raise BadRecord(msg) from error
    _at_repository_roots(ctx)
    recorded(ctx)


def _at_repository_roots(ctx: Context) -> None:
    """Refuse a recorded instruction file besides the edition's own one that is not at a repository's top level.

    Install records only a repository's own instructions file there. An entry whose file is gone has nothing to
    remove, so it never refuses: a deleted or moved repository must not block uninstall.
    """
    for name in instruction_files(ctx):
        path = Path(name)
        if not path.exists() and not path.is_symlink():
            continue
        top = gitops.toplevel(path.parent) if path.parent.is_dir() else None
        if top is None or os.path.realpath(top) != os.path.realpath(path.parent):
            msg = (
                f"the {ctx.edition.title} record in {ctx.target.record} lists {path} as an instructions file, which "
                "is not at the top level of a git repository; nothing was removed"
            )
            raise BadRecord(msg)


def without_files(ctx: Context, gone: list[Path]) -> list[records.Edit]:
    """The record edit that drops the recorded sections of ``gone``, the files an instructions change leaves.

    It goes into the same record write that stops naming those files, so the record never lists a section in a
    file it does not name.
    """
    value = _object(ctx).get("installed")
    if not isinstance(value, dict) or not isinstance(value.get("sections"), list):
        return []
    drop = {str(p) for p in gone}
    kept = [s for s in value["sections"] if not (isinstance(s, dict) and s.get("file") in drop)]
    return [] if len(kept) == len(value["sections"]) else [ctx.edit(("installed", "sections"), kept)]


def sections(ctx: Context) -> dict[Path, list[str]] | None:
    """The recorded section titles by file, or None for a record without ``installed``."""
    found = recorded(ctx)
    if found is None:
        return None
    out: dict[Path, list[str]] = {}
    for section in found.sections:
        out.setdefault(Path(section.file), []).append(section.title)
    return out
