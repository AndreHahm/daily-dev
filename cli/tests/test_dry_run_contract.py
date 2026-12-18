"""The dry-run contract: every command that writes takes ``--dry-run``, and a dry run leaves the home folder as it
was, apart from git's fetched refs and the source-tree cache. Read-only commands take no ``--dry-run``.

The commands come from the CLI's own registry, so a new command fails here until it is listed as writing or
read-only.
"""

import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import typer.main
from typer.core import TyperGroup

from daily_dev.app import app
from tests.fixtures import git, make_repo
from tests.install.conftest import install, load, save, tools  # noqa: F401 - the install fixtures, shared
from tests.test_repo_contribute import (  # noqa: F401 - the contribute fixtures, shared
    clone,
    fix_help,
    fork,
    gh,
    installed,
    submit_args,
    upstream,
)
from tests.uninstall.conftest import fallback_trash  # noqa: F401
from tests.update.conftest import push  # noqa: F401 - requested by the update dry run

WRITING = {
    "install",
    "init",
    "uninstall",
    "update",
    "repair",
    "repo mode",
    "repo sync",
    "config set",
    "config unset",
    "contribute submit",
}
READ_ONLY = {
    "status",
    "doctor",
    "version",
    "help",
    "repo",
    "config get",
    "config show",
    "config validate",
    "config example",
    "contribute status",
}
# Inside a git folder a dry run may change only what a fetch writes.
FETCHED = ("objects", "FETCH_HEAD", "refs/remotes", "refs/daily-dev", "logs/refs/remotes")


def commands() -> dict[str, Any]:
    """Every command a user can run, by its full name: each leaf, and a group that runs on its own."""
    found: dict[str, Any] = {}

    def walk(cmd: Any, name: str) -> None:
        if isinstance(cmd, TyperGroup):
            if name and cmd.invoke_without_command:
                found[name] = cmd
            for sub, child in cmd.commands.items():
                walk(child, f"{name} {sub}".strip())
        else:
            found[name] = cmd

    walk(typer.main.get_command(app), "")
    return found


def options(cmd: Any) -> set[str]:
    return {opt for param in cmd.params for opt in getattr(param, "opts", [])}


def test_every_command_is_listed_as_writing_or_read_only():
    found = set(commands())
    assert not WRITING & READ_ONLY
    assert found == WRITING | READ_ONLY, (
        f"unlisted: {sorted(found - WRITING - READ_ONLY)}; gone: {sorted((WRITING | READ_ONLY) - found)}"
    )


@pytest.mark.parametrize("name", sorted(WRITING))
def test_a_writing_command_takes_dry_run(name):
    assert "--dry-run" in options(commands()[name])


@pytest.mark.parametrize("name", sorted(READ_ONLY))
def test_a_read_only_command_takes_no_dry_run(name):
    assert "--dry-run" not in options(commands()[name])


def _git_dir(rel: Path) -> tuple[Path, Path] | None:
    """The git folder ``rel`` is in and the path inside it, for a file of a clone's ``.git`` or a bare repo."""
    for i, part in enumerate(rel.parts):
        if part == ".git" or part.endswith(".git"):
            return Path(*rel.parts[: i + 1]), Path(*rel.parts[i + 1 :])
    return None


def snapshot(base: Path) -> dict[str, bytes]:
    """Every file of the home folder, the working repository, and the bare repositories under ``base`` (links as
    their target), without the source-tree cache and what a fetch writes."""
    out = {}
    trees = base / "home" / ".daily-dev" / "trees"
    # The stub tools' call logs are not state.
    roots = [base / "home", base / WORK, *sorted(base.glob("*.git"))]
    for path in sorted(p for root in roots for p in root.rglob("*")):
        if path == trees or trees in path.parents:
            continue
        rel = path.relative_to(base)
        inside = _git_dir(rel)
        if inside is not None:
            sub = inside[1].as_posix()
            if any(sub == f or sub.startswith(f"{f}/") for f in FETCHED):
                continue
            if sub == "packed-refs" and path.is_file():
                kept = [
                    line
                    for line in path.read_text(encoding="utf-8").splitlines()
                    if " refs/remotes/" not in line and " refs/daily-dev/" not in line and not line.startswith("^")
                ]
                out[str(rel)] = "\n".join(kept).encode()
                continue
        if path.is_symlink():
            out[str(rel)] = b"-> " + str(path.readlink()).encode()
        elif path.is_file():
            out[str(rel)] = path.read_bytes()
    return out


def changed(before: dict[str, bytes], after: dict[str, bytes]) -> list[str]:
    return sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))


WORK = "work"  # the repository the commands run in, outside the home folder


@dataclass
class Here:
    home: Path
    clone: Path
    tmp: Path
    work: Path
    run: Callable[..., Any]
    request: pytest.FixtureRequest


@pytest.fixture
def here(installed, clone, run, tmp_path, monkeypatch, request) -> Here:  # noqa: F811
    """Both editions installed in User scope, run from a working repository that has the resolver's project copy."""
    work = make_repo(tmp_path / WORK)
    monkeypatch.chdir(work)
    result = run("init", "--yes", "--json")
    assert result.exit_code == 0, result.stdout
    return Here(installed, clone, tmp_path, work, run, request)


def _update(h: Here) -> list[str]:
    h.request.getfixturevalue("push")(lambda w: (w / "claude" / "NEWS").write_text("x\n", encoding="utf-8"), "later")
    return ["update", "--yes"]


def _repair(h: Here) -> list[str]:
    shutil.rmtree(h.home / ".claude" / "skills" / "dd-help")
    return ["repair", "--yes"]


def _config_unset(h: Here) -> list[str]:
    assert h.run("config", "set", "peerReview.mode", "off", "--layer", "local").exit_code == 0
    return ["config", "unset", "peerReview.mode", "--layer", "local"]


def _repo_sync(h: Here) -> list[str]:
    h.request.getfixturevalue("fork")
    path = h.tmp / "fork-answers.json"
    path.write_text(json.dumps({"githubUser": "someone"}), encoding="utf-8")
    result = h.run("repo", "mode", "fork", "--answers", str(path), "--confirm-user-answers", "--json")
    assert result.exit_code == 0, result.stdout
    return ["repo", "sync"]


def _init(h: Here) -> list[str]:
    (h.work / ".daily-dev" / "config.example.json").unlink()  # a missing part init would add
    return ["init", "--yes"]


def _submit(h: Here) -> list[str]:
    fix_help(h.clone)
    return list(submit_args(h.tmp))


# Each writing command with what makes its dry run plan a change; every entry of WRITING must have one.
DRY_RUNS: dict[str, Callable[[Here], list[str]]] = {
    "install": lambda h: ["install", "--edition", "all", "--scope", "user", "--yes"],
    "init": _init,
    "uninstall": lambda h: ["uninstall", "--all", "--yes"],
    "update": _update,
    "repair": _repair,
    "repo mode": lambda h: ["repo", "mode", "source", "--yes"],
    "repo sync": _repo_sync,
    "config set": lambda h: ["config", "set", "peerReview.mode", "off", "--layer", "local"],
    "config unset": _config_unset,
    "contribute submit": _submit,
}
READ_ONLY_RUNS: dict[str, list[str]] = {
    "status": ["status", "--json"],
    "doctor": ["doctor", "--json"],
    "version": ["version", "--json"],
    "help": ["help", "--json"],
    "repo": ["repo", "--json"],
    "config get": ["config", "get", "peerReview.mode", "--json"],
    "config show": ["config", "show", "--json"],
    "config validate": ["config", "validate", "--json"],
    "config example": ["config", "example", "--json"],
    "contribute status": ["contribute", "status", "--json"],
}


def test_every_command_has_a_run():
    assert set(DRY_RUNS) == WRITING, "each writing command needs a dry run in DRY_RUNS"
    assert set(READ_ONLY_RUNS) == READ_ONLY, "each read-only command needs a run in READ_ONLY_RUNS"


def unchanged(h: Here, argv: list[str]) -> dict:
    before = snapshot(h.tmp)
    result = h.run(*argv)
    after = snapshot(h.tmp)
    assert result.exception is None or isinstance(result.exception, SystemExit), result.exception
    assert changed(before, after) == [], result.stdout
    return json.loads(result.stdout)


@pytest.mark.parametrize("name", sorted(DRY_RUNS))
def test_a_dry_run_writes_nothing(name, here):
    out = unchanged(here, [*DRY_RUNS[name](here), "--dry-run", "--json"])
    assert out.get("dryRun") is True, out
    assert out["questions"] == [] or out["ok"] is False, out


@pytest.mark.parametrize("name", sorted(READ_ONLY_RUNS))
def test_a_read_only_command_writes_nothing(name, here):
    unchanged(here, READ_ONLY_RUNS[name])


def test_a_clone_mode_submit_dry_run_asks_nothing(here):
    out = unchanged(here, [*_submit(here), "--dry-run", "--json"])
    assert out["questions"] == [] and load(here.home / ".daily-dev" / "config.json")["repoMode"] == "clone"
    assert git(here.clone, "remote") == "origin"


def test_the_snapshot_sees_writes_in_home_the_working_repository_and_the_clone(here):
    before = snapshot(here.tmp)
    assert here.run("config", "set", "peerReview.mode", "off", "--layer", "user").exit_code == 0
    assert changed(before, snapshot(here.tmp)) == ["home/.daily-dev/config.json"]
    before = snapshot(here.tmp)
    assert here.run("config", "set", "peerReview.mode", "off", "--layer", "local").exit_code == 0
    assert changed(before, snapshot(here.tmp)) == [f"{WORK}/.daily-dev/config.local.json"]
    before = snapshot(here.tmp)
    git(
        here.clone,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@example.invalid",
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "x",
    )
    assert any(".daily-dev/repo/.git/" in path for path in changed(before, snapshot(here.tmp)))


def _repair_consent(h: Here) -> list[str]:
    config = h.home / ".daily-dev" / "config.json"
    data = load(config)
    data["settings"] = {"peerReview": {"mode": "sometimes"}}  # an invalid value repair unsets only with consent
    save(config, data)
    return ["repair"]


def _fork_submit(h: Here) -> list[str]:
    h.request.getfixturevalue("fork")
    path = h.tmp / "fork-answers.json"
    path.write_text(json.dumps({"githubUser": "someone"}), encoding="utf-8")
    result = h.run("repo", "mode", "fork", "--answers", str(path), "--confirm-user-answers", "--json")
    assert result.exit_code == 0, result.stdout
    fix_help(h.clone)
    return list(submit_args(h.tmp))


def _fork_switch(h: Here) -> list[str]:
    h.request.getfixturevalue("fork")
    return ["repo", "mode", "fork"]


# Each writing command that asks, with what makes it ask; neither run gets --yes or an answers file.
ASKING: dict[str, Callable[[Here], list[str]]] = {
    "install": lambda h: ["install", "--edition", "all", "--scope", "user", "--reconfigure"],
    "uninstall": lambda h: ["uninstall", "--edition", "claude", "--scope", "user"],
    "repair": _repair_consent,
    "repo mode": _fork_switch,
    "contribute submit": _fork_submit,
}


@pytest.mark.parametrize("name", sorted(ASKING))
def test_a_dry_run_asks_the_same_questions_as_the_real_run(name, here):
    argv = ASKING[name](here)
    dry = unchanged(here, [*argv, "--dry-run", "--json"])
    real = unchanged(here, [*argv, "--json"])
    asked = [q["id"] for q in real["questions"]]
    assert asked, real
    assert [q["id"] for q in dry["questions"]] == asked
    assert [q["options"] for q in dry["questions"]] == [q["options"] for q in real["questions"]]


def test_a_dry_run_fetches_so_its_plan_is_current(here):
    argv = _update(here)  # a new release upstream, which the clone has not fetched yet
    released = "refs/daily-dev/tags/v0.1.1"
    assert released not in git(here.clone, "for-each-ref", "--format=%(refname)", "refs/daily-dev")
    out = unchanged(here, [*argv, "--dry-run", "--json"])
    assert released in git(here.clone, "for-each-ref", "--format=%(refname)", "refs/daily-dev"), "fetched"
    assert out["run"]["tag"] == "v0.1.1", "and planned against the fetched release"
    assert [t["status"] for t in out["targets"]] == ["outdated", "outdated"]
