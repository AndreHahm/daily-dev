"""Checks before an install writes: the other-scope conflict (I3) and a Codex ``[hooks]`` table (I6).

An install in the other scope that is recorded can be uninstalled first, when the user answers so.
"""

from daily_dev.core import gitops, tomlfile
from daily_dev.core import target as targets
from daily_dev.core.answers import Option, Question
from daily_dev.core.result import Refused
from daily_dev.core.target import InstallTarget
from daily_dev.ops.base import Context


class ScopeConflict(Refused):
    code = "scope-conflict"


def other_installs(ctx: Context) -> list[InstallTarget]:
    """The recorded installs of this edition in the other scope, which uninstall can remove."""
    t = ctx.target
    return [o for o in targets.installs(t.home, partial=True) if o.edition == t.edition and o.scope is not t.scope]


def question(ctx: Context, skill_names: list[str]) -> Question | None:
    """Uninstall the other install first, or stop; asked only when the conflict is one uninstall can remove."""
    t = ctx.target
    found = targets.scope_conflicts(t.edition, t.scope, set(skill_names), home=t.home)
    if not found or len(other_installs(ctx)) != 1:
        return None  # several installs in the other scope are each uninstalled with their own answers
    options = (
        Option("stop", "Stop", "Change nothing"),
        Option("uninstall", "Uninstall it first", "Remove the other install, then go on with this one"),
    )
    text = f"{t.edition.title} has one install scope, and {'; '.join(found)}."
    return Question(f"{t.edition.name}.otherScope", text, options, user_only=True, yes="stop")


def check(ctx: Context, skill_names: list[str], hooks_wanted: bool, *, conflicts: bool = True) -> None:
    t = ctx.target
    found = targets.scope_conflicts(t.edition, t.scope, set(skill_names), home=t.home) if conflicts else []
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
