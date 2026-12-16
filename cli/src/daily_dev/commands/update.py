"""``daily-dev update``: update the clone, the CLI itself, and every install, from one pinned commit.

The plan pass fetches, pins the commit, and works out every install's migrations, audit matrix, changelog, and
questions, all at once, writing nothing to any install. A run that stops for answers leaves the run state, so
the run that brings them plans from the same commit. The apply pass then brings the clone to that commit,
reinstalls the CLI when the user agrees and hands over to it, and updates each install step by step; an
interrupted run resumes where it stopped.
"""

import dataclasses
import shutil
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from daily_dev.core import files, gitops, source_tree
from daily_dev.core.answers import Answer, Answers, Option, Question
from daily_dev.core.editions import Scope
from daily_dev.core.lock import write_lock
from daily_dev.core.records import REMOVE
from daily_dev.core.resolver import ResolverError
from daily_dev.core.result import Action, InputNeeded, Refused, Report, run
from daily_dev.core.target import InstallTarget
from daily_dev.ops import clone, gitignore, questions, record, resolver_install, self_install
from daily_dev.ops.base import Context, StepFailed, Workspace, commit_list, copy_tree
from daily_dev.options import AllowSelfUpdate, ConfirmUserAnswers, Continue, DryRun, FinishMerges, Json, Restart, Yes
from daily_dev.options import Answers as AnswersOption
from daily_dev.update import apply, changelog, matrix, merge, plan, recorded, state
from daily_dev.update.source import Pinned, pin

O = Option
PROCEED = Question("proceed", "Apply this update?", (O("update", "Update"), O("stop", "Stop")))
SELF_UPDATE = Question(
    "selfUpdate",
    "daily-dev itself changed at the new head. Reinstall it from there before updating? This runs uv.",
    (
        O("install", "Reinstall it", "The new daily-dev then runs the update, with its own migrations"),
        O("skip", "Skip"),
    ),
    user_only=True,
    yes="skip",
)
CLONE_DIRTY = Question(
    "cloneDirty",
    "The Daily-Dev clone has local changes. Stash them before the update brings it to the new head?",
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


def _start(home: Path, opts: Options, repo: Path, mode: str) -> tuple[Pinned, state.RunState | None]:
    """The pinned head: the run state's, which a later run of the same update keeps, or a fresh fetch."""
    if opts.restart and not opts.dry_run:
        state.clear(home)
    saved = None if opts.restart else state.load(home)
    if opts.continue_ and (saved is None or saved.phase != "applying"):
        msg = "there is no update to continue; run daily-dev update"
        raise Refused(msg)
    if saved is None:
        return pin(repo, mode), None
    if not gitops.has_commit(repo, saved.head):
        msg = f"the update planned on {saved.created} pinned {saved.head}, which {repo} no longer has; run update --restart"
        raise Refused(msg)
    return saved.pinned, saved


@dataclasses.dataclass
class Plan:
    home: Path
    repo: Path
    mode: str
    pinned: Pinned
    found: plan.Targets
    trees: Path

    def contexts(self, ws: Workspace, answers: dict[str, Answer]) -> list[Context]:
        return [Context(ws, t, self.repo, answers, self.mode, plan.prefix(t)) for t in self.found.live]

    def additions(self, ctx: Context) -> Path:
        return self.trees / "head" / ctx.edition.source / "ADDITIONS.md"

    def additions_changed(self, ctx: Context) -> bool:
        last = plan.recorded_ref(ctx)
        if last is None or not gitops.has_commit(self.repo, last):
            return True
        return changelog.additions(self.repo, ctx.edition.source, last, self.pinned.head) is not None

    def entries(self, ctx: Context) -> list[matrix.Entry]:
        """The audit matrix of one install, from trees extracted once per run."""
        last = plan.recorded_ref(ctx)
        old_ref = last if last is not None and gitops.has_commit(ctx.clone, last) else None
        trees = self.trees / "plan" / plan.folder_name(ctx.target)
        if not trees.exists():
            matrix.extract(ctx.clone, old_ref, f"{ctx.edition.source}/skills", trees / "old")
            matrix.extract(ctx.clone, self.pinned.head, f"{ctx.edition.source}/skills", trees / "new")
        return matrix.build(ctx, old_ref, self.pinned.head, trees)

    def copies(self, ctx: Context) -> bool:
        """Whether the install copies its skills, so the matrix applies (links follow the clone)."""
        return recorded.answers(ctx).get(f"{ctx.prefix}.skillMode") != "link"

    def outstanding(self, cli_changed: bool) -> bool:
        """Whether there is anything to apply: a stale install, a gone one, or a new CLI."""
        if self.found.gone or cli_changed:
            return True
        ws = Workspace(self.home, dry_run=True)
        return any(
            plan.recorded_ref(ctx) != self.pinned.head or plan.recorded_version(ctx) < ctx.edition.config_version
            for ctx in self.contexts(ws, {})
        )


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
    pinned, saved = _start(home, opts, repo, mode)
    resuming = saved is not None and saved.phase == "applying"
    digest = plan.plan_hash(pinned.head, home, found, repo)
    if saved is not None and not resuming and saved.planHash != digest:
        msg = (
            f"the installs changed since the update was planned on {saved.created}; "
            "run update --restart to plan it again"
        )
        raise Refused(msg)
    trees = files.temp_dir("update")
    try:
        p = Plan(home, repo, mode, pinned, found, trees)
        return _run(opts, p, saved, digest)
    finally:
        shutil.rmtree(trees, ignore_errors=True)  # daily-dev's own temporary trees, rebuilt on every run


def _run(opts: Options, p: Plan, saved: state.RunState | None, digest: str) -> Report:
    home, repo, pinned = p.home, p.repo, p.pinned
    config = home / ".daily-dev" / "config.json"
    resuming = saved is not None and saved.phase == "applying"
    for edition in {t.edition for t in p.found.live}:
        matrix.extract(repo, pinned.head, edition.source, p.trees / "head")
    cli = plan.cli_change(repo, pinned.head, self_install.recorded(Workspace(home, dry_run=True), config))
    self_updated = saved is not None and "selfUpdate" in saved.completed
    dirty = gitops.status(repo)

    def build(answers: dict[str, Answer]) -> list[Question]:
        ws = Workspace(home, dry_run=True)
        asked = [drop_question(t) for t in p.found.gone]
        if p.outstanding(cli["changed"]):
            asked.append(PROCEED)
        if cli["changed"] and not (opts.continue_ or self_updated):
            asked.append(SELF_UPDATE)
        if dirty and not (saved is not None and "clone" in saved.completed):
            asked.append(CLONE_DIRTY)
        for ctx in p.contexts(ws, answers):
            asked += plan.migrate(ctx, pinned.head).questions
            full = dataclasses.replace(ctx, answers={**recorded.answers(ctx), **answers})
            if "sl" in ctx.edition.settings and full.answer("autoMode") is None:
                asked.append(questions.auto_mode(ctx))
            if p.additions_changed(ctx):
                asked += questions.replace_sections(full, p.additions(ctx), keep_on_yes=True)
            if p.copies(ctx) and plan.recorded_ref(ctx) != pinned.head:
                asked += [q for e in p.entries(ctx) if (q := e.question(ctx)) is not None]
        return list({q.id: q for q in asked}.values())

    known: dict[str, Answer] = dict(saved.answers) if resuming and saved else {}
    if opts.allow_self_update:
        known.setdefault("selfUpdate", "install")
    try:
        answers = opts.answers.resolve_all(build, known)
    except InputNeeded as needed:
        if saved is None and not opts.dry_run:
            state.save(home, state.RunState.new(pinned, digest))
        # The plan as far as the answers given reach, so whoever answers sees what the questions decide.
        partial = _plan_report(opts, p, needed.answered, digest, saved, cli, dirty)
        needed.data = partial.data
        needed.problems = partial.problems
        needed.warnings.extend(w for w in partial.warnings if w not in needed.warnings)
        raise

    report = _plan_report(opts, p, answers, digest, saved, cli, dirty)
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
) -> Report:
    ws = Workspace(p.home, dry_run=True)
    report = Report(changes=ws.changes, warnings=ws.warnings, dry_run=True)
    ws.warnings.extend(p.found.warnings)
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
            "planHash": digest,
            "resumed": saved is not None,
        },
        "clone": {"path": str(p.repo), "dirty": dirty},
        "cli": cli,
        "targets": targets,
    }
    report.data["notes"] = _notes(report.data)
    return report


def _target(ctx: Context, p: Plan, report: Report) -> dict[str, Any]:
    head = p.pinned.head
    migrated = plan.migrate(ctx, head)
    last = plan.recorded_ref(ctx)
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
        out["changelog"] = changelog.build(ctx.clone, ctx.edition.source, old_ref, head)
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
    a = apply.Apply(ws, p.repo, p.pinned, answers, run_state, p.trees, continuing=opts.continue_)
    if not a.done("clone"):
        apply.bring_clone(a)
        a.mark("clone")
    if not a.done("selfUpdate"):
        apply.self_update(a, config)
    if not a.done("resolver"):
        resolver_install.user_copy(ws, p.repo)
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
        additions = p.additions_changed(ctx)
        apply.install_steps(a, ctx, key, additions)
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
    source_tree.prune(home, keep={p.pinned.head})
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
    for t in plan.targets(home).live:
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
            edits += record.complete(ctx, str(head))
        else:
            edits.append(ctx.edit(("installed",), record.installed(ctx)))
        ws.record(ctx.target.record, edits)
        ws.remove(folder)  # the merge is done; its folder goes to the trash
        ws.apply()
    report.data = {"finished": [str(dest) for _, _, _, dest, _, _ in work]}
    return report


def _notes(data: dict[str, Any]) -> list[str]:
    run_ = data["run"]
    lines = [f"Update to {run_['head'][:12]} from {run_['remote']}/{run_['branch']}:"]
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
    if data["cli"]["changed"]:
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
    json: Json = False,
    dry_run: DryRun = False,
) -> None:
    """Update every Daily-Dev install: migrations, skills, settings, hooks, and the CLI itself."""

    def operation() -> Report:
        given = Answers(answers, yes=yes, confirm_user_answers=confirm_user_answers, json_output=json)
        return execute(Options(given, dry_run, restart, continue_, allow_self_update, json, finish_merges))

    run(operation, as_json=json, dry_run=dry_run)
