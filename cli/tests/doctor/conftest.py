import json
import os
from pathlib import Path

import pytest

from tests.fixtures import git, install_stubs
from tests.install.conftest import clone, install, load, save, tools  # noqa: F401 - the install fixtures, shared
from tests.uninstall.conftest import FULL, fallback_trash  # noqa: F401

UPSTREAM = "https://github.com/AndreHahm/daily-dev.git"


@pytest.fixture
def machine(tmp_path, monkeypatch, tools):  # noqa: F811
    """jq and daily-dev itself on PATH too, so a clean install has no prerequisite or PATH finding."""
    install_stubs(tmp_path / "more-bin", tmp_path / "more-calls.log", ("jq", "daily-dev"))
    monkeypatch.setenv("PATH", f"{tmp_path / 'more-bin'}{os.pathsep}{os.environ['PATH']}")


@pytest.fixture
def installed(home, clone, install, machine):  # noqa: F811
    """Both editions installed in User scope with every feature on, from a clone whose origin is upstream."""
    code, out = install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out
    point_at_upstream(clone)
    return home


def point_at_upstream(repo):
    """The clone's origin named as a real clone has it, which doctor checks; doctor and repair never fetch."""
    git(repo, "remote", "set-url", "origin", UPSTREAM)


def github(repo: Path, tmp_path: Path) -> None:
    """The clone's origin named as GitHub's, which git reaches as the local bare upstream through ``url.insteadOf``.

    The alias path ends in ``github.com/AndreHahm/daily-dev.git``, so the URL git expands still names upstream.
    """
    alias = tmp_path / "github.com" / "AndreHahm" / "daily-dev.git"
    if not alias.exists():
        alias.parent.mkdir(parents=True)
        alias.symlink_to(tmp_path / "upstream.git")
    git(repo, "config", f"url.{alias}.insteadOf", UPSTREAM)
    point_at_upstream(repo)


@pytest.fixture
def doctor(run):
    def call(*args: str):
        result = run("doctor", "--json", *args)
        return result.exit_code, json.loads(result.stdout)

    return call


@pytest.fixture
def repair(run, tmp_path):
    counter = iter(range(1000))

    def call(*args: str, answers: dict | None = None):
        argv = ["repair", "--json", *args]
        if answers is not None:
            path = tmp_path / f"repair-answers-{next(counter)}.json"
            path.write_text(json.dumps(answers), encoding="utf-8")
            argv += ["--answers", str(path), "--confirm-user-answers"]
        result = run(*argv)
        return result.exit_code, json.loads(result.stdout)

    return call


def ids(out: dict, severity: str = "problem") -> list[str]:
    return sorted(f["id"] for f in out["findings"] if f["severity"] == severity)
