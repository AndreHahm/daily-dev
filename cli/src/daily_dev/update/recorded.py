"""The answers an update gives the install steps it reruns: each install's recorded choices.

So the refresh converges every install on what the user chose before, without asking again. A choice the record
does not hold is left out, and the update asks it (``autoMode``) or the step skips it.
"""

import dataclasses
from typing import Any

from daily_dev.core import tomlfile
from daily_dev.core.answers import Answer
from daily_dev.ops import codex_settings, instructions, questions
from daily_dev.ops.base import Context


def _obj(ctx: Context) -> dict[str, Any]:
    obj = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    return obj if isinstance(obj, dict) else {}


def _instructions_target(ctx: Context, rec: dict[str, Any]) -> str:
    """Which instruction files the update writes: as recorded, or for an older record, the files that hold the
    additions now (the edition's own file only when it exists)."""
    chosen = rec.get("instructionsTarget")
    others = instructions.recorded(ctx)
    if chosen == "user" or (chosen is None and not others):
        return "user"
    if chosen == "project" or (chosen is None and not ctx.ws.exists(ctx.target.instructions)):
        return instructions.RECORDED_ONLY
    return instructions.RECORDED


def answers(ctx: Context) -> dict[str, Answer]:
    """The recorded choices, as answers to install's questions under this install's prefix."""
    rec, p = _obj(ctx), ctx.prefix
    out: dict[str, Answer] = {}
    excluded = rec.get("excludeSkills")
    if isinstance(excluded, list):
        out[f"{p}.excludeSkills"] = [n for n in excluded if isinstance(n, str)]
    out[f"{p}.skillMode"] = "link" if rec.get("linkSkills") is True else "copy"
    if ctx.repository:
        out[f"{p}.skillsTracked"] = "commit" if rec.get("skillsTracked") is True else "keep"
        name = rec.get("instructions")
        if isinstance(name, str):
            out[f"{p}.instructions"] = name
    elif ctx.edition.user_instruction_targets:
        out[f"{p}.instructionsTarget"] = _instructions_target(ctx, rec)
    added = rec.get("settingsAdded")
    added = added if isinstance(added, list) else []
    if "toml" in ctx.edition.settings:
        feature = "features.default_mode_request_user_input" in added
        out[f"{p}.userInput"] = "enable" if feature else "skip"
        out[f"{p}.maxThreads"] = "raise" if "agents.max_threads" in added else "skip"
        if ctx.repository:
            doc = ctx.ws.read_toml(ctx.target.user_settings("toml"))
            out[f"{p}.trust"] = "add" if tomlfile.get(doc, codex_settings.trust_entry(ctx)) else "prompt"
    asked = dataclasses.replace(ctx, answers=dict(out))
    for question in [questions.auto_mode(asked)] if "sl" in ctx.edition.settings else []:
        if question.yes is not None:
            out[question.id] = question.yes
    for question in questions.secret_protection(asked):
        if question.yes is not None:
            out[question.id] = question.yes
            asked.answers[question.id] = question.yes
    for question in questions.secret_protection(asked):  # the tripwire follow-up, now that the first is known
        if question.yes is not None:
            out[question.id] = question.yes
    extra = [questions.task_continuation(asked), questions.python_shims(asked)]
    if ctx.edition.presets is not None:
        extra.append(questions.permission_presets(asked))
    for question in extra:
        if question.yes is not None:
            out[question.id] = question.yes
    out[f"{p}.agentBrowser"] = "skip"
    return out
