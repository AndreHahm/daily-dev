"""Checks before an install writes: the other-scope conflict (I3) and a Codex ``[hooks]`` table (I6)."""

from daily_dev.core import gitops, tomlfile
from daily_dev.core import target as targets
from daily_dev.core.result import Refused
from daily_dev.ops.base import Context


class ScopeConflict(Refused):
    code = "scope-conflict"


def check(ctx: Context, skill_names: list[str], hooks_wanted: bool) -> None:
    t = ctx.target
    found = targets.scope_conflicts(t.edition, t.scope, set(skill_names), home=t.home)
    if found:
        msg = (
            f"{t.edition.title} has one install scope, and {'; '.join(found)}. "
            f"Uninstall the other install first, then run install again."
        )
        raise ScopeConflict(msg)
    if t.root is not None and (tracked := gitops.tracked_resolver(t.root)):
        msg = f"git tracks a resolver in .daily-dev ({', '.join(tracked)}); daily-dev never runs or replaces one"
        raise Refused(msg)
    if t.collision is not None:
        ctx.ws.warnings.append(f"{t.collision} belongs to another repository, so this install's record is {t.record}")
    if hooks_wanted and ctx.repository and "toml" in t.edition.settings:
        toml = t.settings("toml")
        if toml.exists() and tomlfile.get(tomlfile.load(toml), ["hooks"]) is not None:
            msg = (
                f"{toml} has a [hooks] table, and Codex reads a folder's hooks from hooks.json or from that table, "
                f"not both. Move those hooks into {t.settings('h')} and run install again, or skip the hooks."
            )
            raise Refused(msg)
