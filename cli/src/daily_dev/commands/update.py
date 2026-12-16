"""``daily-dev update``: plan an update of every install from the pinned head of the Daily-Dev remote.

The plan pass fetches, pins the commit, and works out, for every install, the migrations it runs, the changelog,
and every question, all at once. It writes nothing to any install. A plan pass that stops for answers leaves the
run state, so the run that brings the answers plans from the same commit; applying the plan comes later.
"""

import dataclasses
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from daily_dev.core import gitops
from daily_dev.core.answers import Answer, Answers, Option, Question
from daily_dev.core.lock import write_lock
from daily_dev.core.result import InputNeeded, Refused, Report, run
from daily_dev.core.target import InstallTarget
from daily_dev.ops import clone, self_install
from daily_dev.ops.base import Context, Workspace
from daily_dev.options import Answers as AnswersOption
from daily_dev.options import ConfirmUserAnswers, DryRun, Json, Restart, Yes
from daily_dev.update import changelog, plan, state
from daily_dev.update.source import Pinned, pin

O = Option
PLAN_ONLY = (
    "daily-dev update plans the update but does not apply it yet; run /dd-update-daily-dev to apply it until a "
    "later daily-dev does"
)


@dataclasses.dataclass
class Options:
    answers: Answers
    dry_run: bool
    restart: bool = False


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
    """The pinned head: the run state's, which a run that brings answers keeps, or a fresh fetch."""
    if opts.restart and not opts.dry_run:
        state.clear(home)
    saved = None if opts.restart else state.load(home)
    if saved is None:
        return pin(repo, mode), None
    if not gitops.has_commit(repo, saved.head):
        msg = f"the update planned on {saved.created} pinned {saved.head}, which {repo} no longer has; run update --restart"
        raise Refused(msg)
    return saved.pinned, saved


def _contexts(ws: Workspace, found: plan.Targets, repo: Path, answers: dict[str, Answer], mode: str) -> list[Context]:
    return [Context(ws, t, repo, answers, mode) for t in found.live]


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
    digest = plan.plan_hash(pinned.head, home, found, repo)
    if saved is not None and saved.planHash != digest:
        msg = (
            f"the installs changed since the update was planned on {saved.created}; "
            "run update --restart to plan it again"
        )
        raise Refused(msg)

    def build(answers: dict[str, Answer]) -> list[Question]:
        ws = Workspace(home, dry_run=True)
        asked = [drop_question(t) for t in found.gone]
        for ctx in _contexts(ws, found, repo, answers, mode):
            asked += plan.migrate(ctx, pinned.head).questions
        return list({q.id: q for q in asked}.values())

    try:
        answers = opts.answers.resolve_all(build)
    except InputNeeded:
        if saved is None and not opts.dry_run:
            state.save(home, state.RunState.new(pinned, digest))
        raise

    ws = Workspace(home, dry_run=True)
    report = Report(changes=ws.changes, warnings=ws.warnings, dry_run=True)
    ws.warnings.extend(found.warnings)
    dirty = gitops.status(repo)
    if dirty:
        ws.warnings.append(f"{repo} has local changes, which the update's pull may stop at; commit or stash them")
    targets: list[dict[str, Any]] = []
    for ctx in _contexts(ws, found, repo, answers, mode):
        targets.append(_target(ctx, pinned, report))
    for t in found.gone:
        targets.append({**t.to_json(), "status": "gone", "dropRecord": answers.get(f"dropRecord.{t.record.stem}")})
    ws.warnings.extend(w for w in opts.answers.warnings if w not in ws.warnings)
    built = self_install.recorded(ws, config)
    report.data = {
        "run": {
            "remote": pinned.remote,
            "branch": pinned.branch,
            "head": pinned.head,
            "planHash": digest,
            "resumed": saved is not None,
        },
        "clone": {"path": str(repo), "dirty": dirty},
        "cli": plan.cli_change(repo, pinned.head, built),
        "targets": targets,
    }
    report.data["notes"] = _notes(report.data)
    ws.warnings.append(PLAN_ONLY)
    if saved is not None and not opts.dry_run:
        state.clear(home)  # nothing is left to apply in this version, so the run is complete
    return report


def _target(ctx: Context, pinned: Pinned, report: Report) -> dict[str, Any]:
    migrated = plan.migrate(ctx, pinned.head)
    last = plan.recorded(ctx, "lastUpdateHead")
    out: dict[str, Any] = {
        **ctx.target.to_json(),
        "lastUpdateHead": last,
        "configVersion": {"from": migrated.version, "to": max(migrated.version, ctx.edition.config_version)},
        "migrations": migrated.steps,
        "changelog": None,
    }
    current = last == pinned.head and migrated.version >= ctx.edition.config_version
    out["status"] = "blocked" if migrated.blocked else "current" if current else "outdated"
    if migrated.blocked:
        report.problem("migration-blocked", f"{_label(ctx.target)}: {migrated.blocked}")
    ctx.ws.warnings.extend(f"{_label(ctx.target)}: {note}" for note in migrated.notes)
    if isinstance(last, str) and last != pinned.head:
        if gitops.has_commit(ctx.clone, last):
            out["changelog"] = changelog.build(ctx.clone, ctx.edition.source, last, pinned.head)
        else:
            ctx.ws.warnings.append(
                f"{_label(ctx.target)}: the clone does not have {last}, the commit it was last updated to, "
                "so the update compares the installed skills with the head alone"
            )
    return out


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
    if data["cli"]["changed"]:
        lines.append("  daily-dev itself changed at this head")
    return lines


def execute(opts: Options, home: Path | None = None) -> Report:
    home = home or Path.home()
    lock = nullcontext() if opts.dry_run else write_lock(home)
    with lock:
        try:
            return update_report(opts, home)
        except (gitops.GitError, OSError) as error:
            report = Report(dry_run=True)
            report.problem("step-failed", f"{error}; run update again")
            return report


def update(
    yes: Yes = False,
    answers: AnswersOption = None,
    confirm_user_answers: ConfirmUserAnswers = False,
    restart: Restart = False,
    json: Json = False,
    dry_run: DryRun = False,
) -> None:
    """Plan an update of every Daily-Dev install: migrations, changelog, and questions."""

    def operation() -> Report:
        given = Answers(answers, yes=yes, confirm_user_answers=confirm_user_answers, json_output=json)
        return execute(Options(given, dry_run, restart))

    run(operation, as_json=json, dry_run=dry_run)
