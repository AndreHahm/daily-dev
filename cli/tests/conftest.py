import os
from pathlib import Path

import pytest
import typer.rich_utils
from typer.testing import CliRunner, Result

from daily_dev.app import app
from daily_dev.ops import self_install
from tests.fixtures import install_stubs

INSTALLED_VERSION = self_install.installed_version


@pytest.fixture(autouse=True)
def plain_rich_output(monkeypatch):
    """Keep help output plain and 80 columns wide.

    Typer reads GITHUB_ACTIONS, FORCE_COLOR, and TERMINAL_WIDTH once, at import, and would then add ANSI
    codes or change the width; environment variables set in a test come too late.
    """
    monkeypatch.setattr(typer.rich_utils, "FORCE_TERMINAL", False)
    monkeypatch.setattr(typer.rich_utils, "MAX_WIDTH", None)


@pytest.fixture(autouse=True)
def no_cli_version(monkeypatch):
    """The test releases are not the CLI's own version, so the build trees decide unless a test sets one."""
    monkeypatch.setattr(self_install, "installed_version", lambda: None)


@pytest.fixture(autouse=True)
def no_config_homes(monkeypatch):
    """Keep CLAUDE_CONFIG_DIR and CODEX_HOME from the shell out, so user-scope paths stay in the test's home."""
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("CODEX_HOME", raising=False)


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


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    """A scratch home folder; HOME points at it and the trash and temporary folders live under it."""
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)  # git and install read it for the global ignore file
    monkeypatch.setenv("TMPDIR", str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()
    # Keep the user's git settings out of the scratch repositories.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    return folder


@pytest.fixture
def stubs(tmp_path, monkeypatch) -> Path:
    """Stub claude, codex, and gh on PATH; returns the log each call is written to."""
    log = tmp_path / "stub-calls.log"
    install_stubs(tmp_path / "stub-bin", log)
    monkeypatch.setenv("PATH", f"{tmp_path / 'stub-bin'}{os.pathsep}{os.environ['PATH']}")
    return log
