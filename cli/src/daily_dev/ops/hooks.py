"""Hooks (I23, I24): copy the scripts, record the feature, then register each hook once.

Registrations are appended, never reordered: Codex keys each hook's trust by its event, group index, and handler
index, and hashes a normalized form of the hook, so appending keeps every earlier hook trusted while the JSON
formatting does not matter (openai/codex rust-v0.177.4, codex-rs/hooks/src/engine/discovery.rs, checked
2026-12-15).
"""

import json
import stat
from collections.abc import Callable
from pathlib import Path
from typing import Any

from daily_dev.core.editions import Hook
from daily_dev.core.result import Action
from daily_dev.ops.base import EXECUTABLE, Context

FEATURES = ("secretProtection", "taskContinuation", "pythonShims")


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


def scripts(ctx: Context, features: list[str]) -> list[str]:
    """The hook scripts ``features`` run, with the files and folders beside them that the scripts run."""
    return sorted(
        {name for hook in ctx.edition.hooks if hook.feature in features for name in (hook.script, *hook.files)}
    )


def _scripts(ctx: Context, features: list[str]) -> None:
    folder = ctx.target.hooks
    for name in scripts(ctx, features):
        src = ctx.source("hooks", name)
        if src.is_dir():
            _folder(ctx, src, folder / name)
        elif src.is_file():
            _copy(ctx, src, folder / name)


def _copy(ctx: Context, src: Path, dest: Path) -> None:
    ws = ctx.ws
    text = src.read_text(encoding="utf-8")
    current = ws.read_text(dest)
    if ctx.add_only and current is not None:
        return  # a script that is there stays as it is; repair puts back a changed one
    if current != text or not dest.is_file() or not dest.stat().st_mode & stat.S_IXUSR:
        ws.write_text(dest, text, root=ctx.root_for(dest), mode=EXECUTABLE)
        ws.change(dest, "", Action.added if current is None else Action.changed)


def _folder(ctx: Context, src: Path, dest: Path) -> None:
    """Each file of the source folder, and a file the folder no longer ships goes: the folder is Daily-Dev's.

    A link in its place is the user's, so nothing is written through it.
    """
    if dest.is_symlink():
        ctx.ws.warnings.append(f"{dest} is a link, so Daily-Dev left it as it is; remove it to get Daily-Dev's copy")
        return
    shipped = {p.relative_to(src) for p in src.rglob("*") if p.is_file()}
    for rel in sorted(shipped):
        _copy(ctx, src / rel, dest / rel)
    if ctx.add_only or not dest.is_dir():
        return
    for path in sorted(dest.rglob("*")):
        if (path.is_file() or path.is_symlink()) and path.relative_to(dest) not in shipped:
            ctx.ws.remove(path, root=ctx.root_for(path))
            ctx.ws.change(path, "", Action.removed)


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
    _scripts(ctx, wanted)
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


def _strip(groups: list[Any], match: Callable[[str], bool]) -> tuple[list[Any], list[str], bool]:
    """The groups without Daily-Dev's handlers, the removed commands, and whether a kept hook changed index.

    A dropped group moves every later group up; a handler removed from a kept group moves the later handlers.
    """
    kept: list[Any] = []
    removed: list[str] = []
    dropped = moved = False
    for group in groups:
        handlers = group.get("hooks") if isinstance(group, dict) else None
        ours = [isinstance(h, dict) and match(str(h.get("command") or "")) for h in handlers or []]
        if not isinstance(handlers, list) or not any(ours):
            moved = moved or dropped
            kept.append(group)
            continue
        removed += [h["command"] for h, mine in zip(handlers, ours, strict=True) if mine]
        rest = [h for h, mine in zip(handlers, ours, strict=True) if not mine]
        if rest:
            moved = moved or dropped or not all(ours[ours.index(True) :])
            kept.append({**group, "hooks": rest})
        else:
            dropped = True
    return kept, removed, moved


def remove_feature(ctx: Context, feature: str) -> None:
    """Remove one feature's registrations, then the scripts no other enabled feature runs, and record it off.

    The record goes first, so an interruption leaves the feature off with hooks still in place, which the next
    run removes, never hooks that nothing records.
    """
    ws, t = ctx.ws, ctx.target
    rest = [f for f in FEATURES if f != feature and f in ctx.edition.features() and enabled(ctx, f)]
    commands = {t.hook_command(h.script) for h in ctx.edition.hooks if h.feature == feature}
    ws.record(t.record, [ctx.edit((feature, "enabled"), False)])
    _unregister(ctx, lambda command: command in commands)
    keep = set(scripts(ctx, rest))
    for name in scripts(ctx, [feature]):
        script = t.hooks / name
        if name not in keep and (script.exists() or script.is_symlink()):
            ws.remove(script, root=ctx.root_for(script))
            ws.change(script, "", Action.removed)


def _unregister(ctx: Context, ours: Callable[[str], bool]) -> None:
    """Remove the registrations whose command ``ours`` matches; every other hook stays where it is."""
    ws, t = ctx.ws, ctx.target
    path = t.settings(ctx.edition.hooks_file)
    data = ws.read_json(path)
    registered = data.get("hooks") if data else None
    if data is not None and isinstance(registered, dict):
        changed = moved_any = False
        for event in list(registered):
            groups = registered[event]
            if not isinstance(groups, list):
                continue
            kept, removed, moved = _strip(groups, ours)
            if not removed:
                continue
            changed, moved_any = True, moved_any or moved
            for command in removed:
                ws.change(path, f"hooks.{event}", Action.removed, command)
            if kept:
                registered[event] = kept
            else:
                del registered[event]
        skeleton = json.loads(ctx.edition.hooks_skeleton)
        if changed:
            if not registered and "hooks" not in skeleton:
                del data["hooks"]
            ws.save_json(path, data, root=ctx.root_for(path), empty=skeleton)
        if moved_any and ctx.edition.positional_hook_trust:
            ws.warnings.append(
                f"removing Daily-Dev's hooks moved some of your own hooks in {path} to a new position; "
                f"{ctx.edition.title} may ask you to trust them again"
            )


def remove(ctx: Context) -> None:
    """Remove every registration that runs a Daily-Dev hook command, then the scripts (D3)."""
    ws, t = ctx.ws, ctx.target
    prefix = t.hook_prefix + "/dd-"  # a user script there stays
    _unregister(ctx, lambda command: command.startswith(prefix))
    folder = t.hooks
    shipped = {name for hook in ctx.edition.hooks for name in (hook.script, *hook.files)}
    found = {p for p in folder.glob("dd-*.sh")} | {
        folder / n for n in shipped if (folder / n).exists() or (folder / n).is_symlink()
    }
    for script in sorted(found):
        ws.remove(script, root=ctx.root_for(script))
        ws.change(script, "", Action.removed)
    stop = ctx.home / ".daily-dev" if not ctx.repository else t.base
    ws.act(lambda: prune(folder, stop))


def prune(folder: Path, stop: Path) -> None:
    """Remove ``folder`` and each parent below ``stop`` while it is an empty real folder."""
    current = folder
    while current != stop and current.is_relative_to(stop):
        if current.is_symlink() or not current.is_dir() or any(current.iterdir()):
            return
        current.rmdir()
        current = current.parent
