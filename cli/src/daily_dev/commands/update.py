"""``daily-dev update``: update the CLI itself and every install to one pinned release, or the commit ``--to`` names.

The plan pass fetches the default branch and the release tags, pins the latest trusted release of the oldest
install's major (asking before it crosses to the next major), and works out every install's migrations, audit
matrix, changelog, and questions, all at once, writing nothing to any install. An install already past the pin
stays as it is. A run that stops for answers leaves the run state, so the run that brings them plans from the same
pin. The apply pass then reinstalls the CLI from the pin's source tree when the user agrees and hands over to it,
and updates each install step by step from that tree; an interrupted run resumes where it stopped. Link-mode
installs follow the clone instead: the clone's branch is fast-forwarded to the default branch's head for them.
"""

import dataclasses
import functools
import shutil
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import typer

from daily_dev.core import files, gitops, releases, source_tree, validate
from daily_dev.core.answers import Answer, Answers, Option, Question
from daily_dev.core.editions import Scope
from daily_dev.core.lock import write_lock
from daily_dev.core.records import REMOVE
from daily_dev.core.releases import Release
from daily_dev.core.resolver import ResolverError
from daily_dev.core.result import Action, InputNeeded, Refused, Report, run
from daily_dev.core.target import InstallTarget
from daily_dev.ops import clone, gitignore, missing, questions, record, resolver_install, self_install
from daily_dev.ops.base import Context, StepFailed, Workspace, commit_list, copy_tree
from daily_dev.options import (
    AllowSelfUpdate,
    ConfirmUserAnswers,
    Continue,
    DryRun,
    FinishMerges,
    Json,
    Restart,
    To,
    Yes,
)
from daily_dev.options import Answers as AnswersOption
from daily_dev.update import apply, changelog, matrix, merge, plan, recorded, source, state
from daily_dev.update.source import Pinned

O = Option
PROCEED = Question("proceed", "Apply this update?", (O("update", "Update"), O("stop", "Stop")))
SELF_UPDATE = Question(
    "selfUpdate",
    "daily-dev itself changed at the commit the update moves to. Reinstall it from there before updating? This runs uv.",
    (
        O("install", "Reinstall it", "The new daily-dev then runs the update, with its own migrations"),
        O("skip", "Skip"),
    ),
    user_only=True,
    yes="skip",
)
CLONE_DIRTY = Question(
    "cloneDirty",
    "The Daily-Dev clone has local changes. Stash them before the update fast-forwards it for the link-mode installs?",
    (O("stop", "Stop", "Commit or stash them yourself, then update again"), O("stash", "Stash them")),
)
WAITING = "customized skills, collisions, and skills removed upstream that you changed"


@dataclasses.dataclass
class Options:
    answers: Answers
    dry_run: bool
    restart: bool = False
    continue_: bool = False
    allow_self_update: bool = False
    as_json: bool = False
    finish_merges: bool = False
    to: str | None = None


def _label(t: InstallTarget) -> str:
    where = "User scope" if t.root is None else f"Repository scope in {t.root}"
    return f"{t.edition.title}, {where}"


def drop_question(t: InstallTarget) -> Question:
    """A Repository install whose root is gone; the update skips it either way."""
    opts = (
        O("keep", "Keep the record", "The repository may be on a drive that is not mounted"),
        O("drop", "Drop the record", "Remove the install's record and what it added outside the repository"),
    )
    return Question(f"dropRecord.{t.record.stem}", f"{t.root} no longer exists. Drop its install record?", opts)


def _saved(home: Path, opts: Options, repo: Path) -> state.RunState | None:
    """The run state a later run of the same update keeps, or None for a fresh fetch."""
    if opts.restart and not opts.dry_run:
        state.clear(home)
    saved = None if opts.restart else state.load(home)
    if opts.continue_ and (saved is None or saved.phase != "applying"):
        msg = "there is no update to continue; run daily-dev update"
        raise Refused(msg)
    if saved is None:
        return None
    if opts.to is not None and opts.to != saved.to:
        msg = (
            f"the update planned on {saved.created} pinned {saved.tag or saved.head}, not {opts.to}; "
            f"run update --restart --to {opts.to} to plan it again"
        )
        raise Refused(msg)
    if not gitops.has_commit(repo, saved.head):
        msg = f"the update planned on {saved.created} pinned {saved.head}, which {repo} no longer has; run update --restart"
        raise Refused(msg)
    return saved


def _older_plan(saved: state.RunState) -> list[str]:
    if not saved.planned_before_releases:
        return []
    text = (
        f"an older daily-dev planned this update on {saved.created} at {saved.head[:12]}, the default branch's head "
        "then, so the installs land on that commit, not on a release; a later update moves them on from there"
    )
    return [text]


def off_branch(pinned: Pinned, remote: str, branch: str) -> Question:
    text = (
        f"{pinned.to} ({pinned.head[:12]}) is not on {remote}/{branch}, so no review of that branch covers it. "
        "Update to it anyway?"
    )
    return Question("offBranch", text, (O("stop", "Stop"), O("update", "Update to it")), user_only=True, yes="stop")


def downgrade(labels: list[str], pinned: Pinned) -> Question:
    text = (
        f"--to {pinned.to} ({pinned.head[:12]}) comes before the commit these installs are at: {'; '.join(labels)}. "
        "Move them back to it? The CLI itself and the resolver stay as they are."
    )
    return Question(
        "downgrade", text, (O("stop", "Stop"), O("downgrade", "Move them back")), user_only=True, yes="stop"
    )


def _ask_major(opts: Options, question: Question, log: list[str]) -> Answer:
    """Answer the major question; a prompt in a terminal shows the changelog first."""
    ask = opts.answers.ask_one

    def show_then_ask(q: Question) -> Answer:
        typer.echo("\n\n".join(log) or "(no changelog sections for this major)", err=True)
        return ask(dataclasses.replace(q, text=q.text.replace("(changelog below)", "(changelog above)")))

    opts.answers.ask_one = show_then_ask
    try:
        return opts.answers.resolve_all(lambda _: [question])[question.id]
    finally:
        opts.answers.ask_one = ask


def _choose(opts: Options, home: Path, repo: Path, mode: str, found: plan.Targets) -> tuple[Pinned | None, dict]:
    """Fetch, and pin the commit ``--to`` names or the release to move to; None when the user stops.

    Its questions are answered before anything else is planned, since every later question depends on the pin. A
    run whose installs all link their skills pins no release: they follow the clone, and so does the CLI.
    """
    fetched = source.fetch(repo, mode)
    info: dict[str, Any] = {"warnings": fetched.warnings}
    ws = Workspace(home, dry_run=True)
    contexts = [Context(ws, t, repo, {}, mode, plan.prefix(t)) for t in found.live]
    linked = [plan.linked(c) for c in contexts]
    link = None
    if any(linked):
        link, _ = source.link_head(repo, fetched.remote, fetched.branch, fetched.tip)
    if opts.to is not None:
        pinned, on_branch = source.to(repo, fetched, opts.to)
        if not on_branch:
            question = off_branch(pinned, fetched.remote, fetched.branch)
            info["warnings"] = [*fetched.warnings, question.text.removesuffix(" Update to it anyway?")]
            if opts.answers.resolve_all(lambda _: [question])[question.id] != "update":
                return None, info
        behind = [
            _label(c.target)
            for c, lk in zip(contexts, linked, strict=True)
            if not lk and plan.ahead(repo, pinned.head, plan.recorded_ref(c))
        ]
        if behind:
            question = downgrade(behind, pinned)
            moving = f"--to {pinned.to} would move these installs back: {'; '.join(behind)}"
            info["warnings"] = [*info["warnings"], moving]
            if opts.answers.resolve_all(lambda _: [question])[question.id] != "downgrade":
                return None, info
        return dataclasses.replace(pinned, link=link), info
    if linked and all(linked):
        return dataclasses.replace(source.linked_only(fetched), link=link), info
    if not fetched.releases:
        msg = (
            f"{fetched.remote}/{fetched.branch} has no release yet (a vX.Y.Z tag on it); "
            "run daily-dev update --to <ref> to update to a commit instead"
        )
        raise Refused(msg)
    refs = [plan.recorded_ref(c) for c, lk in zip(contexts, linked, strict=True) if not lk]
    choice = plan.choose(repo, fetched.releases, refs)
    chosen = choice.release
    if choice.newer is not None:
        question = plan.major_question(choice)
        log = plan.major_changelog(repo, choice.newer)
        info["newer"] = {"tag": choice.newer.tag, "changelog": log}
        try:
            answer = _ask_major(opts, question, log)
        except InputNeeded as needed:
            needed.data = {"release": {"tag": chosen.tag, **info}, "notes": [question.text, *log]}
            needed.warnings.extend(w for w in fetched.warnings if w not in needed.warnings)
            raise
        info["crossMajor"] = answer
        if answer == "cross":
            chosen = choice.newer
    return dataclasses.replace(source.release(fetched, chosen), link=link), info


@dataclasses.dataclass
class Plan:
    home: Path
    repo: Path
    mode: str
    pinned: Pinned
    found: plan.Targets
    trees: Path
    tree: Path  # the pin's source tree
    cli_offered: bool = True  # whether the update may rebuild the CLI from the pin
    resolver_kept: bool = False  # whether the resolver user copy stays, being newer than the pin's
    # Committed Repository installs whose files a teammate's update moved to a newer release, by install key.
    adopted: dict[str, Release] = dataclasses.field(default_factory=dict)

    def ref_of(self, ctx: Context) -> str | None:
        """The commit the install is at: the release its committed files hold when adopted, else its ``ref``."""
        found = self.adopted.get(install_key(ctx))
        return found.commit if found is not None else plan.recorded_ref(ctx)

    @functools.cached_property
    def link_tree(self) -> Path:
        """The source tree of the link head, which the clone's working tree holds once it moved there."""
        return source_tree.extract(self.repo, self.pinned.link or self.pinned.branch_head, self.home)

    @functools.cached_property
    def any_linked(self) -> bool:
        ws = Workspace(self.home, dry_run=True)
        return any(plan.linked(ctx) for ctx in self.contexts(ws, {}))

    @functools.cached_property
    def blocked(self) -> str | None:
        """Why the link-mode installs cannot follow the clone this run, or None; the others go on."""
        return source.link_ready(self.repo, self.pinned) if self.any_linked else None

    def rolls_back(self, ctx: Context) -> bool:
        """Whether ``--to`` moves the install back past its ``ref``, which the user approved while planning."""
        if plan.linked(ctx) or self.pinned.to is None:
            return False
        return plan.ahead(self.repo, self.pinned.head, self.ref_of(ctx))

    def skipped(self, ctx: Context) -> bool:
        return self.blocked is not None and plan.linked(ctx)

    def contexts(self, ws: Workspace, answers: dict[str, Answer]) -> list[Context]:
        """Each live install; a copy-mode one reads its files from the pin's source tree, a linked one the clone."""
        out = []
        for t in self.found.live:
            ctx = Context(ws, t, self.repo, answers, self.mode, plan.prefix(t))
            out.append(ctx if plan.linked(ctx) else dataclasses.replace(ctx, source_root=self.tree))
        return out

    @property
    def follow(self) -> bool:
        """Whether a link-mode install follows the clone, so the clone moves to the link head."""
        return self.any_linked and self.blocked is None

    def head_for(self, ctx: Context) -> str:
        """The commit the install moves to: the pin, or for a link-mode install the clone's HEAD once it moved."""
        if plan.linked(ctx):
            return self.pinned.link or self.pinned.branch_head
        return self.pinned.head

    def own_head(self, ctx: Context) -> str:
        """The commit the install is at, for an install ahead of the pin, whose migrations read it."""
        return gitops.head(self.repo, str(self.ref_of(ctx)))

    def ahead(self, ctx: Context) -> bool:
        """Whether the install is past the release, which it then keeps; ``--to`` may move it anywhere."""
        if plan.linked(ctx) or self.pinned.to is not None:
            return False
        return plan.ahead(self.repo, self.pinned.head, self.ref_of(ctx))

    def additions(self, ctx: Context) -> Path:
        return (self.link_tree if plan.linked(ctx) else self.tree) / ctx.edition.source / "ADDITIONS.md"

    def additions_changed(self, ctx: Context) -> bool:
        last = self.ref_of(ctx)
        if last is None or not gitops.has_commit(self.repo, last):
            return True
        return changelog.additions(self.repo, ctx.edition.source, last, self.head_for(ctx)) is not None

    def entries(self, ctx: Context) -> list[matrix.Entry]:
        """The audit matrix of one install, from the source trees at its ref and at the pin."""
        last = self.ref_of(ctx)
        old_ref = last if last is not None and gitops.has_commit(ctx.clone, last) else None
        old = apply.old_skills(ctx.clone, old_ref, ctx, self.trees)
        return matrix.build(ctx, old_ref, self.pinned.head, old, ctx.source("skills"))

    def copies(self, ctx: Context) -> bool:
        """Whether the install copies its skills, so the matrix applies (links follow the clone)."""
        return recorded.answers(ctx).get(f"{ctx.prefix}.skillMode") != "link"

    def outstanding(self, cli_changed: bool) -> bool:
        """Whether there is anything to apply: a stale install, a gone one, or a new CLI."""
        if self.found.gone or cli_changed:
            return True
        ws = Workspace(self.home, dry_run=True)
        for ctx in self.contexts(ws, {}):
            if self.skipped(ctx):
                continue
            stale = plan.recorded_version(ctx) < ctx.edition.config_version
            if stale or install_key(ctx) in self.adopted:
                return True
            if not self.ahead(ctx) and self.ref_of(ctx) != self.head_for(ctx):
                return True
        return False


def update_report(opts: Options, home: Path) -> Report:
    config = home / ".daily-dev" / "config.json"
    repo = clone.path(home)
    if not clone.check(home):
        msg = f"{repo} does not exist; run daily-dev install first"
        raise Refused(msg)
    shared = Workspace(home, dry_run=True).read_json(config) or {}
    mode = shared.get("repoMode")
    if not isinstance(mode, str):
        msg = f"{config} records no repoMode; run daily-dev install first"
        raise Refused(msg)
    found = plan.targets(home)
    if not found.live and not found.gone:
        msg = "no Daily-Dev install is recorded; run daily-dev install first"
        raise Refused(msg)
    for t in found.live:
        t.check_config_home()  # before the fetch and every write
    saved = _saved(home, opts, repo)
    info: dict[str, Any] = {}
    if saved is not None:
        pinned: Pinned | None = saved.pinned
    else:
        pinned, info = _choose(opts, home, repo, mode, found)
    if pinned is None:
        report = Report(dry_run=True, warnings=list(info.get("warnings", [])))
        report.warn("stopped before planning the update; nothing changed")
        return report
    resuming = saved is not None and saved.phase == "applying"
    digest = plan.plan_hash(pinned.head, home, found, repo)
    if saved is not None and not resuming and saved.planHash != digest:
        msg = (
            f"the installs changed since the update was planned on {saved.created}; "
            "run update --restart to plan it again"
        )
        raise Refused(msg)
    if saved is not None:
        info["warnings"] = [*info.get("warnings", []), *_older_plan(saved)]
    tree = source_tree.extract(repo, pinned.head, home)
    trees = files.temp_dir("update")
    try:
        p = Plan(home, repo, mode, pinned, found, trees, tree)
        p.adopted = _adopted(p)
        return _run(opts, p, saved, digest, info)
    finally:
        shutil.rmtree(trees, ignore_errors=True)  # daily-dev's own temporary trees, rebuilt on every run


def install_key(ctx: Context) -> str:
    return f"{ctx.edition.name}:{ctx.target.record.stem}"


def _adopted(p: Plan) -> dict[str, Release]:
    """The committed Repository installs a teammate's update moved to a newer release than this machine records."""
    found = releases.releases(p.repo, p.pinned.remote, p.pinned.branch)
    ws = Workspace(p.home, dry_run=True)
    out = {}
    for ctx in p.contexts(ws, {}):
        newer = missing.updated_elsewhere(dataclasses.replace(ctx, answers=recorded.answers(ctx)), found)
        if newer is not None:
            out[install_key(ctx)] = newer
    return out


def _adopt(a: apply.Apply, ctx: Context, release: Release) -> None:
    """Record the release the committed files hold as the install's ``ref``, writing no file of the install."""
    key = f"{install_key(ctx)}:adopt"
    if a.done(key):
        return
    at = dataclasses.replace(ctx, source_root=source_tree.extract(a.repo, release.commit, a.ws.home))
    a.ws.record(ctx.target.record, record.complete(at, release.commit))
    a.mark(key)


def _run(opts: Options, p: Plan, saved: state.RunState | None, digest: str, info: dict[str, Any]) -> Report:
    home, repo, pinned = p.home, p.repo, p.pinned
    config = home / ".daily-dev" / "config.json"
    resuming = saved is not None and saved.phase == "applying"
    follow = p.follow
    ws0 = Workspace(home, dry_run=True)
    cli = plan.cli_change(repo, pinned.head, self_install.recorded(ws0, config))
    # A CLI installed from a release without a self-update to record it: its own version decides.
    by_version = self_install.by_version(ws0, config, pinned.tag) if cli["changed"] else None
    if by_version == 0:
        cli["changed"] = False
    built = self_install.built_from(ws0, repo, config, sorted(source_tree.referenced(home)))
    cli["older"] = cli["changed"] and (by_version == 1 or self_install.backwards(repo, pinned.head, built))
    rollback = any(p.rolls_back(ctx) for ctx in p.contexts(ws0, {}))
    if rollback and cli["changed"]:
        cli["older"] = True  # a rollback moves the installs only; the CLI stays as it is
    p.cli_offered = cli["changed"] and not cli["older"]
    # The resolver user copy is shared; it moves only when neither an install nor the CLI is past the pin.
    p.resolver_kept = cli["older"] or rollback or any(p.ahead(ctx) for ctx in p.contexts(ws0, {}))
    if rollback:
        info["warnings"] = [
            *info.get("warnings", []),
            "the CLI itself and the resolver stay as they are; only the installs move back",
        ]
    self_updated = saved is not None and "selfUpdate" in saved.completed
    dirty = gitops.status(repo)
    moves = follow and pinned.link is not None and gitops.head(repo) != pinned.link

    def build(answers: dict[str, Answer]) -> list[Question]:
        ws = Workspace(home, dry_run=True)
        asked = [drop_question(t) for t in p.found.gone]
        if p.outstanding(p.cli_offered):
            asked.append(PROCEED)
        if p.cli_offered and not (opts.continue_ or self_updated):
            asked.append(SELF_UPDATE)
        if moves and dirty and not (saved is not None and "clone" in saved.completed):
            asked.append(CLONE_DIRTY)
        for ctx in p.contexts(ws, answers):
            if p.skipped(ctx):
                continue
            if p.ahead(ctx):
                asked += plan.migrate(ctx, p.own_head(ctx)).questions
                continue
            asked += plan.migrate(ctx, p.head_for(ctx)).questions
            full = dataclasses.replace(ctx, answers={**recorded.answers(ctx), **answers})
            if "sl" in ctx.edition.settings and full.answer("autoMode") is None:
                asked.append(questions.auto_mode(ctx))
            if p.additions_changed(ctx):
                asked += questions.replace_sections(full, p.additions(ctx), keep_on_yes=True)
            if p.copies(ctx) and p.ref_of(ctx) != p.head_for(ctx):
                asked += [q for e in p.entries(ctx) if (q := e.question(ctx)) is not None]
        return list({q.id: q for q in asked}.values())

    known: dict[str, Answer] = dict(saved.answers) if resuming and saved else {}
    if opts.allow_self_update and p.cli_offered:
        known.setdefault("selfUpdate", "install")
    try:
        answers = opts.answers.resolve_all(build, known)
    except InputNeeded as needed:
        if saved is None and not opts.dry_run:
            state.save(home, state.RunState.new(pinned, digest))
        # The plan as far as the answers given reach, so whoever answers sees what the questions decide.
        partial = _plan_report(opts, p, needed.answered, digest, saved, cli, dirty, info)
        needed.data = partial.data
        needed.problems = partial.problems
        needed.warnings.extend(w for w in partial.warnings if w not in needed.warnings)
        raise

    report = _plan_report(opts, p, answers, digest, saved, cli, dirty, info)
    proceed = answers.get("proceed")
    if opts.dry_run or proceed is None and not resuming:
        return report
    if not resuming and (proceed == "stop" or answers.get("cloneDirty") == "stop"):
        report.warn("stopped before applying the update; nothing changed")
        if not opts.dry_run:
            state.clear(home)
        return report
    return _apply(opts, p, answers, saved or state.RunState.new(pinned, digest), report)


def _plan_report(
    opts: Options,
    p: Plan,
    answers: dict[str, Answer],
    digest: str,
    saved: state.RunState | None,
    cli: dict[str, Any],
    dirty: list[str],
    info: dict[str, Any],
) -> Report:
    ws = Workspace(p.home, dry_run=True)
    report = Report(changes=ws.changes, warnings=ws.warnings, dry_run=True)
    ws.warnings.extend(p.found.warnings)
    ws.warnings.extend(w for w in info.get("warnings", []) if w not in ws.warnings)
    if dirty:
        ws.warnings.append(f"{p.repo} has local changes: {', '.join(line[3:] for line in dirty[:5])}")
    targets = [_target(ctx, p, report) for ctx in p.contexts(ws, answers)]
    for t in p.found.gone:
        targets.append({**t.to_json(), "status": "gone", "dropRecord": answers.get(f"dropRecord.{t.record.stem}")})
    ws.warnings.extend(w for w in opts.answers.warnings if w not in ws.warnings)
    report.data = {
        "run": {
            "remote": p.pinned.remote,
            "branch": p.pinned.branch,
            "head": p.pinned.head,
            "tag": p.pinned.tag,
            "to": p.pinned.to,
            "branchHead": p.pinned.branch_head,
            "planHash": digest,
            "resumed": saved is not None,
        },
        "release": {"tag": p.pinned.tag, **{k: v for k, v in info.items() if k != "warnings"}},
        "clone": {"path": str(p.repo), "dirty": dirty},
        "cli": cli,
        "targets": targets,
    }
    report.data["notes"] = _notes(report.data)
    return report


def _target(ctx: Context, p: Plan, report: Report) -> dict[str, Any]:
    out = _target_plan(ctx, p, report)
    adopted = p.adopted.get(install_key(ctx))
    out["adopted"] = adopted.tag if adopted is not None else None
    if adopted is not None:
        ctx.ws.warnings.append(
            f"{_label(ctx.target)}: updated elsewhere; its committed files are {adopted.tag}, which the update "
            "records as its ref without rewriting them"
        )
    return out


def _target_plan(ctx: Context, p: Plan, report: Report) -> dict[str, Any]:
    head = p.head_for(ctx)
    last = p.ref_of(ctx)
    if p.skipped(ctx):
        report.problem("clone-blocked", f"{_label(ctx.target)}: {p.blocked}; then run update again")
        version = plan.recorded_version(ctx)
        return {
            **ctx.target.to_json(),
            "ref": last,
            "configVersion": {"from": version, "to": version},
            "migrations": [],
            "changelog": None,
            "matrix": [],
            "status": "blocked",
            "pendingMerges": {},
        }
    if p.ahead(ctx):
        migrated = plan.migrate(ctx, p.own_head(ctx))
        past = f"the latest release {p.pinned.tag}" if p.pinned.tag else f"{p.pinned.head[:12]}, the commit pinned"
        ctx.ws.warnings.append(
            f"{_label(ctx.target)}: at {str(last)[:12]}, ahead of {past}, so it keeps its files and ref until a "
            "newer release; only its record migrations run"
        )
        if migrated.blocked:
            report.problem("migration-blocked", f"{_label(ctx.target)}: {migrated.blocked}")
        return {
            **ctx.target.to_json(),
            "ref": last,
            "configVersion": {"from": migrated.version, "to": max(migrated.version, ctx.edition.config_version)},
            "migrations": migrated.steps,
            "changelog": None,
            "matrix": [],
            "status": "blocked" if migrated.blocked else "ahead",
            "pendingMerges": {},
        }
    migrated = plan.migrate(ctx, head)
    out: dict[str, Any] = {
        **ctx.target.to_json(),
        "ref": last,
        "configVersion": {"from": migrated.version, "to": max(migrated.version, ctx.edition.config_version)},
        "migrations": migrated.steps,
        "changelog": None,
        "matrix": [],
    }
    current = last == head and migrated.version >= ctx.edition.config_version
    out["status"] = "blocked" if migrated.blocked else "current" if current else "outdated"
    if migrated.blocked:
        report.problem("migration-blocked", f"{_label(ctx.target)}: {migrated.blocked}")
    ctx.ws.warnings.extend(f"{_label(ctx.target)}: {note}" for note in migrated.notes)
    old_ref = last if last is not None and gitops.has_commit(ctx.clone, last) else None
    if last is not None and old_ref is None:
        ctx.ws.warnings.append(
            f"{_label(ctx.target)}: the clone does not have {last}, the commit the install is at, "
            "so each installed skill counts as a collision"
        )
    if old_ref is not None and old_ref != head:
        log = changelog.build(ctx.clone, ctx.edition.source, old_ref, head)
        # An excluded skill is left out of every update, so its upstream changes are not this install's.
        skip = set(record.excluded(ctx))
        log["skills"] = [s for s in log["skills"] if s["name"] not in skip and s.get("from") not in skip]
        out["changelog"] = log
    if not current and p.copies(ctx):
        out["matrix"] = [
            {**e.to_json(), "choice": ctx.answers.get(f"{ctx.prefix}.skill.{e.name}")} for e in p.entries(ctx)
        ]
    pending = plan.recorded(ctx, "pendingMerges")
    out["pendingMerges"] = pending if isinstance(pending, dict) else {}
    return out


def _apply(opts: Options, p: Plan, answers: dict[str, Answer], run_state: state.RunState, report: Report) -> Report:
    home, config = p.home, p.home / ".daily-dev" / "config.json"
    run_state.phase, run_state.answers = "applying", answers
    state.save(home, run_state)
    ws = Workspace(home)
    out = Report(changes=ws.changes, warnings=ws.warnings, data=report.data, problems=list(report.problems))
    ws.warnings.extend(w for w in [*run_state.warnings, *report.warnings] if w not in ws.warnings)
    a = apply.Apply(
        ws, p.repo, p.pinned, answers, run_state, p.trees, p.tree, p.follow, p.cli_offered, continuing=opts.continue_
    )
    if not a.done("clone"):
        apply.bring_clone(a)
        a.mark("clone")
    if not a.done("selfUpdate"):
        apply.self_update(a, config)
    if not a.done("resolver"):
        user = home / ".daily-dev" / "bin" / "dd-config"
        if p.resolver_kept and user.is_file():
            ws.warnings.append(f"kept the resolver in {user.parent}, which is newer than the one at the pin")
        else:
            resolver_install.user_copy(ws, p.tree)
        a.mark("resolver")
    if any(t.scope is Scope.user for t in p.found.live) and not a.done("userIgnore"):
        gitignore.user_scope(ws)
        a.mark("userIgnore")
    for t in p.found.gone:
        key = f"drop:{t.record.stem}:{t.edition.name}"
        if answers.get(f"dropRecord.{t.record.stem}") == "drop" and not a.done(key):
            apply.drop(Context(ws, t, p.repo, {}, p.mode, plan.prefix(t)))
            a.mark(key)
    for ctx in p.contexts(ws, answers):
        key = f"{ctx.edition.name}:{ctx.target.record.stem}"
        if p.skipped(ctx):
            continue
        adopted = p.adopted.get(install_key(ctx))
        if adopted is not None:
            _adopt(a, ctx, adopted)
        if p.ahead(ctx):
            apply.migrate_only(a, ctx, key, p.own_head(ctx))
            continue
        additions = p.additions_changed(ctx)
        apply.install_steps(a, ctx, key, additions, p.head_for(ctx))
    roots = {t.root for t in p.found.live if t.root is not None}
    merges = _pending(ws, p.found, p.repo, p.mode)
    out.data = {**report.data, "commit": commit_list(ws, roots), "waiting": run_state.waiting, "merges": merges}
    if merges:
        ws.warnings.append(
            f"{len(merges)} merge{'s' if len(merges) != 1 else ''} wait in ~/.daily-dev/merges: review each result "
            "folder (or let /dd-update-daily-dev do it), then run daily-dev update --finish-merges"
        )
    notes = list(report.data.get("notes", []))
    if out.data["commit"]:
        notes.append("Commit these tracked files yourself: " + ", ".join(out.data["commit"]))
    notes.append("Start a new session to load the updated skills.")
    out.data["notes"] = notes
    state.clear(home)
    # Under the write lock: the trees of commits no record names any more, such as one a migration read from.
    source_tree.prune(home, keep={p.pinned.head, p.pinned.branch_head})
    return out


def _pending(ws: Workspace, found: plan.Targets, repo: Path, mode: str) -> list[dict[str, Any]]:
    """Every prepared merge that waits, with its manifest."""
    out = []
    for t in found.live:
        ctx = Context(ws, t, repo, {}, mode, plan.prefix(t))
        pending = plan.recorded(ctx, "pendingMerges")
        for name, entry in (pending if isinstance(pending, dict) else {}).items():
            folder = Path(str(entry.get("folder"))) if isinstance(entry, dict) else None
            manifest = merge.load(folder) if folder is not None and (folder / "manifest.json").is_file() else {}
            out.append({"install": t.to_json(), "skill": name, "folder": str(folder), **manifest})
    return out


def _plain_name(value: object) -> bool:
    return isinstance(value, str) and value not in ("", ".", "..") and "/" not in value and "\\" not in value


def finish_report(home: Path, *, dry_run: bool = False) -> Report:
    """Install the result of every prepared merge, once each one is ready.

    The record names the skill and, for a rename, its old name; the folders replaced come from those names, never
    from the manifest, which the user and the update skill edit. A merge whose folder is gone was abandoned and is
    forgotten. ``ref`` moves to the merge's head once no merge of the install is left, never backwards, and
    ``installed`` is rewritten with it.
    """
    config = home / ".daily-dev" / "config.json"
    repo = clone.path(home)
    ws = Workspace(home, dry_run=dry_run)
    report = Report(changes=ws.changes, warnings=ws.warnings, dry_run=dry_run)
    mode = str((ws.read_json(config) or {}).get("repoMode") or "clone")
    work, found_problems = [], []
    live = plan.targets(home).live
    for t in live:
        t.check_config_home()
    for t in live:
        ctx = Context(ws, t, repo, {}, mode, plan.prefix(t))
        pending = plan.recorded(ctx, "pendingMerges")
        for name, entry in (pending if isinstance(pending, dict) else {}).items():
            entry = entry if isinstance(entry, dict) else {}
            folder, old = Path(str(entry.get("folder"))), entry.get("from")
            if not _plain_name(name) or (old is not None and not _plain_name(old)) or not merge.inside(home, folder):
                found_problems.append(f"the pending merge of {name!r} in {t.record} is not one daily-dev prepared")
                continue
            if not (folder / "manifest.json").is_file():
                ws.warnings.append(f"the merge folder of {name} is gone, so that merge was dropped: {folder}")
                merge.forget(ctx, name)
                ws.apply()
                continue
            manifest = merge.load(folder)
            found_problems += merge.problems(folder, manifest)
            gone = t.skills / old if isinstance(old, str) else None
            if not matrix.same_tree(folder / "ours", gone or t.skills / name):
                found_problems.append(
                    f"{gone or t.skills / name} changed since its merge was prepared; run daily-dev update to "
                    "prepare it again from the copy installed now"
                )
            work.append((ctx, name, folder, t.skills / name, gone, entry.get("head")))
    if found_problems:
        msg = "the merges are not ready to install:\n" + "\n".join(f"  {p}" for p in found_problems)
        raise Refused(msg)
    if not work:
        report.warn("no merge waits to be finished")
        return report
    for ctx, name, folder, dest, gone, head in work:
        root = ctx.root_for(dest)
        for old_folder in (gone, dest):
            if old_folder is not None and (old_folder.exists() or old_folder.is_symlink()):
                ws.remove(old_folder, root=root)
                ws.change(old_folder, "", Action.removed)
        ws.apply()
        copy_tree(ws, folder / "result", dest, root=root)
        ws.change(dest, "", Action.changed)
        ws.apply()
        rest = {k: v for k, v in (plan.recorded(ctx, "pendingMerges") or {}).items() if k != name}
        edits = [ctx.edit(("pendingMerges",), rest or REMOVE)]
        last = plan.recorded_ref(ctx)
        newer = isinstance(head, str) and (last is None or gitops.is_ancestor(repo, last, head))
        if not rest and newer:
            edits += record.complete(_at(ctx, str(head)), str(head))
        else:
            edits.append(ctx.edit(("installed",), record.installed(_at(ctx, last))))
        ws.record(ctx.target.record, edits)
        ws.remove(folder)  # the merge is done; its folder goes to the trash
        ws.apply()
    report.data = {"finished": [str(dest) for _, _, _, dest, _, _ in work]}
    return report


def _at(ctx: Context, ref: str | None) -> Context:
    """The install reading its source from the source tree of ``ref``, or the clone for a commit it lacks."""
    if ref is None or not gitops.has_commit(ctx.clone, ref):
        return ctx
    return dataclasses.replace(ctx, source_root=source_tree.extract(ctx.clone, ref, ctx.home))


def _notes(data: dict[str, Any]) -> list[str]:
    run_ = data["run"]
    tag = f" ({run_['tag']})" if run_.get("tag") else ""
    lines = [f"Update to {run_['head'][:12]}{tag} from {run_['remote']}/{run_['branch']}:"]
    newer = (data.get("release") or {}).get("newer")
    if newer:
        lines.append(f"  {newer['tag']} starts a new major; crossMajor: {data['release'].get('crossMajor')}")
        lines += [f"    {line}" for section in newer["changelog"] for line in section.splitlines()]
    for t in data["targets"]:
        where = "User scope" if t["root"] is None else f"Repository scope in {t['root']}"
        lines.append(f"  {t['edition']}, {where}: {t['status']}")
        pending = [f"{m['version']} {m['title']}" for m in t.get("migrations", []) if m["status"] == "run"]
        if pending:
            lines.append(f"    migrations: {'; '.join(pending)}")
        log = t.get("changelog")
        if log:
            for entry in log["skills"]:
                moved = f" (from {entry['from']})" if "from" in entry else ""
                lines.append(f"    {entry['status']}: {entry['name']}{moved}")
            if log["additions"]:
                lines.append(f"    instruction additions {log['additions']['status']}")
        waiting = [s["name"] for s in t.get("matrix", []) if s["action"] == "pending" and not s.get("choice")]
        if waiting:
            lines.append(f"    waiting for a choice ({WAITING}): {', '.join(waiting)}")
        for name, entry in (t.get("pendingMerges") or {}).items():
            lines.append(f"    merge waiting to be finished: {name} in {entry.get('folder')}")
    if data["cli"].get("older"):
        lines.append("  daily-dev itself was built from a later commit than this one, so it stays as it is")
    elif data["cli"]["changed"]:
        lines.append("  daily-dev itself changed at this head")
    return lines


def execute(opts: Options, home: Path | None = None) -> Report:
    home = home or Path.home()
    lock = nullcontext() if opts.dry_run else write_lock(home)
    with lock:
        try:
            if opts.finish_merges:
                return finish_report(home, dry_run=opts.dry_run)
            return update_report(opts, home)
        except apply.Reexec:
            pass
        except (StepFailed, gitops.GitError, ResolverError, OSError) as error:
            report = Report(dry_run=opts.dry_run)
            report.problem("step-failed", f"{error}; run update again to resume")
            return report
    try:
        apply.reexec(opts.as_json)  # outside the lock, which the new process takes again
    except StepFailed as error:
        report = Report(dry_run=opts.dry_run)
        report.problem("step-failed", str(error))
        return report
    except OSError as error:
        report = Report(dry_run=opts.dry_run)
        report.problem(
            "step-failed", f"starting the reinstalled daily-dev failed: {error}; run daily-dev update --continue"
        )
        return report
    msg = "unreachable: the reinstalled daily-dev replaces this process"
    raise AssertionError(msg)


def update(
    yes: Yes = False,
    answers: AnswersOption = None,
    confirm_user_answers: ConfirmUserAnswers = False,
    restart: Restart = False,
    continue_: Continue = False,
    allow_self_update: AllowSelfUpdate = False,
    finish_merges: FinishMerges = False,
    to: To = None,
    json: Json = False,
    dry_run: DryRun = False,
) -> None:
    """Update every Daily-Dev install to the latest release: migrations, skills, settings, hooks, and the CLI."""

    def operation() -> Report:
        ref = validate.ref(to, Path.cwd()) if to is not None else None
        given = Answers(answers, yes=yes, confirm_user_answers=confirm_user_answers, json_output=json)
        return execute(Options(given, dry_run, restart, continue_, allow_self_update, json, finish_merges, ref))

    run(operation, as_json=json, dry_run=dry_run)
