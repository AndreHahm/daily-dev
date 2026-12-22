"""Migrations as code: one per version, run in order for each install above its ``configVersion``.

A migration checks its condition, asks its questions through the answers, and stages its writes in the
workspace, so a later migration reads what an earlier one staged. An offer-migration only records the answer;
the update's refresh applies it. Migrations from before the CLI claim no shared settings; the backfill migration
records them all at once.
"""

import dataclasses
import tarfile
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

from daily_dev.core import gitops, source_tree
from daily_dev.core.answers import Question
from daily_dev.core.editions import Scope
from daily_dev.core.records import COMMIT, REMOVE
from daily_dev.core.result import Refused
from daily_dev.ops import gitignore, record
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


def folder_ignore(version: int) -> Migration:
    """``.daily-dev/`` gets its own ``.gitignore``; an old global ``.daily-dev/`` line stays until doctor removes it.

    The update's refresh writes a Repository install's ``.daily-dev/.gitignore``, and each skill's ``bin sync`` writes
    it in every other repository, so this migration changes nothing itself: it only tells about the old line.
    """
    return Migration(
        version,
        "Keep .daily-dev/ out of git with its own .gitignore",
        lambda s: (
            bool(gitignore.global_lines(s.ctx.ws.home))
            or (s.ctx.target.root is not None and bool(gitignore.repository_lines(s.ctx.target.root)))
        ),
        scopes=frozenset({Scope.user, Scope.repository}),
        note=(
            "a .daily-dev/ line an older setup added to the global gitignore, or to the repository's .gitignore or "
            "exclude file, still hides durable files such as plans from git; daily-dev doctor offers to remove it"
        ),
    )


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


def record_ref(version: int) -> Migration:
    """Rename ``lastUpdateHead`` to ``ref``, and record what the install has from the source tree at that commit.

    Only the skills and sections the install's folders and files still hold count. When the source tree cannot be
    had (the clone lacks the commit, or extracting it fails), ``ref`` stays as recorded and ``installed`` stays
    unset, and the update goes on: it then treats each installed skill as a collision, as it does for any commit
    the clone lacks. A value that is no full commit id is resolved through the clone; one the clone cannot resolve
    stays under the old key, which still marks the install as complete, until the update records its new ``ref``.
    """

    def run(step: Step) -> None:
        ctx = step.ctx
        ref = step.record.get("ref") or step.record.get("lastUpdateHead")
        if not isinstance(ref, str) or not ref:
            return
        known = gitops.has_commit(ctx.clone, ref)
        if not COMMIT.fullmatch(ref):
            if not known:
                ctx.ws.warnings.append(
                    f"{ctx.target.record}: {ref!r} names no commit the clone has, so the update records the "
                    "install's ref once it finishes"
                )
                return
            ref = gitops.head(ctx.clone, ref)
        edits = [ctx.edit(("ref",), ref)]
        if known:
            try:
                tree = source_tree.extract(ctx.clone, ref, ctx.home)
            except (gitops.GitError, Refused, tarfile.TarError, OSError) as error:
                ctx.ws.warnings.append(
                    f"{ctx.target.record}: could not extract the source tree of {ref[:12]} ({error}), so what the "
                    "install holds is recorded once the update finishes"
                )
            else:
                edits.append(ctx.edit(("installed",), record.installed(dataclasses.replace(ctx, source_root=tree))))
        edits.append(ctx.edit(("lastUpdateHead",), REMOVE))
        ctx.ws.record(ctx.target.record, edits)

    return Migration(
        version,
        "Record the install's ref and what it installed",
        lambda s: "lastUpdateHead" in s.record,
        run,
        scopes=frozenset({Scope.user, Scope.repository}),
    )


def offer(
    version: int,
    feature: str,
    ask: Callable[[Context], list[Question]],
    value: Callable[[Context], Any],
    *,
    scopes: frozenset[Scope] = frozenset({Scope.user}),
) -> Migration:
    """Offer a feature an install has never answered; record the answer, which the refresh then applies.

    An offer for a feature that came after Repository scope also reaches a Repository install, which
    records every feature it knew when it was installed.
    """

    def run(step: Step) -> None:
        step.ctx.ws.record(step.ctx.target.record, [step.ctx.edit((feature,), value(step.ctx))])

    return Migration(
        version,
        f"Offer {feature}",
        lambda s: not isinstance(s.record.get(feature), dict),
        run,
        lambda s: ask(s.ctx),
        note=f"{feature} takes effect once the update refreshes the hooks and rules, in new sessions",
        scopes=scopes,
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
