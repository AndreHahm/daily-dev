"""Claude Code settings (I10, I11, I19): skill permissions, the task tools, and the status line."""

import re

from daily_dev.core.result import Action
from daily_dev.ops import skills
from daily_dev.ops.base import Context

TASK_TOOLS = "CLAUDE_CODE_ENABLE_TODO_TOOLS"
RULE = re.compile(r"Skill\((dd-[a-z0-9-]+)(?: \*)?\)")
RULES = "skillRules"  # the record key of the skill permission rules install added
STATUS_LINE = {
    "type": "command",
    "command": "jq -r '\"\\(.context_window.remaining_percentage // 100 | floor)% context left\"'",
}


def plan(ctx: Context, *, status_line: bool = True) -> None:
    """The task tools, the skill permissions outside auto mode, and the status line (left out by an update)."""
    ws, t = ctx.ws, ctx.target
    s, sl = t.settings("s"), t.settings("sl")
    shared = ws.read_json(s) or {}
    env = shared.setdefault("env", {})
    if env.get(TASK_TOOLS) != "1":
        env[TASK_TOOLS] = "1"
        ctx.claim_settings([f"env.{TASK_TOOLS}"])
        ws.write_json(s, shared, root=ctx.root_for(s))
        ws.change(s, f"env.{TASK_TOOLS}", Action.added, "1")
    personal = ws.read_json(sl) or {}
    changed = False
    if ctx.answer("autoMode") != "auto":
        allow = personal.setdefault("permissions", {}).setdefault("allow", [])
        added = [r for r in rules(skills.names(ctx)) if r not in allow]
        if added:
            claim_rules(ctx, added)  # recorded before the write, so only these are ever removed
        for rule in added:
            allow.append(rule)
            ws.change(sl, "permissions.allow", Action.added, rule)
            changed = True
    current = personal.get("statusLine")
    if not status_line:
        current = STATUS_LINE  # an update leaves the status line as it is
    if current is None:
        ctx.claim_settings(["statusLine"])
        personal["statusLine"] = STATUS_LINE
        ws.change(sl, "statusLine", Action.added, STATUS_LINE["command"])
        changed = True
    elif current != STATUS_LINE:
        ws.warnings.append(f"kept your own status line in {sl}")
    if changed:
        ws.write_json(sl, personal, root=ctx.root_for(sl))


def rules(names: list[str]) -> list[str]:
    """The skill permission rules install adds for each skill."""
    return [r for n in names for r in (f"Skill({n})", f"Skill({n} *)")]


def recorded_rules(ctx: Context) -> list[str]:
    """The skill rules the record holds as added by Daily-Dev (``skillRules``); none for an older install."""
    obj = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    value = obj.get(RULES) if isinstance(obj, dict) else None
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def kept_rules(ctx: Context) -> list[str]:
    """The recorded skill rules still in the allow list, which the record keeps claiming when they stay."""
    data = ctx.ws.read_json(ctx.target.settings("sl")) or {}
    perms = data.get("permissions")
    allow = perms.get("allow") if isinstance(perms, dict) else None
    return [r for r in recorded_rules(ctx) if isinstance(allow, list) and r in allow]


def _rule_names(found: list[str]) -> list[str]:
    """The skill names in recorded ``Skill(...)`` rules, so every rule the record holds goes with its skill."""
    return [m.group(1) for r in found if (m := RULE.fullmatch(r))]


def claim_rules(ctx: Context, added: list[str]) -> None:
    """Record skill rules as Daily-Dev's, before the settings write that adds them."""
    have = recorded_rules(ctx)
    if not set(added) <= set(have):
        ctx.ws.record(ctx.target.record, [ctx.edit((RULES,), sorted({*have, *added}))])


def remove_rules(ctx: Context, names: list[str]) -> None:
    """Remove the skill rules of ``names`` that the record holds as Daily-Dev's; a rule it does not hold, the
    user's own or one an older install added, stays, with a warning naming it."""
    path = ctx.target.settings("sl")
    data = ctx.ws.read_json(path)
    perms = data.get("permissions") if data else None
    allow = perms.get("allow") if isinstance(perms, dict) else None
    if data is None or not isinstance(perms, dict) or not isinstance(allow, list):
        return
    wanted, ours = set(rules(names)), set(recorded_rules(ctx))
    drop = [r for r in allow if r in wanted and r in ours]
    kept = [r for r in allow if r in wanted and r not in ours]
    if kept:
        ctx.ws.warnings.append(
            f"kept {', '.join(kept)} in {path}: Daily-Dev did not record adding them, so they may be yours"
        )
    if not drop:
        return
    for rule in drop:
        ctx.ws.change(path, "permissions.allow", Action.removed, rule)
    keep = [r for r in allow if r not in drop]
    if keep:
        perms["allow"] = keep
    else:
        del perms["allow"]
        if not perms:
            del data["permissions"]
    ctx.ws.save_json(path, data, root=ctx.root_for(path))  # the settings first, then the record that claimed them
    ctx.ws.record(ctx.target.record, [ctx.edit((RULES,), [r for r in recorded_rules(ctx) if r not in drop])])


def matching(ctx: Context) -> list[str]:
    """The shared settings that hold the value install writes, whoever wrote them."""
    shared = ctx.ws.read_json(ctx.target.settings("s")) or {}
    env = shared.get("env")
    found = [f"env.{TASK_TOOLS}"] if isinstance(env, dict) and env.get(TASK_TOOLS) == "1" else []
    if (ctx.ws.read_json(ctx.target.settings("sl")) or {}).get("statusLine") == STATUS_LINE:
        found.append("statusLine")
    return found


def remove(ctx: Context) -> None:
    """Shared settings (D7), once the user agreed: the task-tools setting, the skill permissions, the status line.

    Each goes only while it holds the value install writes and install recorded adding it, so a setting the
    user had before, or changed since, stays.
    """
    if ctx.answer("removeShared") != "remove":
        return
    ws, t = ctx.ws, ctx.target
    s, sl = t.settings("s"), t.settings("sl")
    shared = ws.read_json(s)
    env = shared.get("env") if shared else None
    if (
        shared is not None
        and isinstance(env, dict)
        and env.get(TASK_TOOLS) == "1"
        and ctx.owns_setting(f"env.{TASK_TOOLS}")
    ):
        del env[TASK_TOOLS]
        if not env:
            del shared["env"]
        ws.change(s, f"env.{TASK_TOOLS}", Action.removed)
        ws.save_json(s, shared, root=ctx.root_for(s))
    remove_rules(ctx, sorted({*skills.removal_names(ctx), *_rule_names(recorded_rules(ctx))}))
    personal = ws.read_json(sl)
    if personal is None:
        return
    changed = False
    if personal.get("statusLine") == STATUS_LINE and ctx.owns_setting("statusLine"):
        del personal["statusLine"]
        ws.change(sl, "statusLine", Action.removed)
        changed = True
    if changed:
        ws.save_json(sl, personal, root=ctx.root_for(sl))
