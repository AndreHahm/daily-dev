"""Claude Code settings (I10, I11, I19): skill permissions, the task tools, and the status line."""

from daily_dev.core.result import Action
from daily_dev.ops import clone, skills
from daily_dev.ops.base import Context

TASK_TOOLS = "CLAUDE_CODE_ENABLE_TODO_TOOLS"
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
        for name in skills.names(ctx):
            for rule in (f"Skill({name})", f"Skill({name} *)"):
                if rule not in allow:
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
    personal = ws.read_json(sl)
    if personal is None:
        return
    changed = False
    perms = personal.get("permissions")
    allow = perms.get("allow") if isinstance(perms, dict) else None
    if isinstance(perms, dict) and isinstance(allow, list):
        rules = {r for n in clone.skill_names(ctx.clone, ctx.edition.source) for r in (f"Skill({n})", f"Skill({n} *)")}
        keep = [r for r in allow if r not in rules]
        for rule in allow:
            if rule in rules:
                ws.change(sl, "permissions.allow", Action.removed, rule)
        if len(keep) != len(allow):
            changed = True
            if keep:
                perms["allow"] = keep
            else:
                del perms["allow"]
                if not perms:
                    del personal["permissions"]
    if personal.get("statusLine") == STATUS_LINE and ctx.owns_setting("statusLine"):
        del personal["statusLine"]
        ws.change(sl, "statusLine", Action.removed)
        changed = True
    if changed:
        ws.save_json(sl, personal, root=ctx.root_for(sl))
