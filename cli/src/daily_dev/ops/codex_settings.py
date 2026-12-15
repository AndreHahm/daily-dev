"""Codex settings in ``config.toml`` (I12, I13, I20, I21): plan tool, project trust, features, and threads."""

from pathlib import Path

from daily_dev.core import tomlfile
from daily_dev.core.result import Action
from daily_dev.ops.base import Context

MAX_THREADS = 16


def plan(ctx: Context) -> None:
    ws, toml = ctx.ws, ctx.target.settings("toml")
    doc = ws.read_toml(toml)
    keys: list[tuple[list[str], object]] = []
    current = tomlfile.get(doc, ["tools", "update_plan"])
    # The setting may already be a table, or a plain key under [tools]; set it where it is.
    keys.append((["tools", "update_plan"] if isinstance(current, bool) else ["tools", "update_plan", "enabled"], True))
    if ctx.answer("userInput") == "enable":
        keys.append((["features", "default_mode_request_user_input"], True))
    if ctx.answer("maxThreads") == "raise":
        if tomlfile.get(doc, ["features", "multi_agent_v2"]) is not None:
            ws.warnings.append(
                f"{toml} has [features.multi_agent_v2], which Codex rejects with agents.max_threads; left unchanged"
            )
        else:
            keys.append((["agents", "max_threads"], MAX_THREADS))
    changed = False
    for path, value in keys:
        if tomlfile.set_key(doc, path, value):
            ws.change(toml, ".".join(path), Action.changed, value)
            changed = True
    if changed:
        ws.write_toml(toml, doc, root=ctx.root_for(toml))
    if ctx.repository and ctx.answer("trust") == "add":
        trust(ctx, ctx.home / ".codex" / "config.toml")
    elif ctx.repository:
        ws.warnings.append(
            f"Codex reads {ctx.target.root}/.codex only once the project is trusted; accept Codex's trust prompt "
            f"in the next session there"
        )


def trust(ctx: Context, user_toml: Path) -> None:
    doc = ctx.ws.read_toml(user_toml)
    path = ["projects", str(ctx.target.root), "trust_level"]
    if tomlfile.set_key(doc, path, "trusted"):
        ctx.ws.write_toml(user_toml, doc, root=None)
        ctx.ws.change(user_toml, f'projects."{ctx.target.root}".trust_level', Action.changed, "trusted")
