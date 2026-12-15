"""How the root group reports failures, checked with scratch commands on a fresh app."""

import json

import pytest
import typer

from daily_dev.app import DailyDevGroup
from daily_dev.options import Json


@pytest.fixture
def scratch():
    app = typer.Typer(cls=DailyDevGroup)

    @app.command()
    def returns(json: Json = False) -> int:  # noqa: ARG001
        return 3

    @app.command()
    def exits(json: Json = False) -> None:  # noqa: ARG001
        raise typer.Exit(4)

    @app.command()
    def interrupted(json: Json = False) -> None:  # noqa: ARG001
        raise KeyboardInterrupt

    @app.command()
    def eof(json: Json = False) -> None:  # noqa: ARG001
        raise EOFError

    @app.command()
    def crashes(json: Json = False) -> None:  # noqa: ARG001
        message = "boom"
        raise RuntimeError(message)

    return app


@pytest.mark.parametrize("flags", [[], ["--json"]])
def test_a_return_value_never_sets_the_exit_code(invoke, scratch, flags):
    assert invoke(scratch, "returns", *flags).exit_code == 0


def test_an_explicit_exit_keeps_its_code_under_json(invoke, scratch):
    result = invoke(scratch, "exits", "--json")
    assert result.exit_code == 4
    assert result.stdout == ""


@pytest.mark.parametrize(
    ("command", "code", "exit_code"),
    [("interrupted", "interrupted", 130), ("eof", "aborted", 1), ("crashes", "internal", 1)],
)
def test_failures_under_json_print_the_envelope(invoke, scratch, command, code, exit_code):
    result = invoke(scratch, command, "--json")
    assert result.exit_code == exit_code
    payload = json.loads(result.stdout)
    assert payload["ok"] is False
    assert payload["problems"][0]["code"] == code


def test_a_crash_under_json_also_prints_the_traceback(invoke, scratch):
    result = invoke(scratch, "crashes", "--json")
    assert "RuntimeError: boom" in result.stderr
    assert json.loads(result.stdout)["problems"] == [{"code": "internal", "message": "RuntimeError: boom"}]
