"""Migrations as code: one per version, run in order for each install above its ``configVersion``.

A migration checks its condition, asks its questions through the answers, and stages its writes in the
workspace, so a later migration reads what an earlier one staged. An offer-migration only records the answer;
the update's refresh applies it. Migrations from before the CLI claim no shared settings; the backfill migration
records them all at once.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

from daily_dev.core import gitops
from daily_dev.core.answers import Question
from daily_dev.core.editions import Scope
from daily_dev.ops.base import Context


class Blocked(Exception):
    """The install is in a state no migration can move it out of by itself; the message names what to do."""


@dataclass
class Step:
    """One install while it migrates: its context and the pinned head the update moves to."""

    ctx: Context
    head: str

    @cached_property
    def names(self) -> list[str]:
        """The edition's skill names at the pinned head."""
        return gitops.tree_names(self.ctx.clone, self.head, f"{self.ctx.edition.source}/skills")

    @property
    def raw(self) -> dict[str, Any]:
        """The whole install record, as staged so far."""
        return self.ctx.ws.read_json(self.ctx.target.record) or {}

    @property
    def record(self) -> dict[str, Any]:
        """The edition's object in the install record, as staged so far."""
        obj = self.raw.get(self.ctx.edition.name)
        return obj if isinstance(obj, dict) else {}

    def renames(self) -> dict[str, str]:
        """Old skill names mapped to their ``dd-`` names at the pinned head."""
        return {n.removeprefix("dd-"): n for n in self.names if n.startswith("dd-")}


def _never(_: Step) -> list[Question]:
    return []


def _nothing(_: Step) -> None:
    return None


@dataclass(frozen=True)
class Migration:
    version: int
    title: str
    applies: Callable[[Step], bool]
    run: Callable[[Step], None] = _nothing
    questions: Callable[[Step], list[Question]] = _never
    scopes: frozenset[Scope] = field(default=frozenset({Scope.user}))
    note: str | None = None  # told to the user once the migration has run


def transition(version: int) -> Migration:
    """The move to the CLI: the manual update offers the bootstrap; running here, the CLI already exists."""
    return Migration(version, "Move to the daily-dev CLI", lambda _: True)


def backfill(version: int, matching: Callable[[Context], list[str]]) -> Migration:
    """Record the shared settings that hold Daily-Dev's value as added, for installs from before the record.

    This is the guess uninstall made for such an install, recorded once, so later steps claim settings the
    normal way instead of starting a list that would leave out what Daily-Dev added before.
    """

    def run(step: Step) -> None:
        step.ctx.ws.record(step.ctx.target.record, [step.ctx.edit(("settingsAdded",), sorted(matching(step.ctx)))])

    return Migration(
        version, "Record the shared settings Daily-Dev added", lambda s: "settingsAdded" not in s.record, run
    )


def offer(
    version: int, feature: str, ask: Callable[[Context], list[Question]], value: Callable[[Context], Any]
) -> Migration:
    """Offer a feature an install has never answered; record the answer, which the refresh then applies."""

    def run(step: Step) -> None:
        step.ctx.ws.record(step.ctx.target.record, [step.ctx.edit((feature,), value(step.ctx))])

    return Migration(
        version,
        f"Offer {feature}",
        lambda s: not isinstance(s.record.get(feature), dict),
        run,
        lambda s: ask(s.ctx),
        note=f"{feature} takes effect once the update refreshes the hooks and rules, in new sessions",
    )


def rename_excluded(step: Step) -> bool:
    """Rename old names in ``excludeSkills`` to their ``dd-`` names; True when one was renamed."""
    current = step.record.get("excludeSkills")
    if not isinstance(current, list):
        return False
    mapping = step.renames()
    renamed = [mapping.get(n, n) if isinstance(n, str) else n for n in current]
    if renamed == current:
        return False
    step.ctx.ws.record(step.ctx.target.record, [step.ctx.edit(("excludeSkills",), list(dict.fromkeys(renamed)))])
    return True


def has_old_excluded(step: Step) -> bool:
    current = step.record.get("excludeSkills")
    mapping = step.renames()
    return isinstance(current, list) and any(isinstance(n, str) and n in mapping for n in current)


RENAME_NOTE = (
    "your own instructions, memory, or workflows that invoke Daily-Dev skills by their old names need the dd- names"
)
