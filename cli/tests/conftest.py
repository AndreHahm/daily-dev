import pytest
import typer.rich_utils
from typer.testing import CliRunner, Result

from daily_dev.app import app


@pytest.fixture(autouse=True)
def plain_rich_output(monkeypatch):
    """Keep help output plain and 80 columns wide.

    Typer reads GITHUB_ACTIONS, FORCE_COLOR, and TERMINAL_WIDTH once, at import, and would then add ANSI
    codes or change the width; environment variables set in a test come too late.
    """
    monkeypatch.setattr(typer.rich_utils, "FORCE_TERMINAL", False)
    monkeypatch.setattr(typer.rich_utils, "MAX_WIDTH", None)


@pytest.fixture
def invoke():
    """Run a typer app in-process with a fixed terminal width."""
    runner = CliRunner()

    def run(target: typer.Typer, *args: str) -> Result:
        return runner.invoke(target, list(args), prog_name="daily-dev", env={"COLUMNS": "80", "NO_COLOR": "1"})

    return run


@pytest.fixture
def run(invoke):
    """Run daily-dev in-process."""
    return lambda *args: invoke(app, *args)
