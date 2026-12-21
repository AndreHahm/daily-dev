"""``daily-dev status``: each install that applies here, green, yellow, or red, from doctor's checks; read-only."""

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from daily_dev.commands.status import GREEN, RED, YELLOW
from daily_dev.core.editions import EDITIONS
from tests.doctor.conftest import FULL, github, installed, machine  # noqa: F401
from tests.doctor.test_source_tree_checks import ahead_commit, teammate_updates
from tests.fixtures import git, make_repo
from tests.install.conftest import clone, install, load, save, tools  # noqa: F401
from tests.uninstall.conftest import fallback_trash  # noqa: F401
from tests.update.conftest import push, update, upstream  # noqa: F401

WHERE_KEYS = {"edition", "scope", "root", "record", "skills", "settings", "hooks", "hookCommand", "instructions"}


@pytest.fixture
def status(run):
    def call(*args: str) -> dict:
        result = run("status", "--json", *args)
        assert result.exit_code == 0, result.stdout
        return json.loads(result.stdout)

    return call


def elsewhere(tmp_path: Path, monkeypatch) -> None:
    folder = tmp_path / "elsewhere"
    folder.mkdir(exist_ok=True)
    monkeypatch.chdir(folder)


@pytest.fixture
def here(installed, clone, upstream, tmp_path, monkeypatch):  # noqa: F811
    """Both editions in User scope at v0.1.0, run from outside any repository, with the network a local bare repo."""
    github(clone, tmp_path)
    elsewhere(tmp_path, monkeypatch)
    return installed


def states(out: dict) -> dict[str, str | None]:
    return {name: (found or {}).get("state") for name, found in out["installs"].items()}


def has_ref(repo: Path, ref: str) -> bool:
    result = subprocess.run(["git", "rev-parse", "--verify", "-q", ref], cwd=repo, capture_output=True, check=False)
    return result.returncode == 0


# The installs that apply here, as version --json named them before


def test_no_install(status, home, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    out = status()
    assert out["installs"] == {"claude": None, "codex": None}
    assert out["clone"] == {"path": str(home / ".daily-dev" / "repo"), "exists": False, "repoMode": None}
    assert out["warnings"] == []


def test_no_install_text(run, home, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    lines = run("status").stdout.splitlines()
    assert lines[:2] == ["Claude Code: not installed here", "Codex: not installed here"]
    assert lines[3] == f"clone: {home / '.daily-dev/repo'} does not exist"


def test_names_the_install_that_applies_here(status, home, tmp_path, monkeypatch):
    dd = home / ".daily-dev"
    (dd / "projects").mkdir(parents=True)
    (dd / "repo").mkdir()
    sha = "a" * 40
    (dd / "config.json").write_text(
        json.dumps({"repoMode": "fork", "claude": {"ref": sha}, "codex": {"ref": sha}}), encoding="utf-8"
    )
    repo = make_repo(tmp_path / "project")
    (dd / "projects" / "p.json").write_text(json.dumps({"claude": {"root": str(repo)}}), encoding="utf-8")
    monkeypatch.chdir(repo)
    out = status()
    claude, codex = out["installs"]["claude"], out["installs"]["codex"]
    assert (claude["scope"], claude["root"], claude["skills"]) == (
        "repository",
        str(repo),
        str(repo / ".claude/skills"),
    )
    assert (codex["scope"], codex["root"], codex["record"]) == ("user", None, str(dd / "config.json"))
    assert out["clone"] == {"path": str(dd / "repo"), "exists": True, "repoMode": "fork"}
    # A record without a ref, and a ref the clone lacks, are no crash.
    assert (claude["ref"], claude["version"]) == (None, None)
    assert (codex["ref"], codex["version"]) == (sha, None)

    monkeypatch.chdir(tmp_path)
    assert status()["installs"]["claude"]["scope"] == "user"


def test_survives_malformed_records(status, home, tmp_path, monkeypatch):
    dd = home / ".daily-dev"
    (dd / "projects").mkdir(parents=True)
    (dd / "config.json").write_text("{not json", encoding="utf-8")
    (dd / "projects" / "bad.json").write_text("[1]", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    out = status()
    assert out["installs"] == {"claude": None, "codex": None}
    assert out["clone"]["repoMode"] is None
    assert len(out["warnings"]) == 2, "each malformed record is named, so skills fall back to the manual lookup"


@pytest.mark.parametrize("broken", ["config-dir", "record-dir", "config-unreadable"])
def test_survives_unreadable_records(run, home, tmp_path, monkeypatch, broken):
    dd = home / ".daily-dev"
    (dd / "projects").mkdir(parents=True)
    if broken == "config-dir":
        (dd / "config.json").mkdir()
    elif broken == "record-dir":
        (dd / "config.json").write_text(json.dumps({"claude": {"ref": "a" * 40}}), encoding="utf-8")
        (dd / "projects" / "p.json").mkdir()
    else:
        (dd / "config.json").write_text("{}", encoding="utf-8")
        (dd / "config.json").chmod(0)
    monkeypatch.chdir(tmp_path)
    try:
        result = run("status", "--json")
    finally:
        if (dd / "config.json").is_file():
            (dd / "config.json").chmod(0o600)
    assert result.exit_code == 0
    out = json.loads(result.stdout)
    assert out["ok"] is True
    assert out["installs"] == {"claude": None, "codex": None}
    if broken != "config-unreadable" or os.geteuid() != 0:
        assert out["warnings"]


def test_survives_a_deleted_working_folder(status, home, tmp_path, monkeypatch):
    gone = tmp_path / "gone"
    gone.mkdir()
    monkeypatch.chdir(gone)
    gone.rmdir()
    out = status()
    assert out["installs"] == {"claude": None, "codex": None}
    assert any("current folder" in w for w in out["warnings"])


def test_a_record_that_does_not_validate_is_named(status, home, tmp_path, monkeypatch):
    dd = home / ".daily-dev"
    dd.mkdir()
    (dd / "config.json").write_text(json.dumps({"claude": {"ref": "a" * 40, "configVersion": "x"}}), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    out = status()
    assert out["installs"]["claude"]["scope"] == "user"
    assert any("does not validate" in w for w in out["warnings"])
    assert out["installs"]["claude"]["state"] == RED


# Colors


def test_green(here, status, home):
    out = status()
    assert states(out) == {"claude": GREEN, "codex": GREEN}
    claude = out["installs"]["claude"]
    assert claude["version"] == "0.1.0" and claude["ref"] == load(home / ".daily-dev/config.json")["claude"]["ref"]
    assert out["warnings"] == []


def test_a_tag_off_the_default_branch_stays_green(here, status, home):
    out = status("--online")
    assert "v0.9.0" in git(home / ".daily-dev/repo", "for-each-ref", "refs/daily-dev/tags"), (
        "the off-main tag is fetched"
    )
    assert states(out) == {"claude": GREEN, "codex": GREEN}, "and is no newer release"


def test_the_json_shape(here, status):
    out = status()
    assert set(out) == {"ok", "changes", "questions", "warnings", "problems", "installs", "clone", "cli"}
    assert out["ok"] is True and out["cli"]["version"]
    assert set(out["clone"]) == {"path", "exists", "repoMode"}
    for found in out["installs"].values():
        assert set(found) == WHERE_KEYS | {"ref", "version", "state", "reasons"}
        assert found["reasons"] == [], "a green install has no reasons"


def test_the_text_lines(here, run, home):
    result = run("status")
    assert result.exit_code == 0
    lines = result.stdout.splitlines()
    assert lines[:2] == ["Claude Code: User scope, release 0.1.0, green", "Codex: User scope, release 0.1.0, green"]
    assert lines[2].startswith("daily-dev ")
    assert lines[3] == f"clone: {home / '.daily-dev/repo'}, mode clone"


def test_yellow_for_an_older_release_once_fetched(here, status, push, clone):  # noqa: F811
    push(lambda w: (w / "NEWS").write_text("later\n", encoding="utf-8"), "a later release")
    assert states(status()) == {"claude": GREEN, "codex": GREEN}, "without --online, the tags as last fetched"
    assert not has_ref(clone, "refs/daily-dev/tags/v0.1.1"), "status never fetches without --online"
    out = status("--online")
    assert states(out) == {"claude": YELLOW, "codex": YELLOW}
    assert out["installs"]["claude"]["version"] == "0.1.0"
    assert has_ref(clone, "refs/daily-dev/tags/v0.1.1"), "fetched through url.insteadOf from the local bare remote"
    assert not has_ref(clone, "refs/tags/v0.1.1"), "into the release namespace only, never with --tags"


def test_yellow_for_a_pending_migration(here, status, home):
    config = home / ".daily-dev/config.json"
    rec = load(config)
    rec["claude"]["configVersion"] = 11  # before the migration that records the ref
    save(config, rec)
    assert states(status()) == {"claude": YELLOW, "codex": GREEN}


def test_yellow_for_a_record_an_earlier_daily_dev_wrote(here, status, run, home):
    config = home / ".daily-dev/config.json"
    rec = load(config)
    rec["codex"]["lastUpdateHead"] = rec["codex"].pop("ref")
    save(config, rec)
    out = status()
    assert states(out) == {"claude": GREEN, "codex": YELLOW}
    codex = out["installs"]["codex"]
    # Its commit is unknown until update migrates the record, so it is not at the newest release either.
    assert codex["ref"] is None and codex["reasons"] == ["update.migrations", "release.behind"]
    result = run("doctor", "--json")
    found = [f for f in json.loads(result.stdout)["findings"] if f["id"] == "update.migrations"]
    assert len(found) == 1 and "lastUpdateHead" in found[0]["message"] and found[0]["fix"] == "update"


def test_yellow_for_a_claude_record_with_its_keys_at_the_top_level(here, status, run, home):
    config = home / ".daily-dev/config.json"
    rec = load(config)
    claude = rec.pop("claude")
    rec.update(lastUpdateHead=claude["ref"], excludeSkills=claude.get("excludeSkills", []), configVersion=2)
    save(config, rec)
    out = status()
    assert states(out) == {"claude": YELLOW, "codex": GREEN}
    assert out["installs"]["claude"]["reasons"] == ["update.migrations", "release.behind"]
    result = run("doctor", "--json")
    found = [f for f in json.loads(result.stdout)["findings"] if f["id"] == "update.migrations"]
    assert len(found) == 1 and "lastUpdateHead" in found[0]["message"] and found[0]["install"].startswith("Claude")
    assert not any(f["id"] == "install.none" for f in json.loads(result.stdout)["findings"])


@pytest.mark.usefixtures("upstream", "machine")
def test_yellow_for_an_install_updated_elsewhere(clone, push, install, tmp_path, monkeypatch, status, run):  # noqa: F811
    root = make_repo(tmp_path / "team")
    answers = {**FULL, "claude.skillsTracked": "commit", "claude.instructions": "CLAUDE.md"}
    code, out = install("--edition", "claude", "--scope", "repository", "--root", str(root), "--yes", answers=answers)
    assert code == 0, out
    github(clone, tmp_path)
    monkeypatch.chdir(root)
    assert states(status())["claude"] == GREEN
    teammate_updates(clone, root, push)
    doctor = json.loads(run("doctor", "--json").stdout)
    [found] = [f for f in doctor["findings"] if f["id"] == "update.elsewhere"]
    assert found["message"].startswith("updated elsewhere: ")
    assert "updated elsewhere: " in run("doctor").stdout
    out = status()
    assert out["installs"]["claude"]["state"] == YELLOW and out["installs"]["codex"] is None
    assert "update.elsewhere" in out["installs"]["claude"]["reasons"]
    assert "update.elsewhere" in lines(run)[0]


def test_red_for_a_deleted_skill_and_still_exit_0(here, run, home):
    shutil.rmtree(home / ".claude/skills/dd-help")
    result = run("status", "--json")
    assert result.exit_code == 0
    out = json.loads(result.stdout)
    assert states(out) == {"claude": RED, "codex": GREEN}
    assert out["ok"] is True and out["problems"] == []


def test_a_clone_ahead_of_ref_is_never_red(here, status, clone):  # noqa: F811
    ahead_commit(clone)
    out = status()
    assert states(out) == {"claude": GREEN, "codex": GREEN}
    assert out["installs"]["claude"]["version"] == "0.1.0"


def test_an_install_ahead_of_the_latest_release(here, status, push, update, run):  # noqa: F811
    ahead = push(lambda w: (w / "NEWS").write_text("later\n", encoding="utf-8"), "unreleased", tag=None)
    code, out = update("--yes", "--to", ahead)
    assert code == 0, out
    out = status()
    assert out["installs"]["claude"]["ref"] == ahead and out["installs"]["claude"]["version"] is None
    assert states(out)["claude"] == GREEN, out
    assert "ahead of the latest release" in run("status").stdout


def test_a_record_migrated_ahead_of_every_release_stays_there_and_shows_green(
    here,
    status,
    push,  # noqa: F811
    update,  # noqa: F811
    run,
    home,
    clone,  # noqa: F811
):
    ahead = push(lambda w: (w / "NEWS").write_text("later\n", encoding="utf-8"), "unreleased", tag=None)
    git(clone, "fetch", "-q", "--no-tags", "origin")
    config = home / ".daily-dev/config.json"
    rec = load(config)
    rec["claude"]["lastUpdateHead"] = ahead  # an earlier daily-dev recorded a commit no release contains
    del rec["claude"]["ref"], rec["claude"]["installed"]
    rec["claude"]["configVersion"] = 11  # before the migration that records the ref
    save(config, rec)
    assert states(status())["claude"] == YELLOW, "behind until update migrates it"
    code, out = update("--yes")
    assert code == 0, out
    migrated = load(config)["claude"]
    assert migrated["ref"] == ahead and "lastUpdateHead" not in migrated, "never moved back to an older release"
    out = status()
    assert (out["installs"]["claude"]["state"], out["installs"]["claude"]["version"]) == (GREEN, None), out
    assert "ahead of the latest release, green" in lines(run)[0]


@pytest.mark.usefixtures("upstream", "machine")
def test_link_mode_follows_the_clone(home, clone, install, tmp_path, monkeypatch, run, status):  # noqa: F811
    save(home / ".daily-dev/config.json", {"repoMode": "source"})
    answers = {**FULL, "repoMode": "source", "claude.skillMode": "link"}
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=answers)
    assert code == 0, out["problems"]
    github(clone, tmp_path)
    elsewhere(tmp_path, monkeypatch)
    (clone / "NEWS").write_text("a maintainer's own commit\n", encoding="utf-8")
    git(clone, "add", "NEWS")
    git(clone, "commit", "-q", "-m", "mine")
    out = status()
    claude = out["installs"]["claude"]
    assert claude["ref"] == git(clone, "rev-parse", "HEAD") and claude["state"] == GREEN, out
    assert "Claude Code: User scope, linked, " in run("status").stdout


# Read-only


def snapshot(root: Path) -> dict[str, tuple]:
    """Every file, folder, and link under ``root``, with its content hash and modification time; the stub
    executables' call logs, which the tests write, are left out."""
    out: dict[str, tuple] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for name in dirnames + filenames:
            path = Path(dirpath) / name
            if name.endswith("-calls.log"):
                continue
            info = path.lstat()
            if path.is_symlink():
                out[str(path)] = ("link", str(path.readlink()))
            elif path.is_file():
                out[str(path)] = ("file", info.st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest())
            else:
                out[str(path)] = ("dir",)
    return out


def test_status_writes_nothing(here, run, home, tmp_path):
    shutil.rmtree(home / ".claude/skills/dd-help")  # a red install, which doctor would repair, stays as it is
    before = snapshot(tmp_path)
    assert run("status").exit_code == 0
    assert run("status", "--json").exit_code == 0
    assert snapshot(tmp_path) == before


def test_status_with_no_source_tree_writes_only_the_cache(here, run, home, tmp_path):
    """The source tree at the install's ref is cached under ~/.daily-dev/trees/ as doctor caches it (an open
    question for status); nothing else is written."""
    trees = home / ".daily-dev/trees"
    shutil.rmtree(trees)
    before = snapshot(tmp_path)
    assert run("status", "--json").exit_code == 0
    after = snapshot(tmp_path)
    changed = {p for p in set(before) | set(after) if before.get(p) != after.get(p)}
    assert changed and all(Path(p).is_relative_to(trees) for p in changed), changed


@pytest.mark.parametrize("flag", ["--dry-run", "--all"])
def test_status_takes_no_dry_run_or_all(run, home, tmp_path, monkeypatch, flag):
    monkeypatch.chdir(tmp_path)
    result = run("status", flag, "--json")
    assert result.exit_code == 2 and json.loads(result.stdout)["problems"][0]["code"] == "usage"


# Why an install is red: its own problems, its edition's, or the ones every install shares


def lines(run) -> list[str]:
    result = run("status")
    assert result.exit_code == 0
    return result.stdout.splitlines()


def test_an_invalid_record_is_red_and_says_so(here, status, run, home):
    config = home / ".daily-dev/config.json"
    rec = load(config)
    rec["oracle"] = {"chatgptUrl": 5}  # a field doctor never reads, so only the validation decides
    save(config, rec)
    out = status()
    assert states(out) == {"claude": RED, "codex": RED}
    assert any("does not validate" in w for w in out["warnings"]), "skills still take their fallback"
    for found in out["installs"].values():
        assert found["reasons"][0] == "record.invalid", "the JSON reasons name it as the text line does"
    assert "record.invalid" in lines(run)[0]


def test_a_missing_peer_cli_reds_only_its_edition(here, status, run, monkeypatch):
    from daily_dev.ops import prereqs

    real = prereqs.shutil.which
    monkeypatch.setattr(prereqs.shutil, "which", lambda name, *a, **k: None if name == "codex" else real(name, *a, **k))
    out = status()
    assert states(out) == {"claude": RED, "codex": GREEN}, "codex is Claude Code's peer-review CLI"
    text = lines(run)
    assert "prereqs.missing" in text[0] and text[1].endswith(", green")


def test_a_shared_remote_problem_reds_every_install(here, status, run, clone):  # noqa: F811
    git(clone, "remote", "set-url", "origin", "https://github.com/someone/else.git")
    out = status()
    assert states(out) == {"claude": RED, "codex": RED}
    assert all("clone.remote" in line for line in lines(run)[:2])


def test_a_changed_user_copy_of_the_resolver_reds_every_install(here, status, run, home):
    schema = home / ".daily-dev/bin/config.schema.json"
    schema.write_text(schema.read_text(encoding="utf-8") + "\n", encoding="utf-8")  # still a working resolver
    out = status()
    assert states(out) == {"claude": RED, "codex": RED}
    assert all("resolver.user" in line for line in lines(run)[:2])
    assert out["installs"]["codex"]["reasons"] == ["resolver.user"]


def test_a_missing_clone_reds_every_install(here, status, run, home, tmp_path):
    shutil.move(home / ".daily-dev/repo", tmp_path / "moved-clone")
    out = status()
    assert states(out) == {"claude": RED, "codex": RED}
    assert out["installs"]["claude"]["reasons"] == ["clone.missing"]
    assert all("clone.missing" in line for line in lines(run)[:2])


def test_a_clone_that_is_no_git_repository_reds_every_install(here, status, run, home, tmp_path):
    shutil.move(home / ".daily-dev/repo", tmp_path / "moved-clone")
    (home / ".daily-dev/repo").mkdir()
    out = status()
    assert states(out) == {"claude": RED, "codex": RED}
    assert out["installs"]["codex"]["reasons"] == ["clone.invalid"]
    assert all("clone.invalid" in line for line in lines(run)[:2])


def test_a_consent_fix_is_red(here, status, run, home):
    config = home / ".daily-dev/config.json"
    rec = load(config)
    rec["settings"] = {"peerReview": {"mode": "sometimes"}}
    save(config, rec)
    assert states(status()) == {"claude": RED, "codex": RED}
    assert "settings.invalid" in lines(run)[0]


def test_a_crash_in_one_installs_checks_reds_only_that_install(here, status, run, monkeypatch):
    from daily_dev.doctor import checks

    real = checks.Doctor._edition_notes

    def notes(self, ctx, label):
        if ctx.edition.name == "claude":
            raise RuntimeError("boom")
        return real(self, ctx, label)

    monkeypatch.setattr(checks.Doctor, "_edition_notes", notes)
    assert states(status()) == {"claude": RED, "codex": GREEN}
    assert "doctor.error" in lines(run)[0]


def test_yellow_for_an_untagged_older_commit(here, status, run, push, update):  # noqa: F811
    older = push(lambda w: (w / "NEWS").write_text("later\n", encoding="utf-8"), "unreleased", tag=None)
    push(lambda w: (w / "NEWS").write_text("released\n", encoding="utf-8"), "a later release")
    code, out = update("--yes", "--to", older)
    assert code == 0, out
    out = status()
    claude = out["installs"]["claude"]
    assert (claude["ref"], claude["version"], claude["state"]) == (older, None, YELLOW)
    assert f"ref {older[:12]}, yellow (update.release" in lines(run)[0]


def test_incomplete_records_are_never_red(here, status, home):
    config = home / ".daily-dev/config.json"
    rec = load(config)
    del rec["claude"]["installed"]
    rec["codex"]["ref"] = "1" * 40  # a ref the clone lacks
    save(config, rec)
    out = status()
    assert out["installs"]["claude"]["state"] == GREEN
    assert out["installs"]["codex"]["state"] == YELLOW and out["installs"]["codex"]["version"] is None


def test_status_online_with_the_remote_out_of_reach(here, run, tmp_path):
    (tmp_path / "github.com/AndreHahm/daily-dev.git").unlink()
    result = run("status", "--online", "--json")
    assert result.exit_code == 0
    out = json.loads(result.stdout)
    assert states(out) == {"claude": GREEN, "codex": GREEN}
    [warning] = out["warnings"]
    assert "could not fetch the releases" in warning and "\n" not in warning


def test_reasons_in_json_match_the_text(here, status, run, home):
    shutil.rmtree(home / ".claude/skills/dd-help")
    config = home / ".daily-dev/config.json"
    rec = load(config)
    rec["codex"]["configVersion"] = EDITIONS["codex"].config_version - 1
    save(config, rec)
    out = status()
    claude, codex = out["installs"]["claude"], out["installs"]["codex"]
    assert (claude["state"], claude["reasons"]) == (RED, ["skills.missing"])
    assert (codex["state"], codex["reasons"]) == (YELLOW, ["update.migrations"])
    text = lines(run)
    assert "red (skills.missing;" in text[0] and "yellow (update.migrations;" in text[1]


def test_a_ref_the_clone_lacks_gives_a_stable_reason(here, status):
    config = here / ".daily-dev/config.json"
    rec = load(config)
    rec["codex"]["ref"] = "1" * 40
    save(config, rec)
    codex = status()["installs"]["codex"]
    assert (codex["state"], codex["reasons"]) == (YELLOW, ["release.behind"])
