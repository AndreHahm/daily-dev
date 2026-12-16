import json
import os
import subprocess
import sys
from importlib.metadata import version

import pytest

from daily_dev.app import _options

VERSION = version("daily-dev")


def test_no_arguments_shows_help(run, snapshot):
    result = run()
    # Click exits 2 when a group with no_args_is_help gets no arguments.
    assert result.exit_code == 2
    assert result.output == snapshot


def test_root_help(run, snapshot):
    result = run("help")
    assert result.exit_code == 0
    assert result.output == snapshot


def test_help_of_a_command(run, snapshot):
    result = run("help", "version")
    assert result.exit_code == 0
    assert result.output == snapshot


def test_help_of_an_unknown_command(run):
    result = run("help", "nope")
    assert result.exit_code == 2
    assert result.stderr == "No such command 'nope'.\n"


def test_help_json_describes_the_command(run):
    result = run("help", "version", "--json")
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    assert payload["help"] == {
        "command": "daily-dev version",
        "summary": "Show the version of daily-dev; --json adds the installs that apply here.",
        "arguments": [],
        "options": [
            {
                "names": ["--json"],
                "flag": True,
                "required": False,
                "multiple": False,
                "help": "Print one JSON object instead of text.",
            },
            {
                "names": ["--help"],
                "flag": True,
                "required": False,
                "multiple": False,
                "help": "Show this message and exit.",
            },
        ],
        "commands": [],
    }


def test_help_json_lists_the_commands(run):
    payload = json.loads(run("help", "--json").stdout)
    assert payload["help"]["command"] == "daily-dev"
    assert [c["name"] for c in payload["help"]["commands"]] == [
        "install",
        "init",
        "uninstall",
        "update",
        "doctor",
        "repair",
        "help",
        "version",
        "config",
        "upstream",
        "contribute",
    ]
    assert payload["help"]["arguments"] == []


def test_help_json_of_an_unknown_command(run):
    result = run("help", "nope", "--json")
    assert result.exit_code == 2
    assert json.loads(result.stdout)["problems"] == [{"code": "usage", "message": "No such command 'nope'."}]


def test_help_names_the_first_unknown_command(run):
    result = run("help", "version", "extra")
    assert result.exit_code == 2
    assert result.stderr == "No such command 'extra'.\n"


@pytest.mark.parametrize("args", [["--version"], ["-V"], ["version"]])
def test_version_text(run, args):
    result = run(*args)
    assert result.exit_code == 0
    assert result.stdout == f"daily-dev {VERSION}\n"


def test_version_json(run, home, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = run("version", "--json")
    assert result.exit_code == 0
    assert json.loads(result.stdout) == {
        "ok": True,
        "changes": [],
        "questions": [],
        "warnings": [],
        "problems": [],
        "cli": {"version": VERSION},
        "installs": {"claude": None, "codex": None},
        "clone": {"path": str(home / ".daily-dev" / "repo"), "exists": False, "repoMode": None},
    }


def _git_repo(path):
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path


def test_version_json_names_the_install_that_applies_here(run, home, tmp_path, monkeypatch):
    dd = home / ".daily-dev"
    (dd / "projects").mkdir(parents=True)
    (dd / "repo").mkdir()
    (dd / "config.json").write_text(
        json.dumps(
            {
                "repoMode": "fork",
                "claude": {"ref": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
                "codex": {"ref": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
            }
        )
    )
    repo = _git_repo(tmp_path / "project")
    (dd / "projects" / "p.json").write_text(json.dumps({"claude": {"root": str(repo)}}))
    monkeypatch.chdir(repo)
    payload = json.loads(run("version", "--json").stdout)
    claude, codex = payload["installs"]["claude"], payload["installs"]["codex"]
    assert (claude["scope"], claude["root"], claude["skills"]) == (
        "repository",
        str(repo),
        str(repo / ".claude/skills"),
    )
    assert (codex["scope"], codex["root"], codex["record"]) == ("user", None, str(dd / "config.json"))
    assert payload["clone"] == {"path": str(dd / "repo"), "exists": True, "repoMode": "fork"}

    # Outside that repository, the User install applies to both editions.
    monkeypatch.chdir(tmp_path)
    payload = json.loads(run("version", "--json").stdout)
    assert payload["installs"]["claude"]["scope"] == "user"


def test_version_json_survives_malformed_records(run, home, tmp_path, monkeypatch):
    dd = home / ".daily-dev"
    (dd / "projects").mkdir(parents=True)
    (dd / "config.json").write_text("{not json")
    (dd / "projects" / "bad.json").write_text("[1]")
    monkeypatch.chdir(tmp_path)
    result = run("version", "--json")
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["installs"] == {"claude": None, "codex": None}
    assert payload["clone"]["repoMode"] is None
    assert len(payload["warnings"]) == 2, "each malformed record is named, so skills fall back to the manual lookup"


@pytest.mark.parametrize("broken", ["config-dir", "record-dir", "config-unreadable"])
def test_version_json_survives_unreadable_records(run, home, tmp_path, monkeypatch, broken):
    dd = home / ".daily-dev"
    (dd / "projects").mkdir(parents=True)
    if broken == "config-dir":
        (dd / "config.json").mkdir()
    elif broken == "record-dir":
        (dd / "config.json").write_text(json.dumps({"claude": {"ref": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}}))
        (dd / "projects" / "p.json").mkdir()
    else:
        (dd / "config.json").write_text("{}")
        (dd / "config.json").chmod(0)
    monkeypatch.chdir(tmp_path)
    try:
        result = run("version", "--json")
    finally:
        if (dd / "config.json").is_file():
            (dd / "config.json").chmod(0o600)
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
    assert payload["installs"] == {"claude": None, "codex": None}
    if broken != "config-unreadable" or os.geteuid() != 0:
        assert payload["warnings"]


def test_version_json_survives_a_deleted_working_folder(run, home, tmp_path, monkeypatch):
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    result = run("version", "--json")
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["installs"] == {"claude": None, "codex": None}
    assert any("current folder" in w for w in payload["warnings"])


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["version", "--bogus", "--json"], "No such option: --bogus"),
        (["nosuch", "--json"], "No such command 'nosuch'."),
    ],
)
def test_usage_error_under_json_prints_the_envelope(run, args, message):
    result = run(*args)
    assert result.exit_code == 2
    payload = json.loads(result.stdout)
    assert payload["ok"] is False
    assert payload["problems"] == [{"code": "usage", "message": message}]
    assert result.stderr == ""


def test_usage_error_without_json_prints_usage_text(run):
    result = run("version", "--bogus")
    assert result.exit_code == 2
    assert "No such option" in result.stderr
    assert result.stdout == ""


def test_json_help_flag_prints_the_help_as_data(run):
    result = run("version", "--json", "--help")
    assert result.exit_code == 0
    assert json.loads(result.stdout)["help"]["command"] == "daily-dev version"


def test_help_json_describes_arguments(run):
    payload = json.loads(run("help", "help", "--json").stdout)
    assert payload["help"]["arguments"] == [
        {"name": "command", "required": False, "multiple": True, "help": "The command to show help for."}
    ]


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["version", "--json"], ["version", "--json"]),
        (["a", "--", "--json"], ["a"]),
        ([], []),
    ],
)
def test_options_stop_at_the_separator(args, expected):
    assert _options(args) == expected


def test_module_entry_point(home, tmp_path):
    result = subprocess.run(
        [sys.executable, "-m", "daily_dev", "version", "--json"],
        capture_output=True,
        text=True,
        check=True,
        cwd=tmp_path,
    )
    assert json.loads(result.stdout)["cli"]["version"] == VERSION
