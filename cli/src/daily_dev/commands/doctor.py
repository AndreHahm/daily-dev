"""``daily-dev doctor``: check every installed edition, as ``/dd-check-daily-dev`` does, and change nothing."""

from pathlib import Path
from typing import Annotated

import typer

from daily_dev.core.result import Exit, Report, run
from daily_dev.doctor.checks import PROBLEM, Doctor, Finding, Fix
from daily_dev.options import Json

All = Annotated[bool, typer.Option("--all", help="Check every recorded install, not only the ones that apply here.")]
Online = Annotated[
    bool,
    typer.Option("--online", help="Fetch the release tags from the upstream remote first, to report a newer release."),
]

FIX_TEXT = {
    Fix.auto: "repair fixes it",
    Fix.consent: "repair asks first",
    Fix.user: "needs you",
    Fix.update: "daily-dev update",
    Fix.none: "",
}


def lines(findings: list[Finding]) -> list[str]:
    """The text report: problems first, then notes, each with its install and who fixes it."""
    ordered = sorted(findings, key=lambda f: f.severity != PROBLEM)
    out = []
    for finding in ordered:
        where = f"{finding.install}: " if finding.install else ""
        fix = f" [{FIX_TEXT[finding.fix]}]" if FIX_TEXT[finding.fix] else ""
        out.append(f"{finding.severity} {finding.id}{fix}: {where}{finding.message}")
    problems = sum(f.severity == PROBLEM for f in findings)
    notes = len(findings) - problems
    out.append(f"{problems} problem{'s' if problems != 1 else ''}, {notes} note{'s' if notes != 1 else ''}.")
    return out


def fill(report: Report, findings: list[Finding], doctor: Doctor, *, as_json: bool) -> None:
    report.data["installs"] = [t.to_json() for t in doctor.checked]
    report.data["findings"] = [f.to_json() for f in findings]
    if not as_json:
        report.data["notes"] = lines(findings)
    if any(f.severity == PROBLEM for f in findings):
        report.exit = Exit.problems


def doctor_report(
    *, every: bool, as_json: bool, online: bool = False, home: Path | None = None, cwd: Path | None = None
) -> Report:
    doc = Doctor(home or Path.home(), cwd or Path.cwd(), every=every, online=online)
    report = Report()
    fill(report, doc.run(), doc, as_json=as_json)
    return report


def doctor(every: All = False, online: Online = False, json: Json = False) -> None:
    """Check Daily-Dev's installs here and report every problem; exit 1 when there is one."""
    run(lambda: doctor_report(every=every, as_json=json, online=online), as_json=json)
