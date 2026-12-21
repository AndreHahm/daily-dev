"""Install records name the commit an install is at (``ref``) and what it installed, in every way they are written.

The release version is derived from ``ref`` and the release tags. A record from before, which names its commit
``lastUpdateHead``, is migrated by the next update. Every other command still finds it, reads no commit from it,
and points to update.
"""

import json
import shutil
import tarfile
from pathlib import Path

import pytest
from pydantic import ValidationError

from daily_dev.core import gitops, records, releases, source_tree, target
from daily_dev.core.editions import EDITIONS, Scope
from daily_dev.core.result import Refused
from daily_dev.core.target import InstallTarget
from daily_dev.ops import record
from daily_dev.ops.base import Context, Workspace
from daily_dev.update import apply, plan
from tests.doctor.conftest import point_at_upstream
from tests.fixtures import git, make_repo
from tests.uninstall.conftest import snapshot_tree
from tests.update.conftest import FULL, config, load, migrate, save

STATE = ".daily-dev/update-state.json"
SKILLS = {"claude": ".claude/skills", "codex": ".agents/skills"}
TITLE = "Record the install's ref and what it installed"
RECORD_REF = {"claude": 12, "codex": 8}  # the version of the migration these tests cover


def ref_step(out, edition: str = "claude") -> dict:
    """The record-the-ref migration's step; later migrations may follow it."""
    (found,) = [s for s in out.steps if s["version"] == RECORD_REF[edition]]
    return found


def installed(install, home: Path, *args: str) -> dict:
    code, out = install("--edition", "all", "--yes", *(args or ("--scope", "user")), answers=FULL)
    assert code == 0, out
    return out


def to_legacy(path: Path, edition: str, *, ref: str | None = None) -> dict:
    """Turn a record into one an earlier daily-dev wrote: ``lastUpdateHead``, no ``installed``, one version back."""
    data = load(path)
    obj = data[edition]
    head = obj.pop("ref")
    obj.pop("installed")
    obj["lastUpdateHead"] = ref or head
    obj["configVersion"] = RECORD_REF[edition] - 1
    save(path, data)
    return obj


def test_a_fresh_install_records_its_ref_and_what_it_installed(home, install, clone):
    installed(install, home)
    head = git(clone, "rev-parse", "HEAD")
    for edition in ("claude", "codex"):
        rec = load(config(home))[edition]
        assert rec["ref"] == head and "lastUpdateHead" not in rec
        assert rec["installed"]["skills"] == sorted(
            p.name for p in (home / SKILLS[edition]).iterdir() if p.name.startswith("dd-")
        )
        assert rec["installed"]["sections"], "the instruction sections install wrote"
        instructions = Path(rec["installed"]["sections"][0]["file"])
        for section in rec["installed"]["sections"]:
            assert f"# {section['title']}\n" in instructions.read_text(encoding="utf-8")


def test_the_version_is_derived_from_the_ref(home, upstream, install, update, push, clone):
    installed(install, home)
    head = git(clone, "rev-parse", "HEAD")
    git(clone, "tag", "v0.1.1", head)
    git(clone, "push", "-q", "origin", "refs/tags/v0.1.1")
    git(clone, "tag", "-d", "v0.1.1")
    releases.fetch(clone, "origin")
    git(clone, "fetch", "-q", "--no-tags", "origin")
    ref = load(config(home))["claude"]["ref"]
    assert releases.version_of(clone, ref, "origin", "main") == "0.1.1"  # a tagged commit
    assert "version" not in load(config(home))["claude"]  # derived, never stored

    def add_skill(work: Path) -> None:
        (work / "claude/skills/dd-new").mkdir()
        (work / "claude/skills/dd-new/SKILL.md").write_text("---\nname: dd-new\n---\n", encoding="utf-8")

    newer = push(add_skill, "new skill", tag="v0.2.0")
    code, out = update("--yes")
    assert code == 0, out
    assert out["targets"][0]["ref"] == head  # the update's plan names the ref the install was at
    rec = load(config(home))["claude"]
    assert rec["ref"] == newer and "dd-new" in rec["installed"]["skills"]
    assert releases.version_of(clone, rec["ref"], "origin", "main") == "0.2.0"
    untagged = push(lambda w: (w / "claude/NEWS").write_text("x\n", encoding="utf-8"), tag=None)
    git(clone, "fetch", "-q", "--no-tags", "origin")
    assert releases.version_of(clone, untagged, "origin", "main") is None  # an untagged commit


@pytest.mark.parametrize("edition", ["claude", "codex"])
def test_the_migration_converts_a_user_record_from_the_source_tree_at_its_ref(home, install, clone, edition):
    installed(install, home)
    head = git(clone, "rev-parse", "HEAD")
    before = load(config(home))[edition]["installed"]
    kept = [n for n in before["skills"] if n != "dd-config"]
    to_legacy(config(home), edition)
    folder = home / SKILLS[edition]
    shutil.rmtree(folder / "dd-config")  # the user removed one; only what the folder still holds counts
    # The clone moved on: a skill added after the ref, which the user also has, is not the install's.
    (clone / edition / "skills/dd-later").mkdir()
    (clone / edition / "skills/dd-later/SKILL.md").write_text("x\n", encoding="utf-8")
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "-m", "later")
    (folder / "dd-later").mkdir()
    out, _ = migrate(home, clone, edition, {})
    assert out.blocked is None and ref_step(out, edition) == {
        "version": RECORD_REF[edition],
        "title": TITLE,
        "status": "run",
    }
    rec = load(config(home))[edition]
    assert rec["ref"] == head and "lastUpdateHead" not in rec
    assert rec["installed"] == {"skills": kept, "sections": before["sections"]} and "dd-help" in kept
    assert (home / ".daily-dev/trees" / head / edition / "skills/dd-help/SKILL.md").is_file()


@pytest.mark.parametrize("edition", ["claude", "codex"])
def test_the_migration_converts_a_repository_record(home, install, clone, edition):
    root = make_repo(home / "work")
    installed(install, home, "--scope", "repository", "--root", str(root))
    record = target.find_record(home, root).path
    head = git(clone, "rev-parse", "HEAD")
    expected = load(record)[edition]["installed"]
    to_legacy(record, edition)
    ws = Workspace(home)
    t = InstallTarget(EDITIONS[edition], Scope.repository, home, record, root)
    out = plan.migrate(Context(ws, t, clone, {}, "clone"), head)
    ws.apply()
    assert ref_step(out, edition)["status"] == "run"
    assert all(s["status"] == "skipped" for s in out.steps if s["version"] != RECORD_REF[edition])
    rec = load(record)[edition]
    assert rec["ref"] == head and "lastUpdateHead" not in rec and rec["installed"] == expected
    assert rec["configVersion"] == EDITIONS[edition].config_version


def test_the_migration_keeps_going_when_the_clone_lacks_the_commit(home, upstream, install, update, clone):
    installed(install, home)
    missing = "1" * 40
    to_legacy(config(home), "claude", ref=missing)
    out, _ = migrate(home, clone, "claude", {}, dry_run=True)
    assert out.blocked is None and ref_step(out)["status"] == "run"
    rec = load(config(home))["claude"]
    assert rec["lastUpdateHead"] == missing  # a dry run writes nothing
    code, out = update("--dry-run", "--yes")
    assert code == 0, out
    (claude, _) = out["targets"]
    assert claude["status"] == "outdated" and claude["ref"] == missing
    assert any("does not have" in w for w in out["warnings"])
    code, out = update("--yes")
    assert code == 0, out
    rec = load(config(home))["claude"]
    assert rec["ref"] == git(clone, "rev-parse", "HEAD") and "lastUpdateHead" not in rec
    assert rec["installed"]["skills"]


def test_a_migration_without_the_commit_leaves_installed_unset(home, clone):
    save(config(home), {"repoMode": "clone", "claude": {"lastUpdateHead": "1" * 40, "configVersion": 11}})
    out, _ = migrate(home, clone, "claude", {})
    assert out.blocked is None
    rec = load(config(home))["claude"]
    assert rec == {"configVersion": EDITIONS["claude"].config_version, "ref": "1" * 40}


def _cli_release(work: Path) -> None:
    (work / "cli").mkdir(exist_ok=True)
    (work / "cli/constraints.txt").write_text("\n", encoding="utf-8")
    (work / "cli/CHANGED").write_text("new\n", encoding="utf-8")


def test_update_continue_after_a_hand_over_finds_a_record_not_migrated_yet(
    home, upstream, install, update, push, run, monkeypatch
):
    installed(install, home)
    to_legacy(config(home), "claude")
    to_legacy(config(home), "codex")
    head = push(_cli_release, "cli")
    monkeypatch.setattr(apply, "reexec", lambda as_json: None)
    result = run("update", "--json", "--yes", "--allow-self-update")
    assert load(home / STATE)["completed"] == ["clone", "selfUpdate"], result.stdout
    assert "lastUpdateHead" in load(config(home))["claude"]  # handed over before any install changed
    code, out = update("--continue")
    assert code == 0, out
    for edition in ("claude", "codex"):
        rec = load(config(home))[edition]
        assert rec["ref"] == head and "lastUpdateHead" not in rec and rec["installed"]["skills"]


def test_discovery_sees_records_with_either_key(home, run):
    save(config(home), {"repoMode": "clone", "claude": {"ref": "a" * 40}, "codex": {"lastUpdateHead": "b" * 40}})
    found = target.installs(home)
    assert [(t.edition.name, t.scope) for t in found] == [("claude", Scope.user), ("codex", Scope.user)]
    for edition in EDITIONS.values():
        assert target.active(edition, home, home=home) is not None
        assert target.scope_conflicts(edition, Scope.repository, set(), home=home)
    assert plan.targets(home).warnings == []


def test_other_commands_point_a_record_not_migrated_yet_to_update(home, install, run, clone):
    installed(install, home)
    to_legacy(config(home), "codex")
    before = config(home).read_bytes()
    code, out = install("--edition", "codex", "--scope", "user", "--yes", answers=FULL)
    assert code == 3 and out["problems"][0]["code"] == "missing-ref", out
    assert "lastUpdateHead" in out["problems"][0]["message"]
    assert "daily-dev update" in out["problems"][0]["message"]
    assert config(home).read_bytes() == before, "install never takes the fresh path over it"
    result = run("repair", "--json", "--yes")
    assert config(home).read_bytes() == before, result.stdout
    result = run("contribute", "status", "--edition", "codex", "--json")
    warnings = json.loads(result.stdout)["warnings"]
    assert any("lastUpdateHead" in w and "daily-dev update" in w for w in warnings), result.stdout


def test_repair_reports_a_record_not_migrated_yet_as_update_migrations_and_changes_nothing(home, install, run, clone):
    installed(install, home)
    point_at_upstream(clone)  # so no clone.remote problem decides the exit code
    to_legacy(config(home), "codex")
    before = snapshot_tree(home, skip=(home / ".daily-dev/trees",))
    result = run("repair", "--json", "--yes")
    out = json.loads(result.stdout)
    problems = [(f["id"], f["fix"], f["install"]) for f in out["findings"] if f["severity"] == "problem"]
    assert problems == [("update.migrations", "update", "Codex, User scope")], out["findings"]
    assert result.exit_code == 1, "the update.migrations problem is left to update"
    assert out["problems"] == [] and out["fixed"] == [], "no missing-ref refusal, and nothing repaired"
    assert snapshot_tree(home, skip=(home / ".daily-dev/trees",)) == before


def test_other_commands_point_a_top_level_claude_record_to_update(home, install, run, clone):
    installed(install, home)
    data = load(config(home))
    claude = data.pop("claude")
    data.update(lastUpdateHead=claude["ref"], excludeSkills=[], configVersion=2)
    save(config(home), data)
    before = config(home).read_bytes()
    assert [(t.edition.name, t.scope) for t in target.installs(home)] == [("claude", Scope.user), ("codex", Scope.user)]
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=FULL)
    assert code == 3 and out["problems"][0]["code"] == "missing-ref", out
    assert "lastUpdateHead" in out["problems"][0]["message"] and "daily-dev update" in out["problems"][0]["message"]
    assert config(home).read_bytes() == before
    result = run("contribute", "status", "--edition", "claude", "--json")
    warnings = json.loads(result.stdout)["warnings"]
    assert any("lastUpdateHead" in w and "daily-dev update" in w for w in warnings), result.stdout
    assert plan.targets(home).warnings == []
    result = run("update", "--yes", "--json")
    assert result.exit_code == 0, result.stdout
    rec = load(config(home))
    assert "lastUpdateHead" not in rec and rec["claude"]["ref"] == git(clone, "rev-parse", "HEAD")


def test_uninstall_of_a_top_level_claude_record_removes_its_keys(home, install, run, clone):
    installed(install, home)
    data = load(config(home))
    claude = data.pop("claude")
    data.update(lastUpdateHead=claude["ref"], excludeSkills=[], configVersion=2)
    save(config(home), data)
    result = run("uninstall", "--edition", "claude", "--scope", "user", "--yes", "--json")
    assert result.exit_code == 0, result.stdout
    data = load(config(home))
    assert sorted(data) == ["claude", "codex", "repoMode"], "the top-level keys went"
    assert records.claim_only(data["claude"]), "--yes kept the shared settings, so their claim stays"
    assert [t.edition.name for t in target.installs(home)] == ["codex"]


def test_a_skill_link_of_the_users_own_is_not_recorded_as_installed(home, install, clone, tmp_path):
    own = tmp_path / "my-help"
    own.mkdir()
    (own / "SKILL.md").write_text("mine\n", encoding="utf-8")
    folder = home / ".claude/skills"
    folder.mkdir(parents=True)
    (folder / "dd-help").symlink_to(own, target_is_directory=True)
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out
    assert any("kept existing link" in w for w in out["warnings"])
    skills = load(config(home))["claude"]["installed"]["skills"]
    assert "dd-help" not in skills and "dd-config" in skills
    # The same holds for what an update or the migration counts in the folder.
    ws = Workspace(home)
    t = InstallTarget(EDITIONS["claude"], Scope.user, home, config(home))
    assert "dd-help" not in record.installed(Context(ws, t, clone, {}, "clone"))["skills"]


def test_in_link_mode_a_real_folder_is_the_users_own(home, install, clone):
    installed(install, home)
    data = load(config(home))
    data["claude"]["linkSkills"] = True
    save(config(home), data)
    t = InstallTarget(EDITIONS["claude"], Scope.user, home, config(home))
    ctx = Context(Workspace(home), t, clone, {}, "clone")
    assert (home / ".claude/skills/dd-help").is_dir()
    assert "dd-help" not in record.installed(ctx)["skills"]
    (home / ".claude/skills/dd-config").rename(home / "moved")
    (home / ".claude/skills/dd-config").symlink_to(clone / "claude/skills/dd-config", target_is_directory=True)
    assert record.installed(ctx)["skills"] == ["dd-config"]  # a link into the clone is Daily-Dev's


def test_an_update_prunes_the_tree_the_migration_read(home, upstream, install, update, push, clone):
    installed(install, home)
    old = git(clone, "rev-parse", "HEAD")
    to_legacy(config(home), "claude")
    to_legacy(config(home), "codex")
    head = push(lambda w: (w / "claude/NEWS").write_text("x\n", encoding="utf-8"), "news")
    code, out = update("--yes")
    assert code == 0, out
    assert load(config(home))["claude"]["ref"] == head
    trees = home / ".daily-dev/trees"
    left = sorted(p.name for p in trees.iterdir()) if trees.is_dir() else []
    assert old not in left and len(left) <= 3


@pytest.mark.parametrize(
    "error",
    [
        Refused("linked tree"),
        gitops.GitError("archive failed"),
        tarfile.FilterError("bad member"),
        OSError("disk full"),
    ],
    ids=["refused", "git", "tar-filter", "os"],
)
def test_a_failed_extraction_does_not_stop_the_migration(home, install, clone, monkeypatch, error):
    installed(install, home)
    head = git(clone, "rev-parse", "HEAD")
    to_legacy(config(home), "claude")

    def fail(*_args, **_kwargs):
        raise error

    monkeypatch.setattr(source_tree, "extract", fail)
    out, ws = migrate(home, clone, "claude", {})
    assert out.blocked is None and ref_step(out)["status"] == "run"
    rec = load(config(home))["claude"]
    assert rec["ref"] == head and "installed" not in rec and "lastUpdateHead" not in rec
    assert any("could not extract the source tree" in w for w in ws.warnings)


def test_a_short_old_value_is_resolved_and_an_unknown_one_keeps_the_install_found(
    home, upstream, install, update, clone
):
    installed(install, home)
    head = git(clone, "rev-parse", "HEAD")
    to_legacy(config(home), "claude", ref=head[:12])
    to_legacy(config(home), "codex", ref="not-a-commit")
    out, ws = migrate(home, clone, "claude", {})
    assert load(config(home))["claude"]["ref"] == head  # resolved to the full commit id
    out, ws = migrate(home, clone, "codex", {})
    rec = load(config(home))["codex"]
    assert rec["lastUpdateHead"] == "not-a-commit" and "ref" not in rec
    assert any("names no commit" in w for w in ws.warnings)
    assert [t.edition.name for t in target.installs(home)] == ["claude", "codex"]  # still found
    code, out = update("--yes")
    assert code == 0, out
    rec = load(config(home))["codex"]
    assert rec["ref"] == head and "lastUpdateHead" not in rec and rec["installed"]["skills"]


def test_a_ref_that_is_no_full_commit_is_rejected_but_the_install_is_still_found(home):
    save(config(home), {"repoMode": "clone", "claude": {"ref": "main"}})
    with pytest.raises(ValidationError, match="not a full commit id"):
        records.load(config(home))
    assert [t.edition.name for t in target.installs(home)] == ["claude"]
