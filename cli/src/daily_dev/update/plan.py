"""The plan pass: every install target, the migrations each one runs, and their questions, written nowhere.

Migrations run in a dry-run workspace, so each one reads what the ones before it staged, and a later step of
the plan sees the renamed names. The plan hash covers what the plan is made from, not the answers, so a run that
supplies the answers matches the run that asked for them.
"""

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from daily_dev.core import gitops, records, target
from daily_dev.core.answers import Option, Question
from daily_dev.core.editions import EDITIONS, Edition, Scope
from daily_dev.core.files import read_json
from daily_dev.core.releases import Release
from daily_dev.core.target import InstallTarget
from daily_dev.ops import shared_settings
from daily_dev.ops.base import Context, Workspace
from daily_dev.update import migrations
from daily_dev.update.migrations.base import Blocked, Step
from daily_dev.update.migrations.claude import LEGACY_KEYS

OBJECT_ID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
HEADING = re.compile(r"## \[?v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\b")


def folder_name(t: InstallTarget) -> str:
    """A name for the install that is safe as one path component: its edition and record."""
    return f"{t.edition.name}-{t.record.stem}"


def prefix(t: InstallTarget) -> str | None:
    """The question prefix of an install: the edition for the User one, the edition and record for a repository's."""
    return None if t.root is None else f"{t.edition.name}@{t.record.stem}"


def _key(t: InstallTarget) -> str:
    return f"{t.edition.name}:{t.scope}:{t.root or ''}"


def _read(path: Path) -> dict[str, Any]:
    try:
        return read_json(path) or {}
    except ValueError:
        return {}


def _legacy(home: Path, edition: Edition) -> bool:
    """An install from before the edition's keys moved into its object, recorded only at the top level."""
    raw = _read(target.daily_dev_home(home) / "config.json")
    nested = records.completed_ref(raw.get(edition.name)) is not None
    return edition.legacy_top_level and not nested and records.completed_ref(raw) is not None


@dataclass
class Targets:
    live: list[InstallTarget] = field(default_factory=list)
    gone: list[InstallTarget] = field(default_factory=list)  # a Repository install whose root no longer exists
    warnings: list[str] = field(default_factory=list)


def targets(home: Path) -> Targets:
    """The User installs first, then each repository's; an interrupted install is left for install to finish."""
    found = target.installs(home)
    users = {t.edition.name for t in found if t.scope is Scope.user}
    config = target.daily_dev_home(home) / "config.json"
    legacy = [
        InstallTarget(e, Scope.user, home, config)
        for e in EDITIONS.values()
        if e.name not in users and _legacy(home, e)
    ]
    out = Targets()
    complete = {_key(t) for t in found}
    for t in target.installs(home, partial=True):
        if _key(t) not in complete and not any(_key(t) == _key(x) for x in legacy):
            out.warnings.append(
                f"the {t.edition.title} User install did not finish; run daily-dev install to finish it, then update"
            )
    for t in [*legacy, *found]:
        (out.live if t.root is None or t.root.is_dir() else out.gone).append(t)
    return out


def recorded(ctx: Context, key: str) -> Any:
    """A key of the edition's record, falling back to the top level for an install from before it was nested."""
    raw = ctx.ws.read_json(ctx.target.record) or {}
    obj = raw.get(ctx.edition.name)
    value = obj.get(key) if isinstance(obj, dict) else None
    if value is None and ctx.edition.legacy_top_level and ctx.target.record == ctx.shared_config:
        value = raw.get(key)
    return value


def recorded_ref(ctx: Context) -> str | None:
    """The commit the install is at, from a migrated record or one the migrations have not reached yet."""
    raw = ctx.ws.read_json(ctx.target.record) or {}
    found = records.completed_ref(raw.get(ctx.edition.name))
    if found is None and ctx.edition.legacy_top_level and ctx.target.record == ctx.shared_config:
        found = records.completed_ref(raw)
    return found


def recorded_version(ctx: Context) -> int:
    value = recorded(ctx, "configVersion")
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


@dataclass
class Migrated:
    """What the migrations of one install did, or would do once their questions are answered."""

    version: int
    questions: list[Question] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    blocked: str | None = None


def migrate(ctx: Context, head: str, *, stage_version: bool = True) -> Migrated:
    """Stage each pending migration in order; one that waits for an answer is left out of what follows.

    A Repository install starts at the current version, since every migration so far edits user-level files.
    The apply pass writes the version last, so it leaves it out here.
    """
    step = Step(ctx, head)
    out = Migrated(recorded_version(ctx))
    for m in migrations.for_edition(ctx.edition):
        if m.version <= out.version or ctx.target.scope not in m.scopes:
            continue
        entry = {"version": m.version, "title": m.title}
        if not m.applies(step):
            out.steps.append({**entry, "status": "skipped"})
            continue
        asked = m.questions(step)
        out.questions += asked
        if any(q.id not in ctx.answers for q in asked):
            out.steps.append({**entry, "status": "waiting"})
            continue
        try:
            m.run(step)
        except Blocked as error:
            out.steps.append({**entry, "status": "blocked"})
            out.blocked = str(error)
            return out
        ctx.ws.apply()
        out.steps.append({**entry, "status": "run"})
        if m.note:
            out.notes.append(m.note)
    if stage_version and out.version < ctx.edition.config_version:
        ctx.ws.record(ctx.target.record, [ctx.edit(("configVersion",), ctx.edition.config_version)])
        ctx.ws.apply()
    return out


def _feed(digest: Any, *parts: str | bytes) -> None:
    for part in parts:
        data = part.encode() if isinstance(part, str) else part
        digest.update(len(data).to_bytes(8, "big") + data)


def _inputs(ctx: Context, names: list[str]) -> list[str]:
    """What the plan reads of one install: its record, Daily-Dev's skill rules and settings, and skill folders.

    A key outside these, such as ``cli.buildTree``, a settings layer, or a rule of the user's own, can change
    between the run that asked and the run that answers without changing the plan.
    """
    ours = {*names, *(n.removeprefix("dd-") for n in names)}
    obj = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    rules = []
    if "sl" in ctx.edition.settings:
        data = ctx.ws.read_json(ctx.target.settings("sl")) or {}
        allow = (data.get("permissions") or {}).get("allow") if isinstance(data.get("permissions"), dict) else None
        rules = sorted(
            r for r in (allow if isinstance(allow, list) else []) if isinstance(r, str) and _skill_rule(r) in ours
        )
    folder = ctx.target.skills
    entries = sorted(n for n in ours if (folder / n).exists() or (folder / n).is_symlink())
    links = [f"{n}@" for n in entries if (folder / n).is_symlink()]
    return [_canonical(obj), *rules, *shared_settings.matching(ctx), *entries, *links]


def _skill_rule(rule: str) -> str | None:
    if not (rule.startswith("Skill(") and rule.endswith(")")):
        return None
    return rule[len("Skill(") : -1].removesuffix(" *")


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def plan_hash(head: str, home: Path, found: Targets, clone: Path) -> str:
    """A digest of what the plan is made from: the head, the repo mode, and each install's inputs."""
    ws = Workspace(home, dry_run=True)
    names = {e: gitops.tree_names(clone, head, f"{e.source}/skills") for e in EDITIONS.values()}
    raw = _read(target.daily_dev_home(home) / "config.json")
    digest = hashlib.sha256()
    _feed(digest, head, _canonical({k: raw.get(k) for k in ("repoMode", *LEGACY_KEYS)}))
    for t in sorted([*found.live, *found.gone], key=_key):
        _feed(digest, _key(t), str(t.record))
        if t in found.gone:
            _feed(digest, _canonical(_read(t.record).get(t.edition.name)))
        else:
            _feed(digest, *_inputs(Context(ws, t, clone, {}, ""), names[t.edition]))
    return digest.hexdigest()


def cli_change(clone: Path, head: str, built: str | None) -> dict[str, Any]:
    """Whether ``cli/`` at the head differs from the tree the installed CLI was built from."""
    tree = gitops.try_git(["rev-parse", "--verify", "--end-of-options", f"{head}:cli"], clone)
    changed = tree is not None and tree != built
    known = isinstance(built, str) and OBJECT_ID.fullmatch(built) is not None
    stat = (
        gitops.try_git(["diff", "--stat", "--end-of-options", str(built), tree], clone)
        if changed and known and tree
        else None
    )
    return {"buildTree": built, "headTree": tree, "changed": changed, "diffstat": stat}


def linked(ctx: Context) -> bool:
    """Whether the install links its skills into the clone, so it follows the clone instead of a release."""
    return recorded(ctx, "linkSkills") is True


# Choosing the release.


def _commit(clone: Path, ref: str | None) -> str | None:
    """The commit ``ref`` names, or None when it is missing or the clone cannot resolve it."""
    if not ref or not gitops.has_commit(clone, ref):
        return None
    return gitops.head(clone, ref)


def major(clone: Path, found: list[Release], ref: str | None) -> int | None:
    """The major of the install at ``ref``: its own release's, else the nearest release before it.

    None for a ref the clone lacks or one no release comes before, such as a record from before the releases.
    """
    commit = _commit(clone, ref)
    if commit is None:
        return None
    at = [r for r in found if r.commit == commit]
    before = at or [r for r in found if gitops.is_ancestor(clone, r.commit, commit)]
    return max(before).key[0] if before else None


@dataclass(frozen=True)
class Choice:
    """The release an update moves to, and the latest release of the next major, which only the user may cross to."""

    release: Release
    newer: Release | None = None


def choose(clone: Path, found: list[Release], refs: list[str | None]) -> Choice:
    """The latest release of the oldest install's major; installs without a major take the latest of any.

    ``found`` is not empty.
    """
    majors = [m for ref in refs if (m := major(clone, found, ref)) is not None]
    if not majors:
        return Choice(found[-1])
    oldest = min(majors)
    stay = max(r for r in found if r.key[0] == oldest)
    later = [r for r in found if r.key[0] > oldest]
    if not later:
        return Choice(stay)
    following = min(r.key[0] for r in later)
    return Choice(stay, max(r for r in later if r.key[0] == following))


def ahead(clone: Path, pin: str, ref: str | None) -> bool:
    """Whether the install at ``ref`` is past ``pin``, which would move it backwards."""
    commit = _commit(clone, ref)
    return commit is not None and commit != pin and gitops.is_ancestor(clone, pin, commit)


def major_question(choice: Choice) -> Question:
    newer = choice.newer
    assert newer is not None  # noqa: S101 - only asked when a newer major exists
    now, next_ = choice.release.key[0], newer.key[0]
    return Question(
        "crossMajor",
        f"Update to v{next_} (changelog below)?",
        (
            Option("stay", f"Stay on v{now}", f"Update to {choice.release.tag}, the latest v{now} release"),
            Option("cross", f"Cross to v{next_}", f"Update to {newer.tag}; read its changelog first"),
        ),
        user_only=True,
        yes="stay",
    )


def major_changelog(clone: Path, newer: Release) -> list[str]:
    """The sections of ``CHANGELOG.md`` at ``newer`` for the releases of its major, newest first."""
    text = gitops.try_git(["show", f"{newer.commit}:CHANGELOG.md"], clone) or ""
    sections: list[list[str]] = []
    current: list[str] | None = None
    for line in text.splitlines():
        if line.startswith("## "):
            match = HEADING.match(line)
            current = [] if match and int(match[1]) == newer.key[0] else None
            if current is not None:
                sections.append(current)
        if current is not None:
            current.append(line)
    return ["\n".join(s).strip() for s in sections]
