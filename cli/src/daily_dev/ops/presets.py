"""Permission presets (I23 rules, I25): add each preset's rules and record only the ones Daily-Dev added."""

import json
from pathlib import Path
from typing import Any

from daily_dev.core.result import Action
from daily_dev.ops.base import Context

KINDS = ("allow", "ask", "deny")
BASELINE, TRIPWIRES = "dd-security-baseline", "dd-security-tripwires"
READONLY, DEV_TOOLS = "dd-readonly", "dd-dev-tools"


def _preset(ctx: Context, name: str) -> dict[str, Any]:
    folder = ctx.edition.presets
    return json.loads((ctx.source_base / str(folder) / f"{name}.json").read_text(encoding="utf-8"))


def chosen(ctx: Context) -> tuple[list[str], list[str]]:
    """The secret-protection presets and the permission presets the answers enable."""
    secret = []
    if ctx.answer("secretProtection") == "hooks-baseline":
        secret.append(BASELINE)
        if ctx.answer("tripwires") == "yes":
            secret.append(TRIPWIRES)
    permission = {"readonly": [READONLY], "readonly-dev": [READONLY, DEV_TOOLS]}.get(
        str(ctx.answer("permissionPresets")), []
    )
    return secret, permission


def _new_rules(settings: dict[str, Any], preset: dict[str, Any], kind: str) -> list[str]:
    have = settings.get("permissions", {}).get(kind, [])
    return [r for r in preset.get(kind, []) if r not in have]


def _unique(items: list[str]) -> list[str]:
    return sorted(set(items))


def plan(ctx: Context) -> None:
    if ctx.edition.presets is None:
        return
    ws, s = ctx.ws, ctx.target.settings("s")
    secret, permission = chosen(ctx)
    answer = ctx.answer("permissionPresets")
    if answer is not None:
        rec = _edition(ctx).get("permissionPresets")
        rec = rec if isinstance(rec, dict) else {}
        ws.record(
            ctx.target.record,
            [
                ctx.edit(("permissionPresets", "presets"), rec.get("presets", []) if permission else []),
                ctx.edit(("permissionPresets", "managed"), rec.get("managed", {k: [] for k in KINDS})),
            ],
        )
    for name in secret:
        _add(ctx, s, name, ("deny",), ("secretProtection", "managedDeny"), ("secretProtection", "presets"))
    for name in permission:
        _add(ctx, s, name, KINDS, ("permissionPresets", "managed"), ("permissionPresets", "presets"))


def reconcile(ctx: Context) -> None:
    """Remove the managed rules the recorded presets no longer hold; the user's own rules are never touched.

    The settings write goes first, so an interruption leaves the record claiming a rule that is already gone,
    never a Daily-Dev rule that nothing claims.
    """
    if ctx.edition.presets is None:
        return
    rec = _edition(ctx)
    sp, pp = _object(rec.get("secretProtection")), _object(rec.get("permissionPresets"))
    tracked = []
    if sp.get("enabled"):
        tracked.append((("deny",), ("secretProtection", "managedDeny"), _strings(sp.get("presets"))))
    if _strings(pp.get("presets")):
        tracked.append((KINDS, ("permissionPresets", "managed"), _strings(pp.get("presets"))))
    ws, s = ctx.ws, ctx.target.settings("s")
    for kinds, key, names in tracked:
        want = {k: {r for n in names for r in _preset(ctx, n).get(k, [])} for k in kinds}
        node: Any = rec
        for part in key:
            node = node.get(part, {}) if isinstance(node, dict) else {}
        managed_rules = {k: _strings(node) if kinds == ("deny",) else _strings(_object(node).get(k)) for k in kinds}
        drop = {k: [r for r in managed_rules[k] if r not in want[k]] for k in kinds}
        if not any(drop.values()):
            continue
        settings = ws.read_json(s) or {}
        perms = settings.get("permissions")
        if isinstance(perms, dict):
            for kind, rules in drop.items():
                have = perms.get(kind)
                if isinstance(have, list) and any(r in rules for r in have):
                    perms[kind] = [r for r in have if r not in rules]
                    for rule in rules:
                        if rule in have:
                            ws.change(s, f"permissions.{kind}", Action.removed, rule)
            ws.write_json(s, settings, root=ctx.root_for(s))
        if kinds == ("deny",):
            edits = [ctx.edit(key, [r for r in managed_rules["deny"] if r not in drop["deny"]])]
        else:
            edits = [ctx.edit((*key, k), [r for r in managed_rules[k] if r not in drop[k]]) for k in kinds]
        ws.record(ctx.target.record, edits)


def recorded(ctx: Context) -> list[str]:
    """The presets the record lists as in place, secret protection's and the permission presets."""
    rec = _edition(ctx)
    return [
        n for key in ("secretProtection", "permissionPresets") for n in _strings(_object(rec.get(key)).get("presets"))
    ]


def remove_preset(ctx: Context, name: str) -> None:
    """Remove one preset: the managed rules only it holds among the recorded presets of its kind, then its name.

    The settings write goes first, so an interruption leaves the record claiming a rule that is already gone.
    """
    if ctx.edition.presets is None:
        return
    secret = name in (BASELINE, TRIPWIRES)
    kinds = ("deny",) if secret else KINDS
    feature = "secretProtection" if secret else "permissionPresets"
    rec = _edition(ctx)
    obj = _object(rec.get(feature))
    listed = _strings(obj.get("presets"))
    if name not in listed:
        return
    rest = [n for n in listed if n != name]
    held = {k: {r for n in rest for r in _preset(ctx, n).get(k, [])} for k in kinds}
    mine = _preset(ctx, name)
    managed_rules = (
        {"deny": _strings(obj.get("managedDeny"))}
        if secret
        else {k: _strings(_object(obj.get("managed")).get(k)) for k in kinds}
    )
    drop = {k: [r for r in managed_rules[k] if r in mine.get(k, []) and r not in held[k]] for k in kinds}
    ws, s = ctx.ws, ctx.target.settings("s")
    settings = ws.read_json(s) or {}
    perms = settings.get("permissions")
    if isinstance(perms, dict) and any(drop.values()):
        changed = False
        for kind, rules in drop.items():
            have = perms.get(kind)
            if isinstance(have, list) and any(r in rules for r in have):
                for rule in have:
                    if rule in rules:
                        ws.change(s, f"permissions.{kind}", Action.removed, rule)
                keep = [r for r in have if r not in rules]
                if keep:
                    perms[kind] = keep
                else:
                    del perms[kind]
                changed = True
        if changed:
            if not perms:
                del settings["permissions"]
            ws.save_json(s, settings, root=ctx.root_for(s))
    if secret:
        edits = [ctx.edit((feature, "managedDeny"), [r for r in managed_rules["deny"] if r not in drop["deny"]])]
    else:
        edits = [ctx.edit((feature, "managed", k), [r for r in managed_rules[k] if r not in drop[k]]) for k in kinds]
    edits.append(ctx.edit((feature, "presets"), rest))
    ws.record(ctx.target.record, edits)


def _edition(ctx: Context) -> dict[str, Any]:
    obj = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    return obj if isinstance(obj, dict) else {}


def _add(
    ctx: Context, s: Path, name: str, kinds: tuple[str, ...], managed: tuple[str, ...], presets: tuple[str, ...]
) -> None:
    ws, preset = ctx.ws, _preset(ctx, name)
    settings = ws.read_json(s) or {}
    new = {kind: _new_rules(settings, preset, kind) for kind in kinds}
    # Claim ownership in the record before the settings write it describes.
    rec = _edition(ctx)
    node: Any = rec
    for key in managed:
        node = node.get(key, {}) if isinstance(node, dict) else {}
    if kinds == ("deny",):
        edits = [ctx.edit(managed, _unique([*(node if isinstance(node, list) else []), *new["deny"]]))]
    else:
        current = node if isinstance(node, dict) else {}
        edits = [ctx.edit((*managed, k), _unique([*current.get(k, []), *new[k]])) for k in kinds]
    listed = rec.get(presets[0], {}).get(presets[1], []) if isinstance(rec.get(presets[0]), dict) else []
    edits.append(ctx.edit(presets, _unique([*listed, name])))
    ws.record(ctx.target.record, edits)
    if any(new.values()):
        perms = settings.setdefault("permissions", {})
        for kind, rules in new.items():
            if rules:
                perms[kind] = [*perms.get(kind, []), *rules]
                for rule in rules:
                    ws.change(s, f"permissions.{kind}", Action.added, rule)
        ws.write_json(s, settings, root=ctx.root_for(s))


def _strings(value: Any) -> list[str]:
    return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def managed(ctx: Context) -> dict[str, list[str]]:
    """The rules the record claims as Daily-Dev's, by kind."""
    rec = _edition(ctx)
    sp, pp = _object(rec.get("secretProtection")), _object(rec.get("permissionPresets"))
    rules = _object(pp.get("managed"))
    return {
        "deny": _strings(sp.get("managedDeny")) + _strings(rules.get("deny")),
        "allow": _strings(rules.get("allow")),
        "ask": _strings(rules.get("ask")),
    }


def remove(ctx: Context) -> None:
    """Remove the rules recorded as managed, and only those (D4); a list emptied this way goes too."""
    if ctx.edition.presets is None:
        return
    ws, s = ctx.ws, ctx.target.settings("s")
    settings = ws.read_json(s)
    perms = settings.get("permissions") if settings else None
    if settings is None or not isinstance(perms, dict):
        return
    changed = False
    for kind, rules in managed(ctx).items():
        have = perms.get(kind)
        if not isinstance(have, list):
            continue
        keep = [r for r in have if r not in rules]
        if len(keep) == len(have):
            continue
        for rule in have:
            if rule in rules:
                ws.change(s, f"permissions.{kind}", Action.removed, rule)
        changed = True
        if keep:
            perms[kind] = keep
        else:
            del perms[kind]
    if changed:
        if not perms:
            del settings["permissions"]
        ws.save_json(s, settings, root=ctx.root_for(s))
