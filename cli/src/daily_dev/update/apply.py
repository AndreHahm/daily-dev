"""The apply pass: bring the clone to the pinned head, update the CLI itself, then every install, step by step.

Each step is applied before the next one plans, and recorded in the run state when done, so an interrupted run
resumes at the first step that did not finish. Every step is safe to repeat. Ownership claims are written before
the settings they describe; ``configVersion``, ``ref``, and ``installed`` go last, and ``ref`` only when no skill of
the install still waits for a choice.
"""

import dataclasses
import os
import shutil
from collections.abc import Callable
from pathlib import Path

from daily_dev.commands import uninstall
from daily_dev.core import gitops
from daily_dev.core.answers import Answer
from daily_dev.core.result import Action, Refused
from daily_dev.ops import (
    claude_settings,
    codex_settings,
    gitignore,
    hooks,
    instructions,
    mcp,
    presets,
    record,
    resolver_install,
    self_install,
    shared_settings,
    skills,
)
from daily_dev.ops.base import Context, StepFailed, Workspace
from daily_dev.update import matrix, plan, recorded, state
from daily_dev.update.source import Pinned


class Reexec(Exception):
    """The CLI reinstalled itself; the command starts the new one with ``update --continue``."""


@dataclasses.dataclass
class Apply:
    ws: Workspace
    repo: Path
    pinned: Pinned
    answers: dict[str, Answer]
    run: state.RunState
    trees: Path
    continuing: bool = False

    def done(self, step: str) -> bool:
        return step in self.run.completed

    def save(self) -> None:
        if not self.ws.dry_run:
            state.save(self.ws.home, self.run)

    def mark(self, step: str) -> None:
        self.ws.apply()
        if not self.ws.dry_run:
            self.run.completed.append(step)
            state.save(self.ws.home, self.run)


# Shared steps, once per run.


def bring_clone(a: Apply) -> None:
    """Stash local changes if the user chose to, then fast-forward the clone to the pinned head."""
    repo, pinned = a.repo, a.pinned
    if gitops.status(repo):
        if a.answers.get("cloneDirty") != "stash":
            msg = f"{repo} has local changes; commit or stash them, then run update again"
            raise Refused(msg)
        gitops.git(["stash", "push", "--include-untracked", "-m", f"daily-dev update {a.run.runId}"], repo)
        a.ws.warnings.append(f"stashed the local changes in {repo}; git stash pop brings them back")
    branch = gitops.try_git(["symbolic-ref", "--short", "-q", "HEAD"], repo)
    if branch != pinned.branch:
        msg = f"{repo} is on {branch or 'a detached HEAD'}, not {pinned.branch}; switch to it, then run update again"
        raise Refused(msg)
    if gitops.head(repo) != pinned.head:
        gitops.git(["merge", "--ff-only", "--quiet", "--end-of-options", pinned.head], repo)
        a.ws.change(repo, "", Action.changed, pinned.head)
    if pinned.remote == "upstream" and gitops.try_git(["remote", "get-url", "--", "origin"], repo):
        try:
            gitops.push(repo, "origin", f"{pinned.head}:refs/heads/{pinned.branch}")
        except gitops.GitError as error:
            a.ws.warnings.append(f"could not sync your fork's {pinned.branch}: {error}")


def self_update(a: Apply, config: Path) -> None:
    """Reinstall the CLI from the pinned head when approved, then hand over to it; a failure stops everything."""
    if a.continuing or a.answers.get("selfUpdate") != "install":
        return
    staged = self_install.plan(a.ws, a.repo, config)
    a.ws.apply()  # raises StepFailed before any migration or install write
    a.run.warnings = [*a.run.warnings, *(w for w in a.ws.warnings if w not in a.run.warnings)]
    a.mark("selfUpdate")
    if staged and not a.ws.dry_run:
        raise Reexec


def reexec(as_json: bool) -> None:
    """Start the reinstalled CLI on the same run; it never self-updates again."""
    exe = shutil.which("daily-dev")
    if exe is None:
        msg = "daily-dev reinstalled itself but is not on PATH; run daily-dev update --continue"
        raise StepFailed(msg)
    os.execv(exe, [exe, "update", "--continue", *(["--json"] if as_json else [])])  # noqa: S606


def drop(target_ctx: Context) -> None:
    """Uninstall what is left of an install whose repository is gone; nothing inside the missing root is touched."""
    ctx = dataclasses.replace(target_ctx, answers={f"{target_ctx.prefix}.removeTrust": "remove"})
    uninstall.remove_install(ctx)


# One install's steps.


def _settings(ctx: Context) -> None:
    if "s" in ctx.edition.settings:
        claude_settings.plan(ctx, status_line=False)
    if "toml" in ctx.edition.settings:
        codex_settings.plan(ctx, trust_step=False)


def _init(ctx: Context) -> None:
    if ctx.target.root is not None:
        resolver_install.init(ctx.ws, ctx.target.root)


def _presets(ctx: Context) -> None:
    presets.plan(ctx)
    ctx.ws.apply()
    presets.reconcile(ctx)


def link_refresh(ctx: Context) -> None:
    """Link mode: link each new skill, and drop links into the clone that are dead or now excluded.

    A real folder, or a link that points elsewhere, is the user's own and stays, reported.
    """
    ws, folder = ctx.ws, ctx.target.skills
    names = set(skills.names(ctx))
    for name in sorted(names):
        source, dest = ctx.source("skills", name), folder / name
        if dest.is_symlink() and os.path.realpath(dest) == os.path.realpath(source):
            continue
        if dest.exists() or dest.is_symlink():
            ws.warnings.append(f"kept {dest}, which is not a link to the clone's {name}")
            continue
        ws.change(dest, "", Action.added, str(source))
        ws.act(_link(source, dest))
    excluded = set(record.excluded(ctx))
    for path in sorted(folder.iterdir()) if folder.is_dir() else []:
        alive = (path / "SKILL.md").is_file()  # a folder git left behind for ignored files is no skill
        if path.is_symlink() and skills._ours(ctx, path) and (not alive or path.name in excluded):
            ws.remove(path, root=ctx.root_for(folder))
            ws.change(path, "", Action.removed)


def _link(source: Path, dest: Path) -> Callable[[], None]:
    def link() -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.symlink_to(source, target_is_directory=True)

    return link


def finish(ctx: Context, head: str, waiting: list[str]) -> None:
    """Last: the version, what is installed now, and ``ref`` unless a skill still waits for its merge."""
    edits = [ctx.edit(("configVersion",), ctx.edition.config_version)]
    if waiting:
        ctx.ws.warnings.append(
            f"{', '.join(waiting)} in {ctx.target.skills} wait for their merge; this install keeps its ref until "
            "daily-dev update --finish-merges installs them"
        )
        edits.append(ctx.edit(("installed",), record.installed(ctx)))
    else:
        edits += record.complete(ctx, head)
    ctx.ws.record(ctx.target.record, edits)


def install_steps(a: Apply, ctx: Context, key: str, additions_changed: bool) -> None:
    """Every step of one install, skipping those a run before this one finished."""
    head = a.pinned.head

    def step(name: str, run: Callable[[], object]) -> None:
        full = f"{key}:{name}"
        if not a.done(full):
            run()
            a.mark(full)

    step("migrate", lambda: plan.migrate(ctx, head, stage_version=False))
    ctx = dataclasses.replace(ctx, answers={**recorded.answers(ctx), **a.answers})

    def record_step() -> None:
        record.start(ctx)
        shared_settings.record(ctx)

    step("record", record_step)
    step("exclude", lambda: gitignore.exclude_lines(ctx))

    def skill_step() -> None:
        if ctx.answer("skillMode") == "link":
            link_refresh(ctx)
            return
        old = plan.recorded_ref(ctx)
        old_ref = old if isinstance(old, str) and gitops.has_commit(a.repo, old) else None
        trees = a.trees / plan.folder_name(ctx.target)
        new = matrix.extract(a.repo, head, f"{ctx.edition.source}/skills", trees / "new")
        if key not in a.run.matrix:
            # Kept before anything changes, so a resumed run finishes these entries instead of recomputing them
            # from a folder this step already changed.
            matrix.extract(a.repo, old_ref, f"{ctx.edition.source}/skills", trees / "old")
            a.run.matrix[key] = [e.to_json() for e in matrix.build(ctx, old_ref, head, trees)]
            a.save()
        entries = [matrix.Entry.from_json(e) for e in a.run.matrix[key]]
        old_tree = matrix.extract(a.repo, old_ref, f"{ctx.edition.source}/skills", trees / "old")
        merges = matrix.Merges(a.run.runId, plan.folder_name(ctx.target), old_tree, new, head, old_ref)
        a.run.waiting[key] = matrix.apply(ctx, entries, new, merges)

    step("skills", skill_step)
    step("settings", lambda: _settings(ctx))
    step("ignore", lambda: gitignore.daily_dev_folder(ctx))
    step("init", lambda: _init(ctx))
    if additions_changed:
        step("instructions", lambda: instructions.plan(ctx))
    step("hooks", lambda: hooks.plan(ctx))
    step("presets", lambda: _presets(ctx))
    step("mcp", lambda: mcp.plan(ctx))
    step("finish", lambda: finish(ctx, head, a.run.waiting.get(key, [])))
