"""The apply pass: the clone, the CLI itself, then every install, step by step, from the pinned source tree.

The clone's checked-out branch moves only for link-mode installs, which follow it: it is fast-forwarded to the
default branch's head. Every other install, and the CLI, comes from the source tree of the pin.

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
from daily_dev.core import gitops, source_tree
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
    tree: Path  # the pin's source tree
    follow: bool = False  # a link-mode install follows the clone, so its branch moves to the link head
    cli_offered: bool = True  # False when the pin's cli/ is older than the one the installed CLI was built from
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
    """For link-mode installs, fast-forward the clone to their link head, stashing local changes if the user chose
    to; then bring a fork's own default branch level with upstream's.

    Without a link-mode install that can follow, the checked-out branch and the working tree are left alone.
    """
    repo, pinned = a.repo, a.pinned
    if a.follow and pinned.link is not None:
        _fast_forward(a, pinned.link)
    if pinned.remote == "upstream" and gitops.try_git(["remote", "get-url", "--", "origin"], repo):
        tip = pinned.branch_head
        try:
            gitops.push(repo, "origin", f"{tip}:refs/heads/{pinned.branch}")
        except gitops.GitError as error:
            a.ws.warnings.append(f"could not sync your fork's {pinned.branch}: {error}")


def _fast_forward(a: Apply, target: str) -> None:
    """Move the clone's branch to ``target``; the plan checked the branch and that this is a fast-forward."""
    repo, pinned = a.repo, a.pinned
    if gitops.head(repo) == target:
        return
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
    gitops.git(["merge", "--ff-only", "--quiet", "--end-of-options", target], repo)
    a.ws.change(repo, "", Action.changed, target)


def self_update(a: Apply, config: Path) -> None:
    """Reinstall the CLI from the pin's source tree when approved, then hand over to it; a failure stops everything."""
    if a.continuing or not a.cli_offered or a.answers.get("selfUpdate") != "install":
        return
    staged = self_install.plan(a.ws, a.repo, config, ref=a.pinned.head, source=a.tree)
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


def old_skills(repo: Path, old_ref: str | None, ctx: Context, empty: Path) -> Path:
    """The edition's skills at the install's ``ref``, from its source tree; under ``empty`` for a commit it lacks."""
    base = source_tree.extract(repo, old_ref, ctx.home) if old_ref is not None else empty / "empty"
    return base / ctx.edition.source / "skills"


def migrate_only(a: Apply, ctx: Context, key: str, head: str) -> None:
    """An install ahead of the pin: its record migrations only; its files and ``ref`` stay as they are."""
    if not a.done(f"{key}:migrate"):
        plan.migrate(ctx, head)
        a.mark(f"{key}:migrate")


def install_steps(a: Apply, ctx: Context, key: str, additions_changed: bool, head: str) -> None:
    """Every step of one install, moving it to ``head``, skipping those a run before this one finished."""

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
        new = ctx.source("skills")
        old_tree = old_skills(a.repo, old_ref, ctx, a.trees)
        if key not in a.run.matrix:
            # Kept before anything changes, so a resumed run finishes these entries instead of recomputing them
            # from a folder this step already changed.
            a.run.matrix[key] = [e.to_json() for e in matrix.build(ctx, old_ref, head, old_tree, new)]
            a.save()
        entries = [matrix.Entry.from_json(e) for e in a.run.matrix[key]]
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
