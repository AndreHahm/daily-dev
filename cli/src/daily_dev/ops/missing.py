"""The missing parts of an install: install's steps, run from the source tree of the commit the install is at.

Install and repair share these steps. An install that exists gets only what is missing (``add_only``), exactly as
it was at its recorded ``ref``, whatever the clone has checked out; a part that exists stays as it is, changed or
not, since putting back a changed part is repair's. Doctor reruns the same steps as a dry run against the same
source tree, so a clone that moved past the install shows no drift, and repair applies them. A link-mode install
follows the clone instead: its source is the clone's working tree and its ``ref`` the clone's HEAD.
"""

import dataclasses
from collections.abc import Callable
from pathlib import Path

from daily_dev.core import gitops, releases, source_tree
from daily_dev.core.records import completed_ref, unmigrated
from daily_dev.core.releases import Release
from daily_dev.core.result import Refused
from daily_dev.ops import (
    claude_settings,
    codex_settings,
    gitignore,
    hooks,
    instructions,
    mcp,
    prereqs,
    presets,
    record,
    remotes,
    resolver_install,
    shared_settings,
    skills,
)
from daily_dev.ops.base import Context


class NoRef(Refused):
    """The clone lacks the commit an install records, so nothing of that install can be put back from it."""

    code = "missing-ref"


def _settings(ctx: Context) -> None:
    if "s" in ctx.edition.settings:
        claude_settings.plan(ctx, status_line=not ctx.add_only)  # a status line the user removed stays removed
    if "toml" in ctx.edition.settings:
        codex_settings.plan(ctx)


def _init(ctx: Context) -> None:
    if ctx.target.root is not None:
        resolver_install.init(ctx.ws, ctx.target.root, add_only=ctx.add_only)


# One install's steps, in SETUP.md's order; each is applied before the next plans.
STEPS: tuple[Callable[[Context], None], ...] = (
    record.start,
    shared_settings.record,  # before any step claims a shared setting
    gitignore.exclude_lines,
    skills.plan,
    _settings,
    gitignore.daily_dev_folder,
    _init,
    instructions.plan,
    hooks.plan,
    presets.plan,
    prereqs.companion,
    mcp.plan,
    record.finish,  # last: ref marks the install as complete
)


def linked(ctx: Context) -> bool:
    obj = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    return isinstance(obj, dict) and obj.get("linkSkills") is True


def recorded_ref(ctx: Context) -> str | None:
    obj = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    return completed_ref(obj)


def at_ref(ctx: Context) -> Context:
    """The install reading its parts from the source tree of its recorded ``ref``, or a link-mode one from the clone.

    Raises NoRef when the record names no commit the clone has; ``daily-dev update`` brings the install to one.
    """
    if linked(ctx):
        return dataclasses.replace(ctx, source_root=None, ref=gitops.head(ctx.clone))
    ref = recorded_ref(ctx)
    if ref is None and unmigrated(ctx.ws.read_json(ctx.target.record) or {}, ctx.edition.name):
        msg = (
            f"the {ctx.edition.title} install in {ctx.target.base} records its commit as lastUpdateHead, the key an "
            "earlier daily-dev wrote; run daily-dev update first, which migrates the record"
        )
        raise NoRef(msg)
    if ref is None or not gitops.has_commit(ctx.clone, ref):
        shown = "no commit" if ref is None else f"{ref[:12]}, which {ctx.clone} does not have"
        msg = (
            f"the {ctx.edition.title} install in {ctx.target.base} records {shown}, so its parts cannot be put back "
            "as they were; run daily-dev update first"
        )
        raise NoRef(msg)
    commit = gitops.head(ctx.clone, ref)
    return dataclasses.replace(ctx, source_root=source_tree.extract(ctx.clone, commit, ctx.home), ref=commit)


def put_back(ctx: Context) -> None:
    """Run every step, each applied before the next plans."""
    for step in STEPS:
        step(ctx)
        ctx.ws.apply()


def trusted(clone: Path, mode: str) -> list[Release]:
    """The trusted releases as last fetched, without a fetch: tags on the remembered default branch."""
    remote = releases.remote_for(mode)
    branch = remotes.remembered_branch(clone, remote)
    return releases.releases(clone, remote, branch) if branch else []


def committed(ctx: Context) -> bool:
    """A Repository install whose skills and hook scripts are committed, so a teammate's update reaches it."""
    obj = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    return ctx.repository and isinstance(obj, dict) and obj.get("skillsTracked") is True and not linked(ctx)


Part = tuple[tuple[str, str], ...] | None  # a part's files as (path inside it, blob id), or None when absent


def _parts_at(ctx: Context, commit: str) -> dict[str, Part]:
    """Each skill folder and hook script of the edition at ``commit``, by ``skills/<name>`` or ``hooks/<script>``,
    from git's blob ids; no source tree is extracted."""
    src = ctx.edition.source
    out = gitops.git(
        ["ls-tree", "-r", "-z", "--end-of-options", commit, "--", f"{src}/skills", f"{src}/hooks"], ctx.clone
    )
    found: dict[str, list[tuple[str, str]]] = {}
    for entry in (e for e in out.split("\0") if e):
        meta, _, path = entry.partition("\t")
        blob = meta.split()[2]
        kind, name, *rest = Path(path).relative_to(src).parts
        found.setdefault(f"{kind}/{name}", []).append(("/".join(rest), blob))
    return {key: tuple(sorted(files)) for key, files in found.items()}


def _installed(ctx: Context, key: str) -> Part:
    """The installed part's files with their blob ids, as git would store them; None when it is absent."""
    kind, name = key.split("/", 1)
    dest = (ctx.target.skills if kind == "skills" else ctx.target.hooks) / name
    if dest.is_symlink() or not dest.exists():
        return None
    paths = [dest] if dest.is_file() else sorted(p for p in dest.rglob("*") if p.is_file() and not p.is_symlink())
    if not paths:
        return None
    blobs = gitops.git(["hash-object", "--no-filters", "--", *map(str, paths)], ctx.clone).split("\n")
    rel = ["" if dest.is_file() else str(p.relative_to(dest)) for p in paths]
    return tuple(sorted(zip(rel, blobs, strict=True)))


def _keys(ctx: Context, *trees: dict[str, Part]) -> list[str]:
    """The parts that count: the skills install puts in place and the scripts of the enabled features."""
    skipped = set(record.excluded(ctx))
    on = set(hooks.scripts(ctx, [f for f in hooks.FEATURES if f in ctx.edition.features() and hooks.enabled(ctx, f)]))
    keys = {k for tree in trees for k in tree}
    return sorted(
        k
        for k in keys
        if (k.startswith("skills/") and k.split("/", 1)[1] not in skipped)
        or (k.startswith("hooks/") and k.split("/", 1)[1] in on)
    )


def updated_elsewhere(ctx: Context, found: list[Release]) -> Release | None:
    """The newest release after the install's ``ref`` that a teammate's committed update moved its files to.

    Part by part, from git's blob ids: some part equals that release's and differs from ``ref``'s (a part the
    release removed counts when it is gone), and no part is still as it was at ``ref`` where the release changed
    it. A customized part, which equals neither, and a missing one decide nothing. ``ctx`` carries the recorded
    answers. A ref the clone lacks gives None.
    """
    ref = recorded_ref(ctx)
    if not committed(ctx) or ref is None or not gitops.has_commit(ctx.clone, ref):
        return None
    commit = gitops.head(ctx.clone, ref)
    newer = [r for r in found if r.commit != commit and gitops.is_ancestor(ctx.clone, commit, r.commit)]
    if not newer:
        return None
    old = _parts_at(ctx, commit)
    seen: dict[str, Part] = {}
    parts = {r.commit: _parts_at(ctx, r.commit) for r in newer}
    for release in sorted(newer, reverse=True):
        new = parts[release.commit]
        evidence = against = False
        for key in _keys(ctx, old, new):
            if key not in seen:
                seen[key] = _installed(ctx, key)
            have, was, now = seen[key], old.get(key), new.get(key)
            if was == now:
                continue
            if have == now and (have is not None or key.startswith("skills/")):
                evidence = True
            elif have is not None and have == was:
                against = True
        if evidence and not against:
            # Later releases that left every part as it was match as well; the earliest is the one installed.
            same = [r for r in newer if r <= release and parts[r.commit] == new]
            return min(same)
    return None
