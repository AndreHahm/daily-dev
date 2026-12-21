import json
from pathlib import Path

import pytest

from daily_dev.core import files
from tests.install.conftest import clone, install, tools  # noqa: F401 - the install fixtures, shared

FULL = {
    "repoMode": "clone",
    "claude.excludeSkills": [],
    "claude.autoMode": "add",
    "claude.secretProtection": "hooks-baseline",
    "claude.tripwires": "yes",
    "claude.taskContinuation": "enable",
    "claude.permissionPresets": "readonly-dev",
    "claude.pythonShims": "enable",
    "claude.agentBrowser": "skip",
    "claude.skillsTracked": "keep",
    "claude.instructions": "CLAUDE.local.md",
    "codex.excludeSkills": [],
    "codex.secretProtection": "enable",
    "codex.taskContinuation": "enable",
    "codex.pythonShims": "enable",
    "codex.userInput": "enable",
    "codex.maxThreads": "raise",
    "codex.instructionsTarget": "user",
    "codex.skillsTracked": "keep",
    "codex.instructions": "AGENTS.md",
}
# The shared settings answered to remove; --yes answers the rest, keeping the Daily-Dev home and the CLI.
ALL = {"claude.removeShared": "remove", "codex.removeShared": "remove"}


@pytest.fixture(autouse=True)
def fallback_trash(monkeypatch):
    """Use the trash under the scratch home, never a system trash command that would leave it."""
    monkeypatch.setattr(files, "_trash_command", lambda path: False)


@pytest.fixture
def uninstall(run, tmp_path, tools):  # noqa: F811
    """Run ``daily-dev uninstall --json`` with an answers file; returns the exit code and the envelope."""
    counter = iter(range(1000))

    def call(*args: str, answers: dict | None = None, confirm: bool = False) -> tuple[int, dict]:
        argv = ["uninstall", "--json", *args]
        if answers is not None:
            path = tmp_path / f"uninstall-answers-{next(counter)}.json"
            path.write_text(json.dumps(answers), encoding="utf-8")
            argv += ["--answers", str(path)]
        if confirm:
            argv.append("--confirm-user-answers")
        result = run(*argv)
        return result.exit_code, json.loads(result.stdout)

    return call


def trash(home: Path) -> Path:
    return home / ".local/share/Trash/files"


def snapshot_tree(base: Path, skip: tuple[Path, ...] = ()) -> dict[str, bytes]:
    """Every file under ``base`` (links as their target), except the ``skip`` folders and git's own files."""
    out = {}
    for path in sorted(base.rglob("*")):
        if any(path == s or s in path.parents for s in skip):
            continue
        rel = path.relative_to(base)
        if rel.parts[:1] == (".git",) and rel != Path(".git/info/exclude"):
            continue
        if path.is_symlink():
            out[str(rel)] = b"-> " + str(path.readlink()).encode()
        elif path.is_file():
            out[str(rel)] = path.read_bytes()
    return out
