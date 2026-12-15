import json

import pytest
import typer
from rich.console import Console

from daily_dev.core.answers import Option, Question
from daily_dev.core.result import Action, Change, Exit, InputNeeded, Refused, Report, mask, render, run

SECRET = "sk-test-0123456789abcdef"


def secret_changes():
    return [
        Change(
            "~/.claude.json", "mcpServers.context7", Action.added, {"url": "https://x", "headers": {"Auth": SECRET}}
        ),
        Change(".mcp.json", "mcpServers.x.env", Action.changed, {"API": SECRET}),
        Change("config.toml", "mcp_servers.y", Action.added, {"command": "y", "env": {"T": SECRET}, "api_key": SECRET}),
        Change("settings.json", "permissions.allow", Action.added, ["Skill(dd-a)"]),
    ]


def test_mask():
    assert mask({"env": {"A": "1"}, "token": "t", "nested": {"password": "p", "ok": "v"}, "list": [{"secret": 1}]}) == {
        "env": {"A": "***"},
        "token": "***",
        "nested": {"password": "***", "ok": "v"},
        "list": [{"secret": "***"}],
    }


@pytest.mark.parametrize("dry_run", [False, True])
def test_no_secret_reaches_json_or_text_output(capsys, dry_run):
    report = Report(changes=secret_changes(), data={"server": {"env": {"K": SECRET}}}, dry_run=dry_run)
    render(report, as_json=True)
    out = capsys.readouterr().out
    assert SECRET not in out
    payload = json.loads(out)
    assert payload["changes"][3]["value"] == ["Skill(dd-a)"]
    assert payload.get("dryRun", False) is dry_run
    console = Console(record=True, width=200)
    render(report, as_json=False, console=console)
    text = console.export_text()
    assert SECRET not in text
    assert ("Would apply" if dry_run else "Applied") in text


def test_exit_codes():
    assert Report().exit_code is Exit.ok
    with_problem = Report()
    with_problem.problem("drift", "x")
    assert with_problem.exit_code is Exit.problems
    question = Question("q", "Q?", (Option("a", "A"),))
    assert Report(questions=[question]).exit_code is Exit.input_needed
    assert Report(exit=Exit.refused).exit_code is Exit.refused


def test_envelope_shape():
    report = Report(changes=[Change("f", "k", Action.removed)], warnings=["w"], data={"cli": {"version": "1"}})
    assert report.envelope() == {
        "ok": True,
        "changes": [{"file": "f", "key": "k", "action": "removed"}],
        "questions": [],
        "warnings": ["w"],
        "problems": [],
        "cli": {"version": "1"},
    }


@pytest.mark.parametrize(
    ("error", "code", "field"),
    [
        (InputNeeded([Question("q", "Q?", (Option("a", "A"),))]), 4, "questions"),
        (Refused("unsafe"), 3, "problems"),
    ],
)
def test_run_turns_exceptions_into_reports(capsys, error, code, field):
    def operation():
        raise error

    with pytest.raises(typer.Exit) as raised:
        run(operation, as_json=True)
    assert raised.value.exit_code == code
    assert json.loads(capsys.readouterr().out)[field]


def test_run_prints_questions_as_text(capsys):
    def operation():
        raise InputNeeded([Question("scope", "Where?", (Option("user", "User"), Option("repository", "Repo")))])

    with pytest.raises(typer.Exit):
        run(operation, as_json=False)
    err = capsys.readouterr().err
    assert "--answers FILE" in err
    assert "scope: Where? [user, repository]" in err


def test_run_of_a_clean_report_exits_normally(capsys):
    run(lambda: Report(warnings=["careful"]), as_json=False, dry_run=True)
    assert "careful" in capsys.readouterr().err


def test_codex_header_tables_args_and_urls_are_masked():
    value = {
        "http_headers": {"Authorization": f"Bearer {SECRET}"},
        "env_http_headers": {"X": "VAR"},
        "args": ["--api-token", SECRET],
        "url": f"https://user:{SECRET}@host/mcp?apikey={SECRET}",
    }
    out = json.dumps(Change("config.toml", "mcp_servers.x", Action.added, value).to_json())
    assert SECRET not in out
    assert "VAR" not in out


def test_problems_and_warnings_are_scrubbed(capsys):
    report = Report(warnings=[f"pushed https://u:{SECRET}@github.com/o/r"])
    report.problem("git", f"fatal: https://x:{SECRET}@host failed")
    render(report, as_json=True)
    out = capsys.readouterr().out
    assert SECRET not in out
    console = Console(record=True, width=200)
    render(report, as_json=False, console=console)
    assert SECRET not in console.export_text()


def test_the_envelope_reserves_its_own_keys():
    with pytest.raises(ValueError, match="belong to the envelope"):
        Report(data={"ok": False}).envelope()


def test_usage_problems_exit_2_and_input_warnings_reach_the_envelope(capsys):
    from daily_dev.core.result import UsageProblem

    def bad():
        raise UsageProblem("bad answers file")

    with pytest.raises(typer.Exit) as raised:
        run(bad, as_json=True)
    assert raised.value.exit_code == 2
    assert json.loads(capsys.readouterr().out)["problems"] == [{"code": "usage", "message": "bad answers file"}]

    def needs():
        raise InputNeeded([Question("q", "Q?", (Option("a", "A"),))], ["needs --confirm-user-answers"])

    with pytest.raises(typer.Exit):
        run(needs, as_json=True)
    assert json.loads(capsys.readouterr().out)["warnings"] == ["needs --confirm-user-answers"]
