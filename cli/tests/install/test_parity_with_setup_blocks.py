"""daily-dev install writes what the shipped SETUP.md blocks write, run in a scratch home of their own."""

import importlib.util
import os
import shutil
import sys

import pytest

from tests.fixtures import REPO, make_full_clone
from tests.install.conftest import load

pytestmark = pytest.mark.skipif(shutil.which("jq") is None, reason="the shipped blocks need jq")


@pytest.fixture
def blocks():
    spec = importlib.util.spec_from_file_location("setup_blocks", REPO / "scripts" / "test-dd-setup-blocks.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["setup_blocks"] = module
    spec.loader.exec_module(module)
    module.FAILURES.clear()
    yield module
    assert module.FAILURES == [], module.FAILURES


def shell_home(blocks, tmp_path, edition: str):
    """A scratch home where the shipped blocks installed secret protection and task continuation."""
    home = tmp_path / f"shell-{edition}"
    home.mkdir()
    make_full_clone(home)
    for d in (".claude", ".codex"):
        (home / d).mkdir(exist_ok=True)
    (home / ".daily-dev" / "config.json").write_text('{"' + edition + '": {}}', encoding="utf-8")
    blocks.target(str(home), edition)
    markers = blocks.CLAUDE_INSTALL if edition == "claude" else blocks.CODEX_INSTALL
    for marker in markers:
        blocks.run(f"{edition}/SETUP.md", marker, str(home))
    if edition == "claude":
        blocks.run(
            "claude/SETUP.md",
            blocks.CLAUDE_INSTALL[2],
            str(home),
            {"dd-security-baseline.json": "dd-security-tripwires.json"},
        )
        blocks.run("claude/SETUP.md", blocks.CLAUDE_INSTALL[6], str(home), {"dd-readonly.json": "dd-dev-tools.json"})
    return home


def load_text(path):
    return path.read_text(encoding="utf-8")


def test_claude_settings_and_record_match_the_blocks(blocks, home, clone, install, tmp_path):
    shell = shell_home(blocks, tmp_path, "claude")
    answers = {
        "repoMode": "clone",
        "claude.excludeSkills": [],
        "claude.autoMode": "auto",
        "claude.agentBrowser": "skip",
        "claude.secretProtection": "hooks-baseline",
        "claude.tripwires": "yes",
        "claude.permissionPresets": "readonly-dev",
        "claude.pythonShims": "enable",
    }
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=answers)
    assert code == 0, out["problems"]
    ours, theirs = load(home / ".claude/settings.json"), load(shell / ".claude/settings.json")
    assert len(theirs["hooks"]) == 4 and len(theirs["permissions"]["deny"]) > 50, "the blocks ran"
    assert _paths(ours["hooks"], home) == _paths(theirs["hooks"], shell)
    assert {k: sorted(v) for k, v in ours["permissions"].items() if k != "allow"} == {
        k: sorted(v) for k, v in theirs["permissions"].items() if k != "allow"
    }
    assert sorted(ours["permissions"]["allow"]) == sorted(theirs["permissions"]["allow"])
    mine, shells = load(home / ".daily-dev/config.json")["claude"], load(shell / ".daily-dev/config.json")["claude"]
    for key in ("secretProtection", "taskContinuation", "permissionPresets", "pythonShims"):
        assert mine[key] == shells[key], key


def test_codex_hooks_file_matches_the_blocks_byte_for_byte(blocks, home, clone, install, tmp_path):
    shell = shell_home(blocks, tmp_path, "codex")
    code, out = install(
        "--edition",
        "codex",
        "--scope",
        "user",
        "--yes",
        answers={
            "repoMode": "clone",
            "codex.excludeSkills": [],
            "codex.userInput": "skip",
            "codex.maxThreads": "skip",
            "codex.pythonShims": "enable",
        },
    )
    assert code == 0, out["problems"]
    ours = load_text(home / ".codex/hooks.json").replace(str(home), "<HOME>")
    theirs = load_text(shell / ".codex/hooks.json").replace(str(shell), "<HOME>")
    assert ours == theirs and "dd-compact-reminder.sh" in ours
    mine, shells = load(home / ".daily-dev/config.json")["codex"], load(shell / ".daily-dev/config.json")["codex"]
    assert (
        mine["secretProtection"] == shells["secretProtection"]
        and mine["taskContinuation"] == shells["taskContinuation"]
        and mine["pythonShims"] == shells["pythonShims"]
    )


def test_resolver_user_copy_matches_the_block(blocks, home, clone, install, tmp_path):
    shell = tmp_path / "shell-resolver"
    shell.mkdir()
    make_full_clone(shell)
    blocks.run("claude/SETUP.md", "~/.daily-dev/repo/config/dd-config", str(shell))
    install(
        "--edition",
        "claude",
        "--scope",
        "user",
        "--yes",
        answers={"repoMode": "clone", "claude.excludeSkills": [], "claude.agentBrowser": "skip"},
    )
    for name in ("dd-config", "config.schema.json", "daily-dev.gitignore", "SHA256SUMS"):
        a, b = home / ".daily-dev/bin" / name, shell / ".daily-dev/bin" / name
        assert a.read_bytes() == b.read_bytes() and os.access(a, os.X_OK) == os.access(b, os.X_OK)


def _paths(data, home):
    return str(data).replace(str(home), "<HOME>")
