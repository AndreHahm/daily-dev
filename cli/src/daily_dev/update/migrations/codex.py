"""The Codex edition's migrations; ``codex/MIGRATION.md`` is their changelog."""

from typing import Any

from daily_dev.core import tomlfile
from daily_dev.core.editions import Scope
from daily_dev.core.result import Action
from daily_dev.ops import codex_settings, questions
from daily_dev.ops.base import Context
from daily_dev.update.migrations.base import (
    RENAME_NOTE,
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

# Version 1: the codex object. An install the update finds has its commit recorded, so only the defaults are missing.


def _initial(step: Step) -> None:
    if not isinstance(step.record.get("excludeSkills"), list):
        step.ctx.ws.record(step.ctx.target.record, [step.ctx.edit(("excludeSkills",), [])])


def _rename(step: Step) -> None:
    rename_excluded(step)


# Version 4: the plan tool.


def _plan_tool_off(step: Step) -> bool:
    doc = step.ctx.ws.read_toml(step.ctx.target.settings("toml"))
    return tomlfile.plain_value(tomlfile.get(doc, codex_settings.plan_tool_key(doc))) is not True


def _plan_tool(step: Step) -> None:
    ws, toml = step.ctx.ws, step.ctx.target.settings("toml")
    doc = ws.read_toml(toml)
    key = codex_settings.plan_tool_key(doc)
    if tomlfile.set_key(doc, key, True):
        ws.write_toml(toml, doc, root=step.ctx.root_for(toml))
        ws.change(toml, ".".join(key), Action.changed, True)


def _enabled(feature: str) -> Any:
    def value(ctx: Context) -> dict[str, Any]:
        return {"enabled": ctx.answer(feature) == "enable"}

    return value


MIGRATIONS: tuple[Migration, ...] = (
    Migration(1, "Initialize the Codex edition", lambda s: "configVersion" not in s.record, _initial),
    Migration(
        2,
        "Prefix Daily-Dev skills with dd-",
        has_old_excluded,
        _rename,
        note=RENAME_NOTE,
    ),
    offer(3, "secretProtection", questions.secret_protection, _enabled("secretProtection")),
    Migration(
        4,
        "Enable the plan tool",
        _plan_tool_off,
        _plan_tool,
        note="the plan tool setting takes effect in new sessions",
    ),
    offer(5, "taskContinuation", lambda c: [questions.task_continuation(c)], _enabled("taskContinuation")),
    transition(6),
    backfill(7, codex_settings.matching),
    record_ref(8),
    offer(
        9,
        "pythonShims",
        lambda c: [questions.python_shims(c)],
        _enabled("pythonShims"),
        scopes=frozenset({Scope.user, Scope.repository}),
    ),
    folder_ignore(10),
)
