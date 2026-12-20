"""``daily-dev repair``: fix what ``daily-dev doctor`` finds, as far as that is safe.

Fixes that only put back what install writes run without asking; fixes that untrack, trash, or unset something
ask first, a question only the user may answer. What only the user can do, and what ``daily-dev update`` does, is
reported. Every question is asked before anything is written, and doctor runs again afterwards.
"""

from contextlib import nullcontext
from pathlib import Path

from daily_dev.commands.doctor import All, fill
from daily_dev.core import gitops
from daily_dev.core.answers import Answers
from daily_dev.core.lock import write_lock
from daily_dev.core.resolver import ResolverError
from daily_dev.core.result import Refused, Report, run
from daily_dev.core.target import ConfigHomeMismatch
from daily_dev.doctor.checks import Doctor, Finding, Fix
from daily_dev.ops.base import StepFailed, Workspace
from daily_dev.options import Answers as AnswersOption
from daily_dev.options import ConfirmUserAnswers, DryRun, Json, Yes


def repair_report(
    answers: Answers, *, every: bool, dry_run: bool, as_json: bool, home: Path | None = None, cwd: Path | None = None
) -> Report:
    home, cwd = home or Path.home(), cwd or Path.cwd()
    # Held from the checks on, so no update changes what a consent answer was about before it is applied.
    with nullcontext() if dry_run else write_lock(home):
        doc = Doctor(home, cwd, every=every)
        found = doc.run()
        # An install made for another config home: repairing it would write where the harness does not read.
        if mismatched := [f.message for f in found if f.id == "install.configHome" and f.severity == "problem"]:
            raise ConfigHomeMismatch("; ".join(mismatched))
        consent = [f for f in found if f.fix is Fix.consent and f.question is not None]
        chosen = answers.resolve([f.question for f in consent if f.question is not None])
        ws = Workspace(home, dry_run=dry_run)
        report = Report(changes=ws.changes, warnings=ws.warnings, dry_run=dry_run)
        report.warn(*answers.warnings)
        todo = [f for f in found if f.fix is Fix.auto] + [
            f for f in consent if f.question is not None and chosen.get(f.question.id) == "fix"
        ]
        fixed: list[Finding] = []
        for finding in todo:
            if finding.repair is None:
                continue
            try:
                finding.repair(ws)
                ws.apply()
            except (StepFailed, Refused, ResolverError, gitops.GitError, OSError, ValueError) as error:
                report.problem("repair-failed", f"{finding.id}: {error}")
                continue
            fixed.append(finding)
    if dry_run:
        fill(report, [f for f in found if f not in fixed], doc, as_json=as_json)
    else:
        after = Doctor(home, cwd, every=every)
        fill(report, after.run(), after, as_json=as_json)
    report.data["fixed"] = [f.to_json() for f in fixed]
    if not as_json and fixed:
        verb = "Would fix" if dry_run else "Fixed"
        report.data["notes"].insert(0, f"{verb} {len(fixed)} finding{'s' if len(fixed) != 1 else ''}; what is left:")
    return report


def repair(
    every: All = False,
    yes: Yes = False,
    answers: AnswersOption = None,
    confirm_user_answers: ConfirmUserAnswers = False,
    json: Json = False,
    dry_run: DryRun = False,
) -> None:
    """Fix the problems doctor finds: put back what install writes, and ask before untracking or trashing."""

    def operation() -> Report:
        given = Answers(answers, yes=yes, confirm_user_answers=confirm_user_answers, json_output=json)
        return repair_report(given, every=every, dry_run=dry_run, as_json=json)

    run(operation, as_json=json, dry_run=dry_run)
