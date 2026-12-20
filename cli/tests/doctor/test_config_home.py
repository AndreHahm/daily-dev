"""User installs follow CLAUDE_CONFIG_DIR and CODEX_HOME: install, doctor, repair, and uninstall all use them.

Claude Code 2.1.325 reads settings.json, skills/, CLAUDE.md, and .claude.json from CLAUDE_CONFIG_DIR, and
codex-cli 0.173.0 reads config.toml, hooks.json, and AGENTS.md from CODEX_HOME but ~/.agents/skills from the home
folder (both checked with strace on 2026-12-20). Daily-Dev's own files stay in ~/.daily-dev. Install records the
folder it used, and a later run whose environment names another one refuses instead of writing there.
"""

import json
import shutil

import pytest

from tests.doctor.conftest import FULL, ids, point_at_upstream
from tests.install.conftest import load
from tests.uninstall.conftest import uninstall  # noqa: F401 - the uninstall fixture, shared
from tests.update.conftest import update  # noqa: F401 - the update fixture, shared

VARS = ("CLAUDE_CONFIG_DIR", "CODEX_HOME")
REMOVE_ALL = {
    "claude.removeShared": "remove",
    "codex.removeShared": "remove",
    "removeHome": "keep",
    "removeSelf": "keep",
}


@pytest.fixture
def elsewhere(tmp_path, monkeypatch):
    """Run from a folder outside any repository, so only the User installs apply."""
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    monkeypatch.chdir(folder)
    return folder


@pytest.fixture
def homes(tmp_path):
    return {"CLAUDE_CONFIG_DIR": tmp_path / "claude-config", "CODEX_HOME": tmp_path / "codex-home"}


def set_homes(monkeypatch, homes):
    for var, folder in homes.items():
        monkeypatch.setenv(var, str(folder))


def unset_homes(monkeypatch):
    for var in VARS:
        monkeypatch.delenv(var, raising=False)


def test_a_user_install_lands_where_the_harness_reads(
    home, clone, install, machine, elsewhere, homes, monkeypatch, doctor, repair
):
    set_homes(monkeypatch, homes)
    claude, codex = homes["CLAUDE_CONFIG_DIR"], homes["CODEX_HOME"]
    code, out = install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out["problems"]
    point_at_upstream(clone)

    assert (claude / "skills" / "dd-help" / "SKILL.md").is_file()
    settings = load(claude / "settings.json")
    guard = f"{home}/.daily-dev/hooks/claude/dd-secret-guard.sh"
    assert guard in str(settings["hooks"]["PreToolUse"])
    assert (codex / "config.toml").is_file() and (codex / "hooks.json").is_file()
    assert (codex / "AGENTS.md").is_file()
    assert (home / ".agents" / "skills" / "dd-help" / "SKILL.md").is_file()  # Codex skills do not move
    assert not (home / ".claude").exists() and not (home / ".codex").exists()
    record = load(home / ".daily-dev" / "config.json")
    assert record["claude"]["configHome"] == str(claude) and record["codex"]["configHome"] == str(codex)

    code, out = doctor()
    assert code == 0 and ids(out) == [], out["findings"]

    shutil.rmtree(claude / "skills" / "dd-help")
    code, out = doctor()
    assert "skills.missing" in ids(out)
    repair()
    assert (claude / "skills" / "dd-help" / "SKILL.md").is_file()


def test_an_install_without_the_variables_records_no_config_home(home, clone, install, elsewhere):
    code, out = install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out["problems"]
    record = load(home / ".daily-dev" / "config.json")
    assert "configHome" not in record["claude"] and "configHome" not in record["codex"]


def assert_every_command_refuses(home, run_all, homes, recorded, current):
    """doctor reports the mismatch; repair, update, uninstall, and install refuse; nothing is written or removed."""
    doctor, repair, update_, uninstall_, install = run_all
    scripts = sorted(p for p in (home / ".daily-dev" / "hooks").rglob("dd-*.sh"))
    assert scripts
    record = (home / ".daily-dev" / "config.json").read_bytes()

    code, out = doctor()
    assert code == 1
    problems = [f for f in out["findings"] if f["id"] == "install.configHome"]
    assert len(problems) == 2, out["findings"]
    for finding, var in zip(sorted(problems, key=lambda f: f["install"]), VARS, strict=True):
        assert finding["fix"] == "user"
        assert str(recorded[var]) in finding["message"] and var in finding["message"]
    assert all(str(folder) in json.dumps(problems) for folder in current.values())

    for label, (code, out) in {
        "repair": repair(),
        "update": update_("--yes"),
        "uninstall": uninstall_("--all", "--yes", answers=REMOVE_ALL, confirm=True),
        "install": install("--edition", "all", "--scope", "user", "--yes", answers=FULL),
    }.items():
        assert code != 0, (label, out)
        assert "was made for the config folder" in json.dumps(out), (label, out)

    assert sorted(p for p in (home / ".daily-dev" / "hooks").rglob("dd-*.sh")) == scripts
    assert (home / ".daily-dev" / "config.json").read_bytes() == record


@pytest.fixture
def run_all(doctor, repair, update, uninstall, install):  # noqa: F811
    return doctor, repair, update, uninstall, install


def test_setting_the_variables_after_a_default_install_refuses(
    home, clone, install, machine, elsewhere, homes, monkeypatch, run_all
):
    code, out = install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out["problems"]
    point_at_upstream(clone)
    set_homes(monkeypatch, homes)
    defaults = {"CLAUDE_CONFIG_DIR": home / ".claude", "CODEX_HOME": home / ".codex"}
    assert_every_command_refuses(home, run_all, homes, recorded=defaults, current=homes)
    assert not any(folder.exists() for folder in homes.values())
    assert (home / ".claude" / "skills" / "dd-help").is_dir()


def test_unsetting_the_variables_after_an_install_refuses(
    home, clone, install, machine, elsewhere, homes, monkeypatch, run_all
):
    set_homes(monkeypatch, homes)
    code, out = install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out["problems"]
    point_at_upstream(clone)
    unset_homes(monkeypatch)
    defaults = {"CLAUDE_CONFIG_DIR": home / ".claude", "CODEX_HOME": home / ".codex"}
    assert_every_command_refuses(home, run_all, homes, recorded=homes, current=defaults)
    assert not (home / ".claude").exists() and not (home / ".codex").exists()
    assert (homes["CLAUDE_CONFIG_DIR"] / "skills" / "dd-help").is_dir()


def test_a_relative_variable_gets_a_note(home, clone, install, machine, elsewhere, monkeypatch, doctor):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "rel-claude")
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out["problems"]
    point_at_upstream(clone)
    assert load(home / ".daily-dev" / "config.json")["claude"]["configHome"] == str(elsewhere / "rel-claude")
    code, out = doctor()
    assert ids(out) == [], out["findings"]
    assert "install.configHomeRelative" in ids(out, "note")


def test_uninstall_removes_the_install_from_the_config_home(
    home,
    clone,
    install,
    elsewhere,
    homes,
    monkeypatch,
    uninstall,  # noqa: F811
):
    set_homes(monkeypatch, homes)
    claude, codex = homes["CLAUDE_CONFIG_DIR"], homes["CODEX_HOME"]
    code, out = install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out["problems"]
    code, out = uninstall("--all", "--yes", answers=REMOVE_ALL, confirm=True)
    assert code == 0, out["problems"]
    assert claude.is_dir() and codex.is_dir(), "the config homes themselves stay"
    assert not (claude / "skills").exists(), "the empty skills folder goes"
    assert not (claude / "settings.json").exists() and not (claude / "CLAUDE.md").exists()
    assert not any(codex.iterdir())
    assert not (home / ".agents" / "skills").exists()


def test_uninstall_keeps_a_config_home_inside_the_home_folder(home, clone, install, elsewhere, uninstall):  # noqa: F811
    code, out = install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out["problems"]
    code, out = uninstall("--all", "--yes", answers=REMOVE_ALL, confirm=True)
    assert code == 0, out["problems"]
    assert (home / ".claude").is_dir() and (home / ".codex").is_dir()
    assert not (home / ".claude" / "skills").exists()
