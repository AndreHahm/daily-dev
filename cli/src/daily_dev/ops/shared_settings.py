"""The shared settings install adds, across editions: which hold Daily-Dev's value, and the record of them."""

from daily_dev.core.records import legacy_ref
from daily_dev.ops import claude_settings, codex_settings
from daily_dev.ops.base import Context

MATCHING = {"s": claude_settings.matching, "toml": codex_settings.matching}


def matching(ctx: Context) -> list[str]:
    """The edition's shared settings that hold the value install writes, whoever wrote them."""
    return sorted(key for kind, find in MATCHING.items() if kind in ctx.edition.settings for key in find(ctx))


def record(ctx: Context) -> None:
    """Start the ``settingsAdded`` record before the settings step claims anything.

    A new install starts with none, so a setting the user had before is never theirs to lose. A record from before
    the key existed gets every setting that holds Daily-Dev's value, the guess uninstall made for it until now.
    """
    obj = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    obj = obj if isinstance(obj, dict) else {}
    if "settingsAdded" in obj:
        return
    keys = matching(ctx) if legacy_ref(obj) else []  # update reaches it with a record not yet migrated
    ctx.ws.record(ctx.target.record, [ctx.edit(("settingsAdded",), keys)])


def claimable(ctx: Context) -> dict[str, list[str]] | None:
    """The claim on the shared settings that are in place: each setting install recorded adding that still holds
    Daily-Dev's value (``settingsAdded``) and each recorded skill rule still in place (``skillRules``). None when
    none is left."""
    keys = [key for key in matching(ctx) if ctx.owns_setting(key)]
    rules = claude_settings.kept_rules(ctx) if "sl" in ctx.edition.settings else []
    if not keys and not rules:
        return None
    return {"settingsAdded": keys, **({"skillRules": rules} if rules else {})}


def claim(ctx: Context) -> dict[str, list[str]] | None:
    """What an uninstall keeps in the edition's record when the shared settings stay: the claim on them
    (``claimable``), so a later uninstall finds them and asks again. None when the user agreed to remove them."""
    return None if ctx.answer("removeShared") == "remove" else claimable(ctx)
