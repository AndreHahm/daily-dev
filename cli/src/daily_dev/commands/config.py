"""``daily-dev config``: read and change Daily-Dev settings through the resolver, as ``/dd-config`` does.

The resolver ``config/dd-config`` stays the only code that knows the layer files; every subcommand runs it (the
project copy inside a repository, under ``core/resolver.py``'s rules) and reports what it printed.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

import typer

from daily_dev.core import gitops
from daily_dev.core.answers import Answers, Option, Question
from daily_dev.core.lock import write_lock
from daily_dev.core.resolver import Resolver, ResolverMissing, ResolverRun
from daily_dev.core.result import Action, Change, Exit, Report, UsageProblem, run
from daily_dev.core.target import NotARepository
from daily_dev.ops import resolver_install
from daily_dev.options import Answers as AnswersOption
from daily_dev.options import ConfirmUserAnswers, Json, Layer, LayerOption, RepositoryRoot, Yes

config_app = typer.Typer(
    no_args_is_help=True,
    help="Read and change Daily-Dev settings in their local, team, and user layers.",
)

Keys = Annotated[list[str], typer.Argument(help="The settings to resolve.", show_default=False)]
Key = Annotated[str, typer.Argument(help="The setting, such as peerReview.mode.", show_default=False)]
Value = Annotated[
    str, typer.Argument(help="The value: JSON when that fits the setting's type, else a string.", show_default=False)
]

TEAM_WRITE = "config.teamWrite"


class LayerFileError(RuntimeError):
    """The resolver cannot read or write a layer file: a problem with the file, not with the arguments."""


def _resolver(root: Path | None, home: Path) -> Resolver:
    """The resolver for ``root`` (default: the working directory's repository); outside one, the user layer."""
    start = root or Path.cwd()
    top = gitops.toplevel(start)
    if top is None and root is not None:
        msg = f"not a git repository: {root}"
        raise NotARepository(msg)
    return Resolver(top, home=home)


def _call(resolver: Resolver, args: list[str]) -> ResolverRun:
    """Run the resolver; its usage errors (exit 1), such as an unknown key or a layer refusal, end the run."""
    out = resolver.run(args)
    if out.code == 1 and not isinstance(out.data, dict):
        message = out.stderr.strip().removeprefix("dd-config: ") or f"dd-config {args[0]} failed"
        if message.startswith(("cannot write", "cannot read")):
            raise LayerFileError(message)
        raise UsageProblem(message)
    return out


def _resolved(report: Report, out: ResolverRun) -> dict[str, Any]:
    """The ``settings`` of a get or show; its warnings and errors join the report's."""
    data = out.data if isinstance(out.data, dict) else {}
    report.warn(*data.get("warnings", []))
    for error in data.get("errors", []):
        report.problem("setting-error", error)
    if out.code not in (0, 2) or not isinstance(out.data, dict):
        report.problem("resolver-failed", out.stderr.strip() or f"dd-config exited {out.code}")
    return data.get("settings", {})


def _text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _line(key: str, entry: dict[str, Any]) -> str:
    return f"{key} = {_text(entry.get('value'))} ({entry.get('source', 'default')})"


def _operation(
    root: Path | None, as_json: bool, body: Callable[[Resolver, Report, bool, Path], None]
) -> Callable[[], Report]:
    def operation() -> Report:
        home = Path.home()
        report = Report()
        resolver = _resolver(root, home)
        copy = resolver.root / ".daily-dev" / "bin" / "dd-config" if resolver.root is not None else None
        restoring = copy is not None and not copy.is_file()
        try:
            body(resolver, report, as_json, home)
        except ResolverMissing as missing:
            report.exit = Exit.problems
            report.problem("resolver-missing", f"{missing}; daily-dev install installs it")
        except LayerFileError as error:
            report.problem("layer-file", str(error))
        if restoring and copy is not None and copy.is_file() and resolver.root is not None:
            # The run restored the project copy; one git does not ignore would be committed and then refused.
            report.warn(*resolver_install.ignore_problems(resolver.root))
        return report

    return operation


@config_app.command("get")
def get(keys: Keys, root: RepositoryRoot = None, json: Json = False) -> None:
    """Show the value in effect of each setting, and the layer that set it."""

    def body(resolver: Resolver, report: Report, as_json: bool, _home: Path) -> None:
        settings = _resolved(report, _call(resolver, ["get", *keys]))
        report.data["settings"] = settings
        if not as_json:
            report.data["notes"] = [_line(key, entry) for key, entry in settings.items()]

    run(_operation(root, json, body), as_json=json)


@config_app.command("show")
def show(root: RepositoryRoot = None, json: Json = False) -> None:
    """Show every setting with its value, its layer, and the skills that read it."""

    def body(resolver: Resolver, report: Report, as_json: bool, _home: Path) -> None:
        settings = _resolved(report, _call(resolver, ["show"]))
        report.data["settings"] = settings
        if as_json:
            return
        changed = {k: e for k, e in settings.items() if e.get("source", "default") != "default"}
        notes = [
            _line(key, entry) + ("" if entry.get("usedBy") else "; no skill reads it yet")
            for key, entry in changed.items()
        ]
        rest = len(settings) - len(changed)
        notes.append(f"{rest} setting{'s are' if rest != 1 else ' is'} at the default; --json lists every setting.")
        report.data["notes"] = notes

    run(_operation(root, json, body), as_json=json)


@config_app.command("validate")
def validate(root: RepositoryRoot = None, json: Json = False) -> None:
    """Check every layer's settings, including values a higher layer overrides; exit 1 on a problem."""

    def body(resolver: Resolver, report: Report, as_json: bool, _home: Path) -> None:
        out = _call(resolver, ["validate"])
        data = out.data if isinstance(out.data, dict) else {}
        for problem in data.get("problems", []):
            report.problem("invalid-setting", problem)
        if out.code not in (0, 1) or not isinstance(out.data, dict):
            errors = data.get("errors") or [out.stderr.strip() or f"dd-config exited {out.code}"]
            for error in errors:
                report.problem("resolver-failed", error)
        if not as_json and not report.problems:
            report.data["notes"] = ["Every layer's settings are valid."]

    run(_operation(root, json, body), as_json=json)


@config_app.command("example")
def example(root: RepositoryRoot = None, json: Json = False) -> None:
    """Print every setting with its default and description, as a reference settings file."""

    def body(resolver: Resolver, report: Report, as_json: bool, _home: Path) -> None:
        out = _call(resolver, ["example"])
        if out.code != 0 or not isinstance(out.data, dict):
            report.problem("resolver-failed", out.stderr.strip() or f"dd-config exited {out.code}")
            return
        if as_json:
            report.data["example"] = out.data
        else:
            report.data["notes"] = [_text_block(out.data)]

    run(_operation(root, json, body), as_json=json)


def _text_block(data: Any) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False)


def team_question(key: str, value: str | None, current: dict[str, Any], path: str) -> Question:
    """The confirmation of a write to the tracked team file, which reaches everyone who clones the repository."""
    change = f"set {key} to {value}" if value is not None else f"remove {key}"
    now = f"{_text(current.get('value'))} from the {current.get('source', 'default')} layer"
    return Question(
        TEAM_WRITE,
        f"{change.capitalize()} in the team layer, {path}? The file is tracked, so the change reaches everyone "
        f"who clones the repository once it is committed. The value in effect now is {now}.",
        (
            Option("write", "Write it"),
            Option("cancel", "Cancel", "Change nothing."),
        ),
        user_only=True,
        yes="cancel",
    )


def _write(
    root: Path | None,
    key: str,
    value: str | None,
    layer: Layer,
    given: Callable[[], Answers],
    as_json: bool,
) -> Callable[[], Report]:
    def body(resolver: Resolver, report: Report, _as_json: bool, home: Path) -> None:
        answers = given()  # inside the operation, so a bad answers file is a usage error
        top = resolver.root
        if layer is not Layer.user and top is None:
            msg = f"the {layer} layer needs a git repository"
            raise UsageProblem(msg)
        if layer is Layer.team and top is not None:
            before = _call(resolver, ["get", key]).data  # only for the question; the report reads it after the write
            current = before.get("settings", {}).get(key, {}) if isinstance(before, dict) else {}
            path = str(top / ".daily-dev.json")
            choice = answers.resolve([team_question(key, value, current, path)])[TEAM_WRITE]
            report.warn(*answers.warnings)
            if choice != "write":
                report.data["notes"] = ["Cancelled; nothing changed."]
                return
        args = (
            ["set", key, value, "--layer", str(layer)] if value is not None else ["unset", key, "--layer", str(layer)]
        )
        with write_lock(home):
            written = _call(resolver, args)
        if written.code != 0 or not isinstance(written.data, dict):
            report.problem("resolver-failed", written.stderr.strip() or f"dd-config exited {written.code}")
            return
        file = str(written.data.get("path", ""))
        notes = []
        if written.data.get("changed"):
            action = Action.removed if value is None else Action.changed
            report.changes.append(Change(file, key, action))
        else:
            notes.append(f"{key} is not set in the {layer} layer; nothing changed.")
        effect = _resolved(report, _call(resolver, ["get", key])).get(key, {})
        report.data.update(setting=key, layer=str(layer), path=file, changed=bool(written.data.get("changed")))
        report.data["value"] = effect.get("value")
        report.data["source"] = effect.get("source")
        source = effect.get("source", "default")
        if value is not None and source != str(layer):
            notes.append(f"The {source} layer still overrides it: {key} = {_text(effect.get('value'))}.")
        elif not as_json:
            notes.append(f"In effect now: {_line(key, effect)}.")
        if layer is Layer.team and written.data.get("changed"):
            notes.append(f"Commit {file} so the change reaches everyone else.")
        report.data["notes"] = notes

    return _operation(root, as_json, body)


@config_app.command("set")
def set_(
    key: Key,
    value: Value,
    layer: LayerOption,
    root: RepositoryRoot = None,
    yes: Yes = False,
    answers: AnswersOption = None,
    confirm_user_answers: ConfirmUserAnswers = False,
    json: Json = False,
) -> None:
    """Write one setting to a layer; the resolver checks the value and the layers the setting allows."""

    def given() -> Answers:
        return Answers(answers, yes=yes, confirm_user_answers=confirm_user_answers, json_output=json)

    run(_write(root, key, value, layer, given, json), as_json=json)


@config_app.command("unset")
def unset(
    key: Key,
    layer: LayerOption,
    root: RepositoryRoot = None,
    yes: Yes = False,
    answers: AnswersOption = None,
    confirm_user_answers: ConfirmUserAnswers = False,
    json: Json = False,
) -> None:
    """Remove one setting from a layer, so the next layer down applies."""

    def given() -> Answers:
        return Answers(answers, yes=yes, confirm_user_answers=confirm_user_answers, json_output=json)

    run(_write(root, key, None, layer, given, json), as_json=json)
