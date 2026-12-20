"""MCP servers (I27), for both editions: settings first, then the servers they enable.

Only one settings layer counts: the team layer in Repository scope, whose servers go into a tracked file that
every teammate shares, and the user layer in User scope. Daily-Dev records the servers it installed in
``<edition>.mcpServers.managed``, and leaves a same-named server the user added alone.
"""

import json
import subprocess
from pathlib import Path
from typing import Any

from daily_dev.core import tomlfile
from daily_dev.core.resolver import Resolver, ResolverError, ResolverMissing
from daily_dev.core.result import Action
from daily_dev.core.target import config_override
from daily_dev.ops.base import Context, StepFailed, Workspace

SERENA_CONTEXT = ("claude-code", "codex")


def servers(clone: Path) -> dict[str, Any]:
    return json.loads((clone / "claude" / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]


def layer(ctx: Context) -> str:
    return "team" if ctx.repository else "user"


def _resolver(ctx: Context) -> Resolver:
    """The resolver to read with.

    A real run has installed the user copy and, in Repository scope, the project copy by now. A dry run has
    written neither, so it reads with the copy the real run would put in place: the project copy is a verified
    copy of the user copy, and the user copy one of the source's ``config/dd-config``.
    """
    resolver = Resolver(ctx.target.root, home=ctx.home)
    if ctx.ws.dry_run:
        project = ctx.target.root / ".daily-dev" / "bin" / "dd-config" if ctx.target.root else None
        if not (project and project.is_file()):
            copy = resolver.user_copy if resolver.user_copy.is_file() else ctx.source_base / "config" / "dd-config"
            resolver = Resolver(None, home=ctx.home, executable=copy, cwd=ctx.target.base)
    return resolver


def _read(ctx: Context, resolver: Resolver, names: list[str]) -> dict[str, bool]:
    """Each server's enabled value that this install's layer sets."""
    out = resolver.run(["get", *(f"mcpServers.{n}.enabled" for n in names)])
    data = out.data
    if out.code != 0 or not isinstance(data, dict):
        msg = (
            f"dd-config get failed, so the MCP servers were left unchanged: {out.stderr.strip() or out.stdout.strip()}"
        )
        raise StepFailed(msg)
    found = {}
    for key, entry in data.get("settings", {}).items():
        if isinstance(entry, dict) and entry.get("source") == layer(ctx) and isinstance(entry.get("value"), bool):
            found[key.split(".")[1]] = entry["value"]
    return found


def plan(ctx: Context) -> None:
    src = servers(ctx.source_base)
    names = list(src)
    try:
        resolver = _resolver(ctx)
        if resolver is None:
            ctx.ws.warnings.append(
                "the MCP servers follow the settings the resolver reads; a dry run cannot read them yet"
            )
            return
        values = _read(ctx, resolver, names)
    except (ResolverError, ResolverMissing) as error:
        raise StepFailed(str(error)) from error
    chosen = ctx.answers.get("mcpServers")
    if ctx.answers.get("mcp") == "choose" and isinstance(chosen, list):
        _set_layer(ctx, resolver, names, chosen, values)
    on = sorted(n for n, v in values.items() if v)
    off = sorted(n for n, v in values.items() if not v)
    if "toml" in ctx.edition.settings:
        _codex(ctx, src, on, off)
    elif ctx.repository:
        _claude_project(ctx, src, on, off)
    else:
        _claude_user(ctx, src, on)


def _set_layer(ctx: Context, resolver: Resolver, names: list[str], chosen: list[str], values: dict[str, bool]) -> None:
    """Write each answer as a setting: true for a chosen server, false for an enabled one the user dropped."""
    file = ctx.target.root / ".daily-dev.json" if ctx.target.root else ctx.home / ".daily-dev" / "config.json"
    for name in names:
        want = name in chosen
        if values.get(name) == want or (not want and name not in values):
            continue
        values[name] = want
        key = f"mcpServers.{name}.enabled"
        ctx.ws.change(file, f"settings.{key}" if ctx.target.root is None else key, Action.changed, want)

        def write(key: str = key, want: bool = want) -> None:
            out = resolver.run(["set", key, json.dumps(want), "--layer", layer(ctx)])
            if out.code != 0:
                msg = f"dd-config set {key} failed: {out.stderr.strip() or out.stdout.strip()}"
                raise StepFailed(msg)

        ctx.ws.act(write)
    # In User scope the layer is the record file itself: the writes go first, so a record edit reads them.
    ctx.ws.apply()


def _managed(ctx: Context) -> list[str]:
    rec = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name) or {}
    value = (rec.get("mcpServers") or {}).get("managed")
    return list(value) if isinstance(value, list) else []


def _record(ctx: Context, managed: list[str]) -> None:
    ctx.ws.record(ctx.target.record, [ctx.edit(("mcpServers",), {"managed": managed})])


def _removes(ctx: Context) -> bool:
    """Whether the run removes a server the settings turned off: not an add-only run, unless it reconfigures."""
    return not ctx.add_only or ctx.reconfigure


def _claude_project(ctx: Context, src: dict[str, Any], on: list[str], off: list[str]) -> None:
    path = ctx.target.base / ".mcp.json"
    old = ctx.ws.read_json(path)
    doc = json.loads(json.dumps(old or {}))
    if "mcpServers" in doc or on:
        drop = off if _removes(ctx) else []
        current = {k: v for k, v in (doc.get("mcpServers") or {}).items() if k not in drop}
        for name in on:
            if not (ctx.add_only and name in current):  # add-only leaves a server that is there alone
                current[name] = src[name]
        doc["mcpServers"] = current
    _record(ctx, on)
    if json.dumps(doc, sort_keys=True) == json.dumps(old or {}, sort_keys=True):
        return
    for name in sorted(set((old or {}).get("mcpServers", {})) - set(doc.get("mcpServers", {}))):
        ctx.ws.change(path, f"mcpServers.{name}", Action.removed)
    for name in on:
        have = (old or {}).get("mcpServers", {}).get(name)
        if have != src[name] and not (ctx.add_only and have is not None):
            ctx.ws.change(path, f"mcpServers.{name}", Action.added)
    if doc == {"mcpServers": {}}:
        ctx.ws.remove(path)
    else:
        ctx.ws.write_json(path, doc, root=ctx.target.root)


def _claude_config(ctx: Context) -> Path:
    # Claude Code keeps it in the config home when CLAUDE_CONFIG_DIR is set, and beside ~/.claude otherwise.
    return (config_override(ctx.edition) or ctx.home) / ".claude.json"


def _configured(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    value = data.get("mcpServers") if isinstance(data, dict) else None
    return value if isinstance(value, dict) else {}


def _claude(*args: str) -> bool:
    return subprocess.run(["claude", "mcp", *args], capture_output=True, check=False).returncode == 0  # noqa: S603, S607


def _claude_user(ctx: Context, src: dict[str, Any], on: list[str]) -> None:
    conf = _claude_config(ctx)
    configured = _configured(conf)
    had = _managed(ctx)
    own = [k for k in configured if k not in had]
    for name in on:
        if name in own:
            ctx.ws.warnings.append(f"kept your own server: {name}")
    add = [n for n in on if n not in own]
    remove = [n for n in had if n not in on] if _removes(ctx) else []
    # Missing, or not what mcp.json holds; an add-only run puts back only a missing one.
    stale = [n for n in add if (n not in configured if ctx.add_only else configured.get(n) != src[n])]
    if not remove and not stale:
        if sorted(had) != sorted(add):
            _record(ctx, sorted(add))
        return
    for name in remove:
        ctx.ws.change(conf, f"mcpServers.{name}", Action.removed)
    for name in stale:
        ctx.ws.change(conf, f"mcpServers.{name}", Action.added)
    # Claim every server this run may leave installed before running the commands.
    _record(ctx, sorted(set(had) | set(add)))

    def converge() -> None:
        managed = [n for n in add if n not in stale]
        for name in remove:
            if not _claude("remove", "-s", "user", name) and name in _configured(conf):
                ctx.ws.warnings.append(f"could not remove {name}")
                managed.append(name)
        for name in stale:
            _claude("remove", "-s", "user", name)
            if _claude("add-json", "-s", "user", name, json.dumps(src[name], separators=(",", ":"))):
                managed.append(name)
            else:
                ctx.ws.warnings.append(f"could not add {name}")
                if name in _configured(conf):
                    managed.append(name)
        ws = Workspace(ctx.home)
        ws.record(ctx.target.record, [ctx.edit(("mcpServers",), {"managed": sorted(managed)})])
        ws.apply()

    ctx.ws.act(converge)


def table(spec: dict[str, Any]) -> dict[str, Any]:
    """A server from mcp.json as a Codex ``[mcp_servers]`` table."""
    if spec.get("url"):
        out: dict[str, Any] = {"url": spec["url"]}
    else:
        args = [SERENA_CONTEXT[1] if a == SERENA_CONTEXT[0] else a for a in spec.get("args", [])]
        out = {"command": spec["command"], "args": args}
    if spec.get("env"):
        out["env_vars"] = sorted(spec["env"])
    return out


def _codex(ctx: Context, src: dict[str, Any], on: list[str], off: list[str]) -> None:
    toml = ctx.target.settings("toml")
    doc = ctx.ws.read_toml(toml)
    had = _managed(ctx)
    existing = tomlfile.get(doc, ["mcp_servers"]) or {}
    if ctx.repository:
        write, remove = on, off
    else:
        own = [n for n in on if n in existing and n not in had]
        for name in own:
            ctx.ws.warnings.append(f"kept your own server: {name}")
        write = [n for n in on if n not in own]
        remove = [n for n in had if n not in on]
    if not _removes(ctx):
        remove = []
    managed = list(write)
    if ctx.add_only:
        write = [n for n in write if n not in existing]
    _record(ctx, sorted(set(managed) | (set(had) & set(remove))))
    changed = False
    for name in write:
        if tomlfile.set_table(doc, ["mcp_servers"], name, table(src[name])):
            ctx.ws.change(toml, f"mcp_servers.{name}", Action.added)
            changed = True
    for name in remove:
        if tomlfile.remove_table(doc, ["mcp_servers"], name):
            ctx.ws.change(toml, f"mcp_servers.{name}", Action.removed)
            changed = True
    if changed:
        ctx.ws.write_toml(toml, doc, root=ctx.root_for(toml))
    _record(ctx, managed)


def recorded(ctx: Context) -> list[str]:
    """The servers Daily-Dev recorded as installed for this install."""
    return _managed(ctx)


def remove(ctx: Context) -> None:
    """User scope: remove the recorded servers, and only those (D5). Repository scope leaves the team's alone."""
    names = _managed(ctx)
    if ctx.repository or not names:
        return
    if "toml" in ctx.edition.settings:
        toml = ctx.target.settings("toml")
        doc = ctx.ws.read_toml(toml)
        changed = False
        for name in names:
            if tomlfile.remove_table(doc, ["mcp_servers"], name):
                ctx.ws.change(toml, f"mcp_servers.{name}", Action.removed)
                changed = True
        if changed:
            ctx.ws.save_toml(toml, doc, root=None)
        return
    conf = _claude_config(ctx)
    present = [n for n in names if n in _configured(conf)]
    for name in present:
        ctx.ws.change(conf, f"mcpServers.{name}", Action.removed)

    def run() -> None:
        for name in present:
            if not _claude("remove", "-s", "user", name) and name in _configured(conf):
                ctx.ws.warnings.append(f"could not remove the MCP server {name}; run claude mcp remove -s user {name}")

    if present:
        ctx.ws.act(run)
