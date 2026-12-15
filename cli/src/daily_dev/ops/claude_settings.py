"""Claude Code settings (I10, I11, I19): skill permissions, the task tools, and the status line."""

from daily_dev.core.result import Action
from daily_dev.ops import skills
from daily_dev.ops.base import Context

TASK_TOOLS = "CLAUDE_CODE_ENABLE_TODO_TOOLS"
STATUS_LINE = {
    "type": "command",
    "command": "jq -r '\"\\(.context_window.remaining_percentage // 100 | floor)% context left\"'",
}


def plan(ctx: Context) -> None:
    ws, t = ctx.ws, ctx.target
    s, sl = t.settings("s"), t.settings("sl")
    shared = ws.read_json(s) or {}
    env = shared.setdefault("env", {})
    if env.get(TASK_TOOLS) != "1":
        env[TASK_TOOLS] = "1"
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
    if current is None:
        personal["statusLine"] = STATUS_LINE
        ws.change(sl, "statusLine", Action.added, STATUS_LINE["command"])
        changed = True
    elif current != STATUS_LINE:
        ws.warnings.append(f"kept your own status line in {sl}")
    if changed:
        ws.write_json(sl, personal, root=ctx.root_for(sl))
