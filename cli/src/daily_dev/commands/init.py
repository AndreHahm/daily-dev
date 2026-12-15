"""``daily-dev init``: prepare one repository's settings, as ``/dd-config init`` does."""

from pathlib import Path

from daily_dev.core import gitops
from daily_dev.core.lock import write_lock
from daily_dev.core.result import Exit, Report, run
from daily_dev.core.target import NotARepository
from daily_dev.ops import resolver_install
from daily_dev.ops.base import StepFailed, Workspace
from daily_dev.options import DryRun, Json, Root


def init_report(root: Path | None, *, dry_run: bool, home: Path | None = None) -> Report:
    home = home or Path.home()
    start = root or Path.cwd()
    top = gitops.toplevel(start)
    if top is None:
        msg = f"not a git repository: {start}; init prepares a repository's settings"
        raise NotARepository(msg)
    ws = Workspace(home, dry_run=dry_run)
    report = Report(changes=ws.changes, warnings=ws.warnings, dry_run=dry_run)
    try:
        if dry_run:
            resolver_install.init(ws, top)
        else:
            with write_lock(home):
                resolver_install.init(ws, top)
                ws.apply()
    except (StepFailed, gitops.GitError) as error:
        report.exit = Exit.problems
        report.problem("step-failed", str(error))
        return report
    if not dry_run:
        for problem in resolver_install.ignore_problems(top):
            report.problem("not-ignored", problem)
    report.data = {
        "root": str(top),
        "notes": [
            (
                "Team settings go in .daily-dev.json at the repository root, which you commit; personal ones in "
                ".daily-dev/config.local.json. .daily-dev/config.example.json lists every key."
            )
        ],
    }
    return report


def init(root: Root = None, json: Json = False, dry_run: DryRun = False) -> None:
    """Prepare a repository's settings: the resolver's project copy and the example settings file."""
    run(lambda: init_report(root, dry_run=dry_run), as_json=json, dry_run=dry_run)
