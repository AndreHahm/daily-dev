"""Codex settings in ``config.toml`` (I12, I13, I20, I21): plan tool, project trust, features, and threads."""

from pathlib import Path

from tomlkit.toml_document import TOMLDocument

from daily_dev.core import tomlfile
from daily_dev.core.result import Action
from daily_dev.core.values import same
from daily_dev.ops.base import Context

MAX_THREADS = 16


def plan(ctx: Context, *, trust_step: bool = True) -> None:
    """The plan tool and the chosen features; in Repository scope, the trust step (left out by an update)."""
    ws, toml = ctx.ws, ctx.target.settings("toml")
    doc = ws.read_toml(toml)
    keys: list[tuple[list[str], object]] = []
    keys.append((plan_tool_key(doc), True))
    if ctx.answer("userInput") == "enable":
        keys.append((["features", "default_mode_request_user_input"], True))
    if ctx.answer("maxThreads") == "raise":
        if tomlfile.get(doc, ["features", "multi_agent_v2"]) is not None:
            ws.warnings.append(
                f"{toml} has [features.multi_agent_v2], which Codex rejects with agents.max_threads; left unchanged"
            )
        else:
            keys.append((["agents", "max_threads"], MAX_THREADS))
    changed = []
    for path, value in keys:
        if tomlfile.set_key(doc, path, value):
            ws.change(toml, ".".join(path), Action.changed, value)
            changed.append(".".join(path))
    if changed:
        ctx.claim_settings(changed)  # recorded before the write, so uninstall removes only these
        ws.write_toml(toml, doc, root=ctx.root_for(toml))
    if not trust_step:
        return
    if ctx.repository and ctx.answer("trust") == "add":
        trust(ctx, ctx.home / ".codex" / "config.toml")
    elif ctx.repository:
        ws.warnings.append(
            f"Codex reads {ctx.target.root}/.codex only once the project is trusted; accept Codex's trust prompt "
            f"in the next session there"
        )


def plan_tool_key(doc: TOMLDocument) -> list[str]:
    """Where the plan tool's switch goes: a plain key already under [tools] stays there, else a table."""
    current = tomlfile.get(doc, ["tools", "update_plan"])
    return ["tools", "update_plan"] if isinstance(current, bool) else ["tools", "update_plan", "enabled"]


def trust(ctx: Context, user_toml: Path) -> None:
    doc = ctx.ws.read_toml(user_toml)
    path = ["projects", str(ctx.target.root), "trust_level"]
    if tomlfile.set_key(doc, path, "trusted"):
        ctx.ws.write_toml(user_toml, doc, root=None)
        ctx.ws.change(user_toml, f'projects."{ctx.target.root}".trust_level', Action.changed, "trusted")


# The settings install writes, with the value it writes; a key goes only while it holds that value and install
# recorded adding it.
OWN: tuple[tuple[tuple[str, ...], object], ...] = (
    (("tools", "update_plan", "enabled"), True),
    (("tools", "update_plan"), True),
    (("features", "default_mode_request_user_input"), True),
    (("agents", "max_threads"), MAX_THREADS),
)


def trust_entry(ctx: Context) -> list[str]:
    return ["projects", str(ctx.target.root), "trust_level"]


def matching(ctx: Context) -> list[str]:
    """The settings that hold the value install writes, whoever wrote them."""
    doc = ctx.ws.read_toml(ctx.target.settings("toml"))
    found = []
    for keys, value in OWN:
        current = tomlfile.get(doc, list(keys))
        if current is not None and same(tomlfile.plain_value(current), value):
            found.append(".".join(keys))
    return found


def remove(ctx: Context) -> None:
    """Codex settings (D7), once the user agreed; ``hooks.state`` stays, and so does the trust entry unless asked."""
    ws, toml = ctx.ws, ctx.target.settings("toml")
    if ctx.answer("removeShared") == "remove":
        doc = ws.read_toml(toml)
        changed = False
        for keys, value in OWN:
            current = tomlfile.get(doc, list(keys))
            if current is not None and same(tomlfile.plain_value(current), value) and ctx.owns_setting(".".join(keys)):
                tomlfile.remove_key(doc, list(keys))
                ws.change(toml, ".".join(keys), Action.removed)
                changed = True
        if changed:
            ws.save_toml(toml, doc, root=ctx.root_for(toml))
    if ctx.repository and ctx.answer("removeTrust") == "remove":
        user_toml = ctx.home / ".codex" / "config.toml"
        doc = ws.read_toml(user_toml)
        if tomlfile.remove_key(doc, trust_entry(ctx)):
            ws.change(user_toml, f'projects."{ctx.target.root}".trust_level', Action.removed)
            ws.save_toml(user_toml, doc, root=None)
