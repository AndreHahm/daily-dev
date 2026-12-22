"""The Claude Code edition's migrations; ``claude/MIGRATION.md`` is their changelog."""

from typing import Any

from daily_dev.core.answers import Answer
from daily_dev.core.editions import Scope
from daily_dev.core.records import REMOVE, TOP_LEVEL_KEYS
from daily_dev.core.result import Action
from daily_dev.ops import claude_settings, presets, questions
from daily_dev.ops.base import Context
from daily_dev.update.migrations.base import (
    RENAME_NOTE,
    Blocked,
    Migration,
    Step,
    backfill,
    folder_ignore,
    has_old_excluded,
    offer,
    record_ref,
    rename_excluded,
    transition,
)

LEGACY_KEYS = TOP_LEVEL_KEYS


# Version 1: an install by `npx skills`, which the CLI reports instead of migrating.


def _npx_install(step: Step) -> bool:
    link = step.ctx.target.skills / "finalize"
    agents = step.ctx.home / ".agents" / "skills"
    return link.is_symlink() and link.resolve().is_relative_to(agents.resolve())


def _report_npx(step: Step) -> None:
    msg = (
        f"{step.ctx.target.skills / 'finalize'} links into ~/.agents/skills, an install by npx skills; "
        "follow Version 1 of claude/MIGRATION.md by hand, or remove those skills and run daily-dev install"
    )
    raise Blocked(msg)


# Skill permissions, in the Claude settings file that holds them.


def _allow(step: Step) -> list[Any]:
    data = step.ctx.ws.read_json(step.ctx.target.settings("sl")) or {}
    perms = data.get("permissions")
    allow = perms.get("allow") if isinstance(perms, dict) else None
    return allow if isinstance(allow, list) else []


def _rules_now(step: Step) -> set[str]:
    """The string rules in ``allow``; an entry of another type stays where it is, untouched."""
    return {r for r in _allow(step) if isinstance(r, str)}


def _set_allow(step: Step, allow: list[Any], added: list[str], removed: list[str]) -> None:
    ws, sl = step.ctx.ws, step.ctx.target.settings("sl")
    data = ws.read_json(sl) or {}
    data.setdefault("permissions", {})["allow"] = allow
    ws.write_json(sl, data, root=step.ctx.root_for(sl))
    for rule in removed:
        ws.change(sl, "permissions.allow", Action.removed, rule)
    for rule in added:
        ws.change(sl, "permissions.allow", Action.added, rule)


def _rules(names: list[str]) -> set[str]:
    return {r for n in names for r in (f"Skill({n})", f"Skill({n} *)")}


def _ours(step: Step) -> set[str]:
    """The skill rules of Daily-Dev's skills, under their names before and after the ``dd-`` prefix."""
    return _rules([*step.names, *step.renames()])


def _auto(step: Step) -> bool:
    answer: Answer | None = step.ctx.answer("autoMode")
    return answer == "auto"


# Version 2: remove the skill permissions in auto mode. Only Daily-Dev's skills' rules go; the shell flow took
# every Skill(...) rule, but a rule for another skill is the user's own.


def _has_skill_rules(step: Step) -> bool:
    return bool(_ours(step) & _rules_now(step))


def _remove_skill_rules(step: Step) -> None:
    if not _auto(step):
        return
    allow, ours = _allow(step), _ours(step)
    mine = [r for r in allow if isinstance(r, str) and r in ours]
    _set_allow(step, [r for r in allow if not (isinstance(r, str) and r in ours)], [], mine)


# Version 3: the edition's keys move from the top level of config.json into the claude object.


def _has_legacy_keys(step: Step) -> bool:
    return step.ctx.target.record == step.ctx.shared_config and any(k in step.raw for k in LEGACY_KEYS)


def _nest(step: Step) -> None:
    raw, obj = step.raw, step.record
    defaults: dict[str, Any] = {"excludeSkills": [], "configVersion": 0}
    edits = []
    for key in LEGACY_KEYS:
        if key in obj:
            pass  # a value already nested wins over the old top-level one
        elif key in raw:
            edits.append((("claude", key), raw[key]))
        elif key in defaults:
            edits.append((("claude", key), defaults[key]))
        if key in raw:
            edits.append(((key,), REMOVE))
    step.ctx.ws.record(step.ctx.target.record, edits)


# Version 4: allow Daily-Dev's installed skills outside auto mode.


def _installed(step: Step) -> list[str]:
    """Daily-Dev's installed skill folders, each under the name it has now.

    Before Version 6 an install still has the old names, as the shell flow's clone did before its pull; their
    rules go in under those names, and Version 6 renames them with the folders.
    """
    excluded = step.record.get("excludeSkills")
    skipped = {n for n in excluded if isinstance(n, str)} if isinstance(excluded, list) else set()
    old = {new: name for name, new in step.renames().items()}
    folder = step.ctx.target.skills
    out = []
    for name in step.names:
        forms = list(dict.fromkeys((name, old.get(name, name))))
        if not skipped & set(forms):
            out += [n for n in forms if (folder / n).is_dir()]
    return out


def _missing_rules(step: Step) -> list[str]:
    have = _rules_now(step)
    return [r for n in _installed(step) for r in (f"Skill({n})", f"Skill({n} *)") if r not in have]


def _add_skill_rules(step: Step) -> None:
    if _auto(step):
        return
    missing = _missing_rules(step)
    if missing:
        claude_settings.claim_rules(step.ctx, missing)
    _set_allow(step, [*_allow(step), *missing], missing, [])


# Version 5: the task tools.


def _task_tools_off(step: Step) -> bool:
    env = (step.ctx.ws.read_json(step.ctx.target.settings("s")) or {}).get("env")
    return not (isinstance(env, dict) and env.get(claude_settings.TASK_TOOLS) == "1")


def _task_tools(step: Step) -> None:
    ws, s = step.ctx.ws, step.ctx.target.settings("s")
    data = ws.read_json(s) or {}
    env = data.get("env")
    if not isinstance(env, dict):
        env = data["env"] = {}
    env[claude_settings.TASK_TOOLS] = "1"
    ws.write_json(s, data, root=step.ctx.root_for(s))
    ws.change(s, f"env.{claude_settings.TASK_TOOLS}", Action.added, "1")


# Version 6: the dd- prefix, in excludeSkills and in the skill permissions.


def _old_names(step: Step) -> bool:
    old = _rules(list(step.renames()))
    return has_old_excluded(step) or bool(old & _rules_now(step))


def _rename(step: Step) -> None:
    rename_excluded(step)
    mapping = step.renames()
    renamed: dict[str, str] = {}
    for old, new in mapping.items():
        renamed[f"Skill({old})"] = f"Skill({new})"
        renamed[f"Skill({old} *)"] = f"Skill({new} *)"
    allow = _allow(step)
    old = [r for r in allow if isinstance(r, str) and r in renamed]
    if not old:
        return
    result, seen = [], set()
    for rule in allow:
        if isinstance(rule, str):
            rule = renamed.get(rule, rule)
            if rule in seen:
                continue
            seen.add(rule)
        result.append(rule)
    _set_allow(step, result, [renamed[r] for r in old], old)


# Versions 7 to 9: offers whose answers the refresh applies.


def _secret_value(ctx: Context) -> dict[str, Any]:
    answer = ctx.answer("secretProtection")
    if answer == "skip":
        return {"enabled": False}
    chosen = []
    if answer == "hooks-baseline":
        chosen.append(presets.BASELINE)
        if ctx.answer("tripwires") == "yes":
            chosen.append(presets.TRIPWIRES)
    return {"enabled": True, "presets": chosen, "managedDeny": []}


def _continuation_value(ctx: Context) -> dict[str, Any]:
    return {"enabled": ctx.answer("taskContinuation") == "enable"}


def _shims_value(ctx: Context) -> dict[str, Any]:
    return {"enabled": ctx.answer("pythonShims") == "enable"}


def _presets_value(ctx: Context) -> dict[str, Any]:
    chosen = {"readonly": [presets.READONLY], "readonly-dev": [presets.READONLY, presets.DEV_TOOLS]}
    return {"presets": chosen.get(str(ctx.answer("permissionPresets")), []), "managed": {k: [] for k in presets.KINDS}}


MIGRATIONS: tuple[Migration, ...] = (
    Migration(1, "Migrate from npx skills", _npx_install, _report_npx),
    Migration(
        2,
        "Remove skill permissions in auto mode",
        _has_skill_rules,
        _remove_skill_rules,
        lambda s: [questions.auto_mode(s.ctx)],
    ),
    Migration(3, "Nest the edition's config keys", _has_legacy_keys, _nest),
    Migration(
        4,
        "Allow Daily-Dev skills outside auto mode",
        lambda s: bool(_missing_rules(s)),
        _add_skill_rules,
        lambda s: [questions.auto_mode(s.ctx)],
    ),
    Migration(
        5,
        "Enable the task tools",
        _task_tools_off,
        _task_tools,
        note="the task tools setting takes effect in new sessions",
    ),
    Migration(6, "Prefix Daily-Dev skills with dd-", _old_names, _rename, note=RENAME_NOTE),
    offer(7, "secretProtection", questions.secret_protection, _secret_value),
    offer(8, "taskContinuation", lambda c: [questions.task_continuation(c)], _continuation_value),
    offer(9, "permissionPresets", lambda c: [questions.permission_presets(c)], _presets_value),
    transition(10),
    backfill(11, claude_settings.matching),
    record_ref(12),
    offer(
        13,
        "pythonShims",
        lambda c: [questions.python_shims(c)],
        _shims_value,
        scopes=frozenset({Scope.user, Scope.repository}),
    ),
    folder_ignore(14),
)
