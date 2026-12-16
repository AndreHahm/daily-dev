"""What a command reports: its changes, questions, warnings, and problems, as text or as one JSON envelope."""

import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from typing import TYPE_CHECKING, Any

import typer
from rich.console import Console
from rich.markup import escape

if TYPE_CHECKING:
    from daily_dev.core.answers import Question


class Exit(IntEnum):
    ok = 0
    problems = 1  # problems found, or a step failed
    usage = 2
    refused = 3  # refused for safety, or the lock is busy
    input_needed = 4


MASK = "***"
SENSITIVE_KEY = re.compile(r"token|key|secret|password|auth|bearer|credential", re.IGNORECASE)
RESERVED = ("ok", "changes", "questions", "warnings", "problems")
# Secrets that turn up inside text: URL user info, URL query strings, and well-known token formats.
SECRET_TEXT = (
    (re.compile(r"(?<=://)[^/\s@]+@"), MASK + "@"),
    (re.compile(r"(?<=://)([^\s?#]*)\?[^\s#]*"), r"\1?" + MASK),
    (re.compile(r"\b(?:gh[pousr]_|github_pat_|sk-|xox[abprs]-|glpat-|AKIA)[A-Za-z0-9_\-]{8,}"), MASK),
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=\-]{8,}"), r"\1 " + MASK),
)


class Refused(Exception):
    """The command refuses to go on, for safety; it exits 3."""

    code = "refused"


class UsageProblem(ValueError):
    """The input is unusable: a bad option value, answers file, or name; the command exits 2."""


class InputNeeded(Exception):
    """Questions have no answer and no terminal can ask them; the command exits 4.

    ``answered`` holds the answers taken before the open questions; a command may add ``data`` and ``problems``, such
    as the plan the questions are about, for the report the exit carries.
    """

    def __init__(
        self,
        questions: Sequence["Question"],
        warnings: Sequence[str] = (),
        answered: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(", ".join(q.id for q in questions))
        self.questions = list(questions)
        self.warnings = list(warnings)
        self.answered = dict(answered or {})
        self.data: dict[str, Any] = {}
        self.problems: list[dict[str, str]] = []


def scrub(text: str) -> str:
    """``text`` with URL credentials, query strings, and token-shaped words masked."""
    for pattern, replacement in SECRET_TEXT:
        text = pattern.sub(replacement, text)
    return text


def _sensitive(part: str) -> bool:
    return part == "env" or part.endswith("headers") or bool(SENSITIVE_KEY.search(part))


def mask(value: Any, path: Sequence[str] = ()) -> Any:
    """``value`` with every value under ``env``, a ``*headers`` key, or a secret-looking key replaced.

    Other strings are scrubbed of URL credentials, query strings, and token-shaped words.
    """
    if any(_sensitive(part) for part in path):
        if isinstance(value, dict):
            return {k: MASK for k in value}
        return MASK
    if isinstance(value, dict):
        return {k: mask(v, [*path, str(k)]) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v, path) for v in value]
    return scrub(value) if isinstance(value, str) else value


class Action(StrEnum):
    added = "added"
    changed = "changed"
    removed = "removed"


@dataclass(frozen=True)
class Change:
    """One change to a file. ``value`` is set only for keys daily-dev owns, and is masked on output."""

    file: str
    key: str
    action: Action
    value: Any = None

    def to_json(self) -> dict[str, Any]:
        out: dict[str, Any] = {"file": self.file, "key": self.key, "action": str(self.action)}
        if self.value is not None:
            out["value"] = mask(self.value, self.key.split(".") if self.key else [])
        return out


@dataclass
class Report:
    changes: list[Change] = field(default_factory=list)
    questions: list["Question"] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    problems: list[dict[str, str]] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    dry_run: bool = False
    exit: Exit | None = None

    def problem(self, code: str, message: str) -> None:
        self.problems.append({"code": code, "message": message})

    def warn(self, *messages: str) -> None:
        self.warnings.extend(messages)

    @property
    def exit_code(self) -> Exit:
        if self.exit is not None:
            return self.exit
        if self.questions:
            return Exit.input_needed
        return Exit.problems if self.problems else Exit.ok

    def envelope(self) -> dict[str, Any]:
        _reserve(self.data)
        out = envelope(ok=self.exit_code == Exit.ok, problems=self.problems, **mask(self.data))
        out["changes"] = [change.to_json() for change in self.changes]
        out["questions"] = [question.to_json() for question in self.questions]
        out["warnings"] = [scrub(w) for w in self.warnings]
        if self.dry_run:
            out["dryRun"] = True
        return out


def _reserve(data: dict[str, Any]) -> None:
    clash = [key for key in RESERVED if key in data]
    if clash:
        msg = f"{', '.join(clash)} belong to the envelope itself"
        raise ValueError(msg)


def envelope(*, ok: bool, problems: list[dict[str, str]] | None = None, **data: Any) -> dict[str, Any]:
    """Return the envelope, with command-specific fields after the common ones."""
    _reserve(data)
    scrubbed = [{**p, "message": scrub(p["message"])} for p in problems or []]
    return {"ok": ok, "changes": [], "questions": [], "warnings": [], "problems": scrubbed, **data}


def emit(payload: dict[str, Any]) -> None:
    typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))


def render(report: Report, *, as_json: bool, console: Console | None = None) -> None:
    """Print the report: one JSON envelope, or text through rich (changes to stdout, problems to stderr)."""
    if as_json:
        emit(report.envelope())
        return
    out = console or Console(highlight=False, soft_wrap=True)
    err = Console(stderr=True, highlight=False, soft_wrap=True) if console is None else console
    verb = "Would apply" if report.dry_run else "Applied"
    if report.changes:
        out.print(f"{verb} {len(report.changes)} change{'s' if len(report.changes) != 1 else ''}:")
        for change in report.changes:
            data = change.to_json()
            value = f" = {escape(json.dumps(data['value'], ensure_ascii=False))}" if "value" in data else ""
            out.print(f"  {change.action} {escape(change.file)}: {escape(change.key) or '(file)'}{value}")
    for note in report.data.get("notes", []):
        out.print(escape(scrub(note)))
    for warning in report.warnings:
        err.print(f"[yellow]warning:[/yellow] {escape(scrub(warning))}")
    for problem in report.problems:
        err.print(f"[red]{escape(problem['code'])}:[/red] {escape(scrub(problem['message']))}")
    if report.questions:
        err.print("These questions need an answer; pass them with --answers FILE (a JSON object of id to value):")
        for question in report.questions:
            choices = ", ".join(o.value for o in question.options)
            err.print(f"  {escape(question.id)}: {escape(question.text)} {escape(f'[{choices}]')}")


def run(operation: Callable[[], Report], *, as_json: bool, dry_run: bool = False) -> None:
    """Run a command's operation, print its report, and exit with its code."""
    try:
        report = operation()
    except InputNeeded as needed:
        report = Report(
            questions=needed.questions, warnings=needed.warnings, data=needed.data, problems=needed.problems
        )
    except Refused as refused:
        report = Report(exit=Exit.refused)
        report.problem(refused.code, str(refused))
    except UsageProblem as problem:
        report = Report(exit=Exit.usage)
        report.problem("usage", str(problem))
    report.dry_run = report.dry_run or dry_run
    render(report, as_json=as_json)
    if report.exit_code != Exit.ok:
        raise typer.Exit(int(report.exit_code))
