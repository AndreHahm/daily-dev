"""Hooks (I23, I24): copy the scripts, record the feature, then register each hook once.

Registrations are appended, never reordered: Codex keys each hook's trust by its event, group index, and handler
index, and hashes a normalized form of the hook, so appending keeps every earlier hook trusted while the JSON
formatting does not matter (openai/codex rust-v0.177.4, codex-rs/hooks/src/engine/discovery.rs, checked
2026-12-15).
"""

import json
import stat
from typing import Any

from daily_dev.core.editions import Hook
from daily_dev.core.result import Action
from daily_dev.ops.base import EXECUTABLE, Context

FEATURES = ("secretProtection", "taskContinuation")


def enabled(ctx: Context, feature: str) -> bool:
    return ctx.answer(feature) not in (None, "skip")


def register(data: dict[str, Any], hook: Hook, command: str) -> bool:
    """Add one command hook unless a group of the event already runs ``command``; True when added."""
    groups = data.setdefault("hooks", {}).setdefault(hook.event, [])
    if any(h.get("command") == command for g in groups for h in g.get("hooks", []) if isinstance(h, dict)):
        return False
    group: dict[str, Any] = {} if hook.matcher is None else {"matcher": hook.matcher}
    group["hooks"] = [{"type": "command", "command": command, "timeout": hook.timeout}]
    groups.append(group)
    return True


def _scripts(ctx: Context) -> None:
    ws, folder = ctx.ws, ctx.target.hooks
    for src in sorted(ctx.source("hooks").glob("dd-*.sh")):
        dest = folder / src.name
        text = src.read_text(encoding="utf-8")
        current = ws.read_text(dest)
        if current != text or not dest.is_file() or not dest.stat().st_mode & stat.S_IXUSR:
            ws.write_text(dest, text, root=ctx.root_for(dest), mode=EXECUTABLE)
            ws.change(dest, "", Action.added if current is None else Action.changed)


def _record(ctx: Context, feature: str, on: bool) -> None:
    rec = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    found = rec.get(feature) if isinstance(rec, dict) else None
    before: dict = found if isinstance(found, dict) else {}
    if feature == "secretProtection" and ctx.edition.presets is not None:
        edits = [ctx.edit((feature, "enabled"), on)]
        if on:
            edits += [
                ctx.edit((feature, "presets"), before.get("presets", [])),
                ctx.edit((feature, "managedDeny"), before.get("managedDeny", [])),
            ]
    elif on:
        edits = [ctx.edit((feature,), {"enabled": True})]
    else:
        edits = [ctx.edit((feature, "enabled"), False)]
    if not on and "presets" in before:
        edits.append(ctx.edit((feature, "presets"), []))  # the managed rules stay recorded while they are in place
    if not on and before.get("enabled"):
        ctx.ws.warnings.append(f"{feature} was enabled before; its hooks stay registered until an update or uninstall")
    ctx.ws.record(ctx.target.record, edits)


def plan(ctx: Context) -> None:
    wanted = [f for f in FEATURES if f in ctx.edition.features() and enabled(ctx, f)]
    for feature in FEATURES:
        if feature in ctx.edition.features() and ctx.answer(feature) is not None:
            _record(ctx, feature, feature in wanted)
    if not wanted:
        return
    _scripts(ctx)
    path = ctx.target.settings(ctx.edition.hooks_file)
    data = ctx.ws.read_json(path)
    data = json.loads(ctx.edition.hooks_skeleton) if data is None else data
    changed = False
    for hook in ctx.edition.hooks:
        if hook.feature in wanted:
            command = ctx.target.hook_command(hook.script)
            if register(data, hook, command):
                ctx.ws.change(path, f"hooks.{hook.event}", Action.added, command)
                changed = True
    if changed:
        ctx.ws.write_json(path, data, root=ctx.root_for(path))
