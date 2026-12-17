import json
import os
from pathlib import Path

import pytest

from tests.fixtures import install_stubs, make_full_clone, publish


@pytest.fixture
def clone(home: Path, tmp_path: Path) -> Path:
    """The stand-in clone, whose origin is a bare upstream that released its HEAD as ``v0.1.0``."""
    repo = make_full_clone(home)
    publish(repo, tmp_path / "upstream.git")
    return repo


@pytest.fixture
def tools(tmp_path, monkeypatch) -> Path:
    """Stand-ins for every outside command install may run; each call is logged."""
    log = tmp_path / "tool-calls.log"
    install_stubs(tmp_path / "tool-bin", log, ("claude", "codex", "gh", "npx", "uv"))
    monkeypatch.setenv("PATH", f"{tmp_path / 'tool-bin'}{os.pathsep}{os.environ['PATH']}")
    return log


@pytest.fixture
def install(run, tmp_path, clone, tools):
    """Run ``daily-dev install --json`` with an answers file; returns the exit code and the envelope."""
    counter = iter(range(1000))

    def call(*args: str, answers: dict | None = None, confirm: bool = False) -> tuple[int, dict]:
        argv = ["install", "--json", *args]
        if answers is not None:
            path = tmp_path / f"answers-{next(counter)}.json"
            path.write_text(json.dumps(answers), encoding="utf-8")
            argv += ["--answers", str(path)]
        if confirm:
            argv.append("--confirm-user-answers")
        result = run(*argv)
        return result.exit_code, json.loads(result.stdout)

    return call


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def commands(hooks: dict, event: str) -> list[str]:
    return [h.get("command") for group in hooks.get(event, []) for h in group.get("hooks", [])]
