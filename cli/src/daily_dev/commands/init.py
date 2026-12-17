"""``daily-dev init``: prepare one repository's settings, as ``/dd-config init`` does.

It adds the resolver's project copy and the example settings only when they are missing, and leaves existing files
alone: refreshing them is update's job, and fixing a broken copy repair's. It creates no settings file itself; at the
end it offers the ``config set`` flow, in a terminal only.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from daily_dev.commands import config
from daily_dev.core import gitops
from daily_dev.core.answers import Answers, Option, Question
from daily_dev.core.lock import write_lock
from daily_dev.core.resolver import Resolver, ResolverError
from daily_dev.core.result import Exit, Refused, Report, UsageProblem, run
from daily_dev.core.target import NotARepository
from daily_dev.ops import resolver_install
from daily_dev.ops.base import StepFailed, Workspace
from daily_dev.options import Answers as AnswersOption
from daily_dev.options import ConfirmUserAnswers, DryRun, Json, Layer, Root, Yes

O = Option
SET_NOW = Question(
    "setSettings",
    "Set settings now?",
    (
        O("no", "No", "Set them later with daily-dev config set"),
        O("yes", "Yes", "Choose a setting, a value, and a layer"),
    ),
    user_only=True,
    yes="no",
)
LAYER = Question(
    "settingLayer",
    "Which layer should the setting go to?",
    (
        O("local", "Local", "Yours, in .daily-dev/config.local.json, which git ignores"),
        O("team", "Team", "Shared, in .daily-dev.json, which you commit"),
        O("user", "User", "Yours, for every repository, in ~/.daily-dev/config.json"),
    ),
)
COMMAND = "daily-dev config set <key> <value> --layer local|team|user"


def _keys(example: Any, prefix: str = "") -> Iterator[str]:
    """The setting keys of ``dd-config example``, without its comments."""
    if not isinstance(example, dict):
        return
    for name, value in example.items():
        if name.startswith(("//", "$")):
            continue
        if isinstance(value, dict):
            yield from _keys(value, f"{prefix}{name}.")
        else:
            yield f"{prefix}{name}"


def _offer(top: Path, home: Path, answers: Answers, report: Report, *, dry_run: bool) -> None:
    """Ask whether to set settings now and, on yes, run the ``config set`` flow; without a terminal, name it."""
    if not answers.interactive:
        report.data["notes"].append(f"To set a setting, run {COMMAND}; daily-dev config example lists every key.")
        return
    if answers.resolve([SET_NOW])[SET_NOW.id] != "yes":
        return
    out = Resolver(top, home=home, executable=config.preview_copy(Resolver(top, home=home)), cwd=top).run(["example"])
    keys = sorted(_keys(out.data)) if out.code == 0 else []
    if not keys:
        report.problem("resolver-failed", out.stderr.strip() or "dd-config example listed no setting")
        return
    key_question = Question("settingKey", "Which setting?", tuple(O(k, k) for k in keys))
    value_question = Question("settingValue", "Which value? JSON when it fits the setting's type.", (), pattern=r".+")
    chosen = answers.resolve([key_question, value_question, LAYER])
    operation = config.write(
        top,
        str(chosen[key_question.id]),
        str(chosen[value_question.id]),
        Layer(str(chosen[LAYER.id])),
        lambda: answers,
        False,
        dry_run,
    )
    try:
        written = operation()
    except (UsageProblem, Refused) as error:
        report.problem("setting-refused", str(error))
        return
    report.changes.extend(written.changes)
    report.warn(*written.warnings)
    report.problems.extend(written.problems)
    report.data["notes"].extend(written.data.get("notes", []))


def init_report(
    root: Path | None, *, dry_run: bool, home: Path | None = None, answers: Answers | None = None
) -> Report:
    home = home or Path.home()
    answers = answers or Answers()
    start = root or Path.cwd()
    top = gitops.toplevel(start)
    if top is None:
        msg = f"not a git repository: {start}; init prepares a repository's settings"
        raise NotARepository(msg)
    ws = Workspace(home, dry_run=dry_run)
    report = Report(changes=ws.changes, warnings=ws.warnings, dry_run=dry_run)
    try:
        if dry_run:
            resolver_install.init(ws, top, add_only=True)
        else:
            with write_lock(home):
                resolver_install.init(ws, top, add_only=True)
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
    try:
        _offer(top, home, answers, report, dry_run=dry_run)
    except ResolverError as error:
        report.problem("resolver-failed", str(error))
    report.warn(*answers.warnings)
    return report


def init(
    root: Root = None,
    yes: Yes = False,
    answers: AnswersOption = None,
    confirm_user_answers: ConfirmUserAnswers = False,
    json: Json = False,
    dry_run: DryRun = False,
) -> None:
    """Prepare a repository's settings: add the resolver's project copy and the example settings when missing."""

    def operation() -> Report:
        given = Answers(answers, yes=yes, confirm_user_answers=confirm_user_answers, json_output=json)
        return init_report(root, dry_run=dry_run, answers=given)

    run(operation, as_json=json, dry_run=dry_run)
