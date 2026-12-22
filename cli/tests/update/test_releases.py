"""``daily-dev update`` moves to releases: the trusted tag it pins, the major question, ``--to``, and link mode."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from daily_dev.core import source_tree, validate
from daily_dev.core.editions import EDITIONS
from daily_dev.core.validate import InvalidInput
from daily_dev.ops import self_install
from daily_dev.update import apply, state
from tests.conftest import INSTALLED_VERSION
from tests.fixtures import git
from tests.update.conftest import FULL, OFF_MAIN, config, load, off_main, save, snapshot_tree

STATE = ".daily-dev/update-state.json"
Change = Callable[[Path], None]
CHANGELOG = """# Changelog

## [1.0.0](https://example.invalid/compare/v0.1.1...v1.0.0) (2026-12-17)

### ⚠ BREAKING CHANGES

* the big change

## [0.1.1](https://example.invalid/compare/v0.1.0...v0.1.1) (2026-12-16)

* a small change
"""


def installed(install, home: Path, edition: str = "all") -> dict:
    code, out = install("--edition", edition, "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out
    return load(config(home))


def note(name: str) -> Change:
    def change(work: Path) -> None:
        (work / "claude" / name).write_text(f"{name}\n", encoding="utf-8")

    return change


def add_skill(name: str) -> Change:
    def change(work: Path) -> None:
        for edition in ("claude", "codex"):
            folder = work / edition / "skills" / name
            folder.mkdir(parents=True)
            (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: test\n---\n", encoding="utf-8")

    return change


def ahead_of_release(install, update, home: Path, ahead: str) -> None:
    """Both editions installed, then moved past the latest release to ``ahead``, an unreleased commit."""
    installed(install, home)
    code, out = update("--yes", "--to", ahead)
    assert code == 0, out
    assert refs(home) == (ahead, ahead)


def refs(home: Path) -> tuple[str, str]:
    c = load(config(home))
    return c["claude"]["ref"], c["codex"]["ref"]


def test_the_latest_release_is_chosen_and_newer_untagged_commits_are_ignored(home, upstream, install, update, push):
    installed(install, home)
    release = push(add_skill("dd-released"), "release")
    push(add_skill("dd-unreleased"), "unreleased", tag=None)
    code, out = update("--yes")
    assert code == 0, out
    assert (out["run"]["tag"], out["run"]["head"]) == ("v0.1.1", release)
    assert refs(home) == (release, release)
    assert (home / ".claude/skills/dd-released").is_dir()
    assert not (home / ".claude/skills/dd-unreleased").exists()


def test_a_tag_off_the_default_branch_is_ignored(home, upstream, install, update, push):
    installed(install, home)
    release = push(note("NEWS"), "release")
    off_main(upstream, "v0.1.99", "main")
    code, out = update("--yes")
    assert code == 0, out
    assert out["run"]["tag"] == "v0.1.1" and refs(home) == (release, release)
    assert out["run"]["tag"] not in ("v0.1.99", OFF_MAIN)


def test_an_install_ahead_of_every_release_stays_unchanged_and_nothing_is_trashed(
    home, upstream, install, update, push, clone
):
    ahead = push(add_skill("dd-unreleased"), "unreleased", tag=None)
    ahead_of_release(install, update, home, ahead)
    push(note("LATER"), "later", tag=None)
    before = snapshot_tree(home / ".claude")
    code, out = update("--yes")
    assert code == 0, out
    assert out["run"]["tag"] == "v0.1.0"
    assert [t["status"] for t in out["targets"]] == ["ahead", "ahead"]
    assert any("ahead of the latest release v0.1.0" in w for w in out["warnings"])
    assert out["changes"] == [] and refs(home) == (ahead, ahead)
    assert snapshot_tree(home / ".claude") == before
    assert not (home / ".local/share/Trash").exists()


def test_a_newer_major_is_asked_and_yes_stays(home, upstream, install, update, push):
    installed(install, home)
    minor = push(note("NEWS"), "minor")
    major = push(lambda w: (w / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8"), "major", tag="v1.0.0")
    code, out = update()
    assert code == 4, out
    (question,) = out["questions"]
    assert question["id"] == "crossMajor" and question["userOnly"] is True
    assert question["text"] == "Update to v1 (changelog below)?"
    newer = out["release"]["newer"]
    assert newer["tag"] == "v1.0.0" and len(newer["changelog"]) == 1
    assert "the big change" in newer["changelog"][0] and "a small change" not in newer["changelog"][0]
    assert not (home / STATE).exists()  # the pin is not chosen yet
    code, out = update("--yes")
    assert code == 0, out
    assert out["release"]["crossMajor"] == "stay" and refs(home) == (minor, minor)
    answers = {"crossMajor": "cross", "proceed": "update"}
    code, out = update(answers=answers)
    assert code == 4 and any("crossMajor" in w for w in out["warnings"])  # only the user may answer it
    code, out = update("--confirm-user-answers", answers=answers)
    assert code == 0, out
    assert out["run"]["tag"] == "v1.0.0" and refs(home) == (major, major)


def test_an_install_without_a_version_takes_the_major_of_the_release_before_it(
    home, upstream, install, update, push, clone
):
    push(note("NEWS"), "minor")
    push(note("MAJOR"), "major", tag="v1.0.0")
    ahead = push(note("UNRELEASED"), "unreleased", tag=None)
    ahead_of_release(install, update, home, ahead)
    release = push(note("PATCH"), "patch", tag="v1.0.1")
    code, out = update("--yes")
    assert code == 0, out
    assert out["run"]["tag"] == "v1.0.1" and out["release"].get("newer") is None
    assert refs(home) == (release, release)


def test_a_ref_the_clone_cannot_resolve_takes_the_latest_release_of_any_major(home, upstream, install, update, push):
    installed(install, home)
    c = load(config(home))
    c["claude"]["ref"] = c["codex"]["ref"] = "1" * 40
    save(config(home), c)
    push(note("NEWS"), "minor")
    major = push(note("MAJOR"), "major", tag="v1.0.0")
    code, out = update("--yes")
    assert code == 0, out
    assert out["run"]["tag"] == "v1.0.0" and out["release"].get("newer") is None
    assert refs(home) == (major, major)


def test_without_a_release_update_refuses_and_names_to(home, upstream, install, update):
    installed(install, home)
    git(upstream, "tag", "-d", "v0.1.0", OFF_MAIN)
    before = load(config(home))
    code, out = update("--yes")
    assert code == 3, out
    assert "no release" in out["problems"][0]["message"] and "--to" in out["problems"][0]["message"]
    assert load(config(home)) == before and not (home / STATE).exists()


def test_a_remote_out_of_reach_refuses_and_writes_nothing(home, upstream, install, update, clone, tmp_path):
    installed(install, home)
    git(clone, "remote", "set-head", "origin", "main")  # the default branch is known without the network
    git(clone, "remote", "set-url", "origin", str(tmp_path / "nowhere.git"))
    before = load(config(home))
    code, out = update("--yes")
    assert code == 3, out
    assert "could not fetch from origin" in out["problems"][0]["message"]
    assert load(config(home)) == before and not (home / STATE).exists()


def test_to_a_commit_on_the_default_branch(home, upstream, install, update, push):
    installed(install, home)
    push(note("NEWS"), "release")
    commit = push(add_skill("dd-unreleased"), "unreleased", tag=None)
    code, out = update("--yes", "--to", commit)
    assert code == 0, out
    assert (out["run"]["to"], out["run"]["head"], out["run"]["tag"]) == (commit, commit, None)
    assert refs(home) == (commit, commit) and (home / ".claude/skills/dd-unreleased").is_dir()


def test_to_a_release_tag(home, upstream, install, update, push):
    installed(install, home)
    release = push(note("NEWS"), "release")
    push(note("LATER"), "later")
    code, out = update("--yes", "--to", "v0.1.1")
    assert code == 0, out
    assert out["run"]["tag"] == "v0.1.1" and refs(home) == (release, release)


@pytest.mark.parametrize("off", ["sha", "tag"])
def test_to_a_commit_off_the_default_branch_asks_first(home, upstream, install, update, off):
    before = installed(install, home)["claude"]["ref"]
    side = git(upstream, "rev-parse", OFF_MAIN)
    ref = side if off == "sha" else OFF_MAIN
    code, out = update("--to", ref)
    assert code == 4 and [q["id"] for q in out["questions"]] == ["offBranch"]
    code, out = update("--yes", "--to", ref)  # --yes stops
    assert code == 0 and any("stopped before planning" in w for w in out["warnings"]), out
    assert refs(home) == (before, before) and not (home / STATE).exists()
    code, out = update("--to", ref, "--confirm-user-answers", answers={"offBranch": "update", "proceed": "update"})
    assert code == 0, out
    assert refs(home) == (side, side)


@pytest.mark.parametrize("ref", ["+refs/heads/x:refs/heads/main", "-x", "a:b", "x+y", "main..x", "x.lock", ""])
def test_a_to_that_is_no_ref_is_rejected_before_anything_runs(home, upstream, install, update, clone, ref):
    installed(install, home)
    main = git(clone, "rev-parse", "refs/heads/main")
    code, out = update("--yes", "--to", ref)
    assert code == 2 and out["problems"][0]["code"] == "usage", out
    assert "is not a commit id, a vX.Y.Z tag, or a ref name" in out["problems"][0]["message"]
    assert git(clone, "rev-parse", "refs/heads/main") == main
    assert git(clone, "for-each-ref", "refs/heads/x", "refs/daily-dev/to") == ""


def test_a_to_the_remote_lacks_refuses(home, upstream, install, update):
    installed(install, home)
    code, out = update("--yes", "--to", "no-such-branch")
    assert code == 3 and "cannot fetch no-such-branch" in out["problems"][0]["message"], out


@pytest.mark.parametrize("value", ["a" * 40, "v1.2.3", "main", "refs/heads/feature/x", "release-1"])
def test_validate_ref_accepts_commits_tags_and_ref_names(value, tmp_path):
    assert validate.ref(value, tmp_path) == value


@pytest.mark.parametrize("value", ["+main", "main:main", "-main", "a b", "main@{1}x..y"])
def test_validate_ref_rejects_refspecs_and_options(value, tmp_path):
    with pytest.raises(InvalidInput):
        validate.ref(value, tmp_path)


def test_a_resumed_run_uses_the_same_pin(home, upstream, install, update, push):
    installed(install, home)
    release = push(note("NEWS"), "release")
    code, out = update()
    assert code == 4 and "proceed" in {q["id"] for q in out["questions"]}
    saved = load(home / STATE)
    assert (saved["tag"], saved["head"]) == ("v0.1.1", release)
    newer = push(note("LATER"), "later")
    code, out = update("--to", newer, answers={"proceed": "update"})
    assert code == 3 and "--restart" in out["problems"][0]["message"]  # a different pin needs a new plan
    code, out = update(answers={"proceed": "update"})
    assert code == 0, out
    assert out["run"]["resumed"] is True and refs(home) == (release, release)


def test_a_run_state_from_before_the_releases_is_still_read(home):
    path = home / STATE
    path.parent.mkdir(parents=True, exist_ok=True)
    old = {"runId": "r", "remote": "origin", "branch": "main", "head": "a" * 40, "planHash": "h", "created": "c"}
    path.write_text(json.dumps({**old, "version": 1}), encoding="utf-8")
    loaded = state.load(home)
    assert loaded is not None and loaded.pinned.tag is None and loaded.pinned.branch_head == "a" * 40


def test_a_clone_ahead_of_the_tag_installs_the_hooks_and_sections_of_the_tag(
    home, upstream, install, update, push, clone
):
    installed(install, home)
    c = load(config(home))
    c["repoMode"] = "source"
    save(config(home), c)

    def release(work: Path) -> None:
        with (work / "claude/hooks/dd-secret-guard.sh").open("a", encoding="utf-8") as f:
            f.write("# a line of the release\n")
        with (work / "claude/ADDITIONS.md").open("a", encoding="utf-8") as f:
            f.write("\n## A Released Section\n\nReleased text.\n")

    tagged = push(release, "release")
    git(clone, "fetch", "-q", "origin")
    git(clone, "merge", "-q", "--ff-only", "origin/main")
    with (clone / "claude/hooks/dd-secret-guard.sh").open("a", encoding="utf-8") as f:
        f.write("# a line only the clone's HEAD has\n")
    with (clone / "claude/ADDITIONS.md").open("a", encoding="utf-8") as f:
        f.write("\n## A Section Only At HEAD\n\nUnreleased text.\n")
    git(clone, "add", "-A")
    git(clone, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "local work")
    head = git(clone, "rev-parse", "HEAD")
    code, out = update("--yes")
    assert code == 0, out
    hook = (home / ".daily-dev/hooks/claude/dd-secret-guard.sh").read_text(encoding="utf-8")
    assert "a line of the release" in hook and "only the clone's HEAD" not in hook
    text = (home / ".claude/CLAUDE.md").read_text(encoding="utf-8")
    assert "# A Released Section" in text and "Only At HEAD" not in text
    assert load(config(home))["claude"]["ref"] == tagged
    assert git(clone, "rev-parse", "HEAD") == head  # the maintainer's branch stays where it is


def _cli(text: str) -> Change:
    def change(work: Path) -> None:
        (work / "cli").mkdir(exist_ok=True)
        (work / "cli/constraints.txt").write_text("\n", encoding="utf-8")
        (work / "cli/CHANGED").write_text(text, encoding="utf-8")

    return change


def test_a_self_update_builds_from_the_tag_and_does_not_ask_again(
    home, upstream, install, update, push, run, tools, clone, monkeypatch
):
    installed(install, home)
    tagged = push(_cli("released\n"), "cli")
    push(_cli("unreleased\n"), "cli again", tag=None)
    git(clone, "fetch", "-q", "origin")
    git(clone, "merge", "-q", "--ff-only", "origin/main")  # the clone is ahead of the tag
    monkeypatch.setattr(apply, "reexec", lambda as_json: None)
    result = run("update", "--json", "--yes", "--allow-self-update")
    assert load(home / STATE)["completed"] == ["clone", "selfUpdate"], result.stdout
    (line,) = [x for x in tools.read_text(encoding="utf-8").splitlines() if " tool install " in x]
    assert line.endswith(str(home / ".daily-dev/trees" / tagged / "cli"))
    assert load(config(home))["cli"]["buildTree"] == git(clone, "rev-parse", f"{tagged}:cli")
    code, out = update("--continue")
    assert code == 0, out
    code, out = update()
    assert code == 0, out
    assert out["cli"]["changed"] is False and out.get("questions", []) == []


def test_a_link_mode_install_follows_the_clone_and_a_copy_install_the_release(
    home, upstream, install, update, push, clone
):
    installed(install, home, "codex")
    c = load(config(home))
    rec: dict = {"ref": c["codex"]["ref"], "configVersion": 12, "autoMode": "auto", "excludeSkills": []}
    rec |= {"linkSkills": True, "secretProtection": {"enabled": False}, "taskContinuation": {"enabled": False}}
    rec |= {"permissionPresets": {"presets": [], "managed": {"allow": [], "ask": [], "deny": []}}}
    c["claude"] = rec
    save(config(home), c)
    skills = home / ".claude/skills"
    skills.mkdir(parents=True)
    (skills / "dd-help").symlink_to(clone / "claude/skills/dd-help", target_is_directory=True)
    release = push(add_skill("dd-released"), "release")
    tip = push(add_skill("dd-unreleased"), "unreleased", tag=None)
    code, out = update("--yes")
    assert code == 0, out
    assert git(clone, "rev-parse", "HEAD") == tip
    assert refs(home) == (tip, release)
    assert (skills / "dd-unreleased").is_symlink() and (skills / "dd-released").is_symlink()
    codex = home / ".agents/skills"
    assert (codex / "dd-released").is_dir() and not (codex / "dd-unreleased").exists()


# Review regressions


def _link(home: Path, clone: Path, ref: str, names: tuple[str, ...] = ("dd-help",)) -> dict:
    rec: dict = {"ref": ref, "configVersion": 12, "autoMode": "auto", "excludeSkills": []}
    rec |= {"linkSkills": True, "secretProtection": {"enabled": False}, "taskContinuation": {"enabled": False}}
    rec |= {"permissionPresets": {"presets": [], "managed": {"allow": [], "ask": [], "deny": []}}}
    skills = home / ".claude/skills"
    skills.mkdir(parents=True, exist_ok=True)
    for name in names:
        (skills / name).symlink_to(clone / "claude/skills" / name, target_is_directory=True)
    return rec


def _commit_local(clone: Path, change: Change, message: str = "local work") -> str:
    change(clone)
    git(clone, "add", "-A")
    git(clone, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", message)
    return git(clone, "rev-parse", "HEAD")


def test_installs_ahead_of_the_pin_keep_the_cli_and_the_resolver(home, upstream, install, update, push, clone, tools):
    push(_cli("released\n"), "cli")

    def unreleased(work: Path) -> None:
        _cli("unreleased\n")(work)
        with (work / "config/dd-config").open("a", encoding="utf-8") as f:
            f.write("# an unreleased resolver line\n")

    ahead = push(unreleased, "unreleased", tag=None)
    ahead_of_release(install, update, home, ahead)
    c = load(config(home))
    c["cli"] = {"buildTree": git(clone, "rev-parse", f"{ahead}:cli")}  # built by an older daily-dev, no buildRef
    save(config(home), c)
    user = home / ".daily-dev/bin/dd-config"
    assert "unreleased resolver line" in user.read_text(encoding="utf-8")
    code, out = update()
    assert code == 0, out
    assert out["cli"]["older"] is True and "selfUpdate" not in {q["id"] for q in out.get("questions", [])}
    code, out = update("--yes", "--allow-self-update")
    assert code == 0, out
    assert [t["status"] for t in out["targets"]] == ["ahead", "ahead"]
    assert " tool install " not in tools.read_text(encoding="utf-8")
    assert "unreleased resolver line" in user.read_text(encoding="utf-8")


def _cli_findings(run) -> set[str]:
    return {f["id"] for f in json.loads(run("doctor", "--json").stdout)["findings"]}


def test_a_cli_of_the_pinned_release_with_no_build_ref_is_not_offered_again(
    home, upstream, install, update, push, clone, monkeypatch
):
    installed(install, home)
    push(_cli("released\n"), "cli")
    monkeypatch.setattr(self_install, "installed_version", lambda: "0.1.1")
    _, out = update()
    assert out["cli"]["changed"] is False, out
    assert "selfUpdate" not in {q["id"] for q in out.get("questions", [])}

    monkeypatch.setattr(self_install, "installed_version", lambda: "0.1.0")
    _, out = update()
    assert out["cli"]["changed"] is True and "selfUpdate" in {q["id"] for q in out.get("questions", [])}, out


def test_a_cli_newer_than_the_pinned_release_is_not_offered_a_move_back(
    home, upstream, install, update, push, clone, monkeypatch
):
    installed(install, home)
    push(_cli("released\n"), "cli")
    monkeypatch.setattr(self_install, "installed_version", lambda: "0.1.2")
    _, out = update()
    assert out["cli"]["older"] is True, out
    assert "selfUpdate" not in {q["id"] for q in out.get("questions", [])}


def test_a_cli_without_package_metadata_falls_back_to_the_trees(
    home, upstream, install, update, push, clone, monkeypatch
):
    installed(install, home)
    push(_cli("released\n"), "cli")

    def missing(name: str) -> str:
        raise self_install.PackageNotFoundError(name)

    monkeypatch.setattr(self_install, "package_version", missing)
    monkeypatch.setattr(self_install, "installed_version", INSTALLED_VERSION)
    assert self_install.installed_version() is None
    _, out = update()
    assert out["cli"]["changed"] is True and "selfUpdate" in {q["id"] for q in out.get("questions", [])}, out


def test_a_recorded_build_ref_decides_over_the_cli_version_in_update(
    home, upstream, install, update, push, clone, monkeypatch
):
    first = installed(install, home)["claude"]["ref"]
    push(_cli("released\n"), "cli")
    c = load(config(home))
    c["cli"] = {"buildRef": first}
    save(config(home), c)
    monkeypatch.setattr(self_install, "installed_version", lambda: "0.1.1")
    _, out = update()
    assert out["cli"]["changed"] is True and "selfUpdate" in {q["id"] for q in out.get("questions", [])}, out


def test_doctor_counts_a_cli_of_the_installs_release_as_current_without_a_build_ref(
    home, upstream, install, update, push, run, clone, monkeypatch
):
    first = installed(install, home)["claude"]["ref"]
    push(_cli("released\n"), "cli")
    monkeypatch.setattr(self_install, "installed_version", lambda: "0.1.1")
    code, out = update("--yes")
    assert code == 0, out
    assert "buildRef" not in load(config(home)).get("cli", {})
    assert "cli.outdated" not in _cli_findings(run)

    monkeypatch.setattr(self_install, "installed_version", lambda: "0.1.0")
    assert "cli.outdated" in _cli_findings(run), "a version before the installs' release"

    monkeypatch.setattr(self_install, "installed_version", lambda: "0.1.2")
    assert "cli.outdated" not in _cli_findings(run), "a version past the installs' release is no move back"

    monkeypatch.setattr(self_install, "installed_version", lambda: "0.1.1")
    c = load(config(home))
    c["cli"] = {"buildRef": first}
    save(config(home), c)
    assert "cli.outdated" in _cli_findings(run), "a recorded build ref decides"


def test_off_a_release_the_cli_version_does_not_make_it_current(
    home, upstream, install, update, push, run, clone, monkeypatch
):
    push(_cli("released\n"), "cli")
    ahead = push(_cli("unreleased\n"), "unreleased", tag=None)
    ahead_of_release(install, update, home, ahead)
    c = load(config(home))
    c.pop("cli", None)  # no buildRef and no buildTree, as after a plain uv tool install
    save(config(home), c)
    monkeypatch.setattr(self_install, "installed_version", lambda: "0.1.1")
    assert "cli.outdated" in _cli_findings(run), "the installs are on no release, so the version rule does not apply"


def test_doctor_judges_the_cli_against_the_installs_release_not_the_newest_one(
    home, upstream, install, update, push, run, clone, monkeypatch
):
    installed(install, home)
    at = push(_cli("released\n"), "cli")
    code, out = update("--yes")
    assert code == 0 and refs(home) == (at, at), out
    push(_cli("released again\n"), "cli again")
    git(clone, "fetch", "-q", "origin", "+refs/tags/v0.1.2:refs/daily-dev/tags/v0.1.2", "main:refs/remotes/origin/main")
    c = load(config(home))
    c.pop("cli", None)  # no buildRef and no buildTree, as after a plain uv tool install
    save(config(home), c)
    assert "update.release" in _cli_findings(run), "v0.1.2 is known as the newest release"
    monkeypatch.setattr(self_install, "installed_version", lambda: "0.1.1")
    assert "cli.outdated" not in _cli_findings(run), "0.1.1 is the release the installs are at"
    monkeypatch.setattr(self_install, "installed_version", lambda: "0.1.0")
    assert "cli.outdated" in _cli_findings(run)


def test_with_no_install_doctor_makes_no_claim_about_the_cli(
    home, upstream, install, update, push, run, clone, monkeypatch
):
    """No install records a commit, so no release judges the CLI, and the clone's checkout never does."""
    installed(install, home)
    push(_cli("released\n"), "cli")
    code, out = update("--yes")
    assert code == 0, out
    git(clone, "fetch", "-q", "origin")
    git(clone, "merge", "-q", "--ff-only", "origin/main")  # the clone's HEAD holds a cli/ no record names
    with_installs = load(config(home))
    with_installs.pop("cli", None)  # no buildRef and no buildTree, as after a plain uv tool install
    save(config(home), {k: v for k, v in with_installs.items() if k not in EDITIONS})
    monkeypatch.setattr(self_install, "installed_version", lambda: "0.0.1")
    findings = _cli_findings(run)
    assert "install.none" in findings and "cli.outdated" not in findings, findings

    save(config(home), with_installs)
    assert "cli.outdated" in _cli_findings(run), "with the installs at v0.1.1, a version before it is outdated"


def test_with_no_recorded_commit_the_clone_has_doctor_makes_no_claim_about_the_cli(
    home, upstream, install, update, push, run, clone, monkeypatch
):
    """Records whose commits the clone lacks leave only the clone's checkout to judge by, which never counts."""
    installed(install, home)
    push(_cli("released\n"), "cli")
    code, out = update("--yes")
    assert code == 0, out
    git(clone, "fetch", "-q", "origin")
    git(clone, "merge", "-q", "--ff-only", "origin/main")
    c = load(config(home))
    c.pop("cli", None)
    real = {e: c[e]["ref"] for e in EDITIONS}
    for e in EDITIONS:
        c[e]["ref"] = "f" * 40  # a commit the clone does not have
    save(config(home), c)
    monkeypatch.setattr(self_install, "installed_version", lambda: "0.0.1")
    assert "cli.outdated" not in _cli_findings(run)
    for e in EDITIONS:
        c[e]["ref"] = real[e]
    save(config(home), c)
    assert "cli.outdated" in _cli_findings(run), "a commit the clone has is judged by its release"


def test_with_no_recorded_commit_the_clone_has_install_offers_no_reinstall(
    home, upstream, install, update, push, clone, monkeypatch
):
    """A link-mode install next to records whose commits the clone lacks: install, like doctor, never judges the
    CLI against the clone's checkout."""
    installed(install, home, "claude")
    push(_cli("released\n"), "cli")
    code, out = update("--yes")
    assert code == 0, out
    git(clone, "fetch", "-q", "origin")
    git(clone, "merge", "-q", "--ff-only", "origin/main")
    c = load(config(home))
    c.pop("cli", None)
    real = c["claude"]["ref"]
    c["claude"]["ref"] = "f" * 40  # a commit the clone does not have
    c["repoMode"] = "source"  # link mode is for a maintainer's clone
    save(config(home), c)
    monkeypatch.setattr(self_install, "installed_version", lambda: "0.0.1")
    args = ("--edition", "codex", "--scope", "user", "--dry-run")
    answers = {**FULL, "codex.skillMode": "link"}
    _, out = install(*args, answers=answers)
    assert "selfInstall" not in {q["id"] for q in out.get("questions", [])}, out
    c["claude"]["ref"] = real
    save(config(home), c)
    _, out = install(*args, answers=answers)
    assert "selfInstall" in {q["id"] for q in out.get("questions", [])}, "a commit the clone has judges the CLI"


def test_an_interrupted_record_without_a_ref_keeps_install_and_doctor_from_judging_the_cli(
    home, upstream, install, update, push, run, clone, monkeypatch
):
    """Any install record counts, so only with no record at all is the CLI judged against the clone's HEAD."""
    installed(install, home, "claude")
    push(_cli("released\n"), "cli")
    code, out = update("--yes")
    assert code == 0, out
    git(clone, "fetch", "-q", "origin")
    git(clone, "merge", "-q", "--ff-only", "origin/main")
    c = load(config(home))
    c.pop("cli", None)
    del c["claude"]["ref"]  # as an interrupted install leaves it
    c["repoMode"] = "source"  # link mode is for a maintainer's clone
    save(config(home), c)
    monkeypatch.setattr(self_install, "installed_version", lambda: "0.0.1")
    args = ("--edition", "codex", "--scope", "user", "--dry-run")
    answers = {**FULL, "codex.skillMode": "link"}
    _, out = install(*args, answers=answers)
    assert "selfInstall" not in {q["id"] for q in out.get("questions", [])}, out
    assert "cli.outdated" not in _cli_findings(run), "doctor makes no claim there either"
    del c["claude"]
    save(config(home), c)
    _, out = install(*args, answers=answers)
    assert "selfInstall" in {q["id"] for q in out.get("questions", [])}, "with no record, HEAD judges the CLI"


def test_update_and_repair_leave_a_claim_on_kept_shared_settings_alone(
    home, upstream, install, update, push, run, clone
):
    installed(install, home)
    result = run("uninstall", "--json", "--edition", "claude", "--scope", "user", "--yes")
    assert result.exit_code == 0, result.stdout
    claim = load(config(home))["claude"]
    assert set(claim) <= {"settingsAdded", "skillRules"}, claim
    push(add_skill("dd-released"), "release")
    code, out = update("--yes")
    assert code == 0, out
    assert load(config(home))["claude"] == claim, "update moves the codex install only"
    result = run("repair", "--json", "--yes")
    findings = {f["id"]: f for f in json.loads(result.stdout)["findings"]}
    assert load(config(home))["claude"] == claim, "repair changes nothing for a claim"
    assert findings["install.sharedKept"]["severity"] == "note", findings
    assert not (home / ".claude/skills/dd-released").exists()
    assert (home / ".agents/skills/dd-released").is_dir(), "the codex install did update"


def test_after_a_self_update_to_the_tag_doctor_and_install_leave_the_cli_alone(
    home, upstream, install, update, push, run, tools, clone, monkeypatch
):
    installed(install, home)
    push(_cli("released\n"), "cli")
    push(_cli("unreleased\n"), "cli again", tag=None)
    git(clone, "fetch", "-q", "origin")
    git(clone, "merge", "-q", "--ff-only", "origin/main")  # the clone's HEAD is past the tag
    monkeypatch.setattr(apply, "reexec", lambda as_json: None)
    run("update", "--json", "--yes", "--allow-self-update")
    assert update("--continue")[0] == 0
    result = run("doctor", "--json")
    findings = {f["id"] for f in json.loads(result.stdout)["findings"]}
    assert "cli.outdated" not in findings, findings
    _, out = install("--edition", "all", "--scope", "user", answers=FULL)
    assert "selfInstall" not in {q["id"] for q in out.get("questions", [])}, out
    installs = [x for x in tools.read_text(encoding="utf-8").splitlines() if " tool install " in x]
    assert len(installs) == 1  # only the update's


def test_a_link_mode_install_records_the_clones_head_when_it_is_ahead(home, upstream, update, push, clone):
    def local_skill(work: Path) -> None:
        (work / "claude/skills/dd-local").mkdir()
        (work / "claude/skills/dd-local/SKILL.md").write_text("---\nname: dd-local\n---\n", encoding="utf-8")

    tip = push(note("NEWS"), "release")
    git(clone, "fetch", "-q", "origin")
    git(clone, "merge", "-q", "--ff-only", "origin/main")
    head = _commit_local(clone, local_skill)
    save(config(home), {"repoMode": "source", "claude": _link(home, clone, tip)})
    code, out = update("--yes")
    assert code == 0, out
    rec = load(config(home))["claude"]
    assert rec["ref"] == head != tip and "dd-local" in rec["installed"]["skills"]
    assert (home / ".claude/skills/dd-local").is_symlink()
    assert git(clone, "rev-parse", "HEAD") == head
    assert not [c for c in out["changes"] if c["file"] == str(clone)]  # the clone did not move


def test_a_link_mode_install_on_another_branch_is_reported_while_planning_and_the_others_update(
    home, upstream, install, update, push, clone
):
    installed(install, home, "codex")
    c = load(config(home))
    c["claude"] = _link(home, clone, c["codex"]["ref"])
    save(config(home), c)
    release = push(note("NEWS"), "release")
    git(clone, "switch", "-q", "-c", "feature")
    code, out = update()
    assert code == 4 and "clone-blocked" in [p["code"] for p in out["problems"]], out
    code, out = update("--yes")
    assert code == 1 and "clone-blocked" in [p["code"] for p in out["problems"]], out
    assert [t["status"] for t in out["targets"]] == ["blocked", "outdated"]
    assert refs(home)[1] == release and git(clone, "branch", "--show-current") == "feature"


def test_an_update_that_skips_one_edition_keeps_that_editions_unmigrated_tree(
    home, upstream, install, update, push, clone
):
    released = installed(install, home, "codex")["codex"]["ref"]
    old = _commit_local(clone, note("OLD"), "an older daily-dev's commit")
    git(clone, "switch", "-q", "-c", "feature")  # the link-mode install is blocked, so only codex updates
    c = load(config(home))
    claude = _link(home, clone, old)
    claude["lastUpdateHead"] = claude.pop("ref")
    claude["configVersion"] = EDITIONS["claude"].config_version - 1
    c["claude"] = claude
    c["codex"]["lastUpdateHead"] = c["codex"].pop("ref")
    c["codex"]["configVersion"] -= 1
    save(config(home), c)
    trees = home / ".daily-dev/trees"
    source_tree.extract(clone, old, home)
    assert {released, old} <= {p.name for p in trees.iterdir()}
    head = push(note("NEWS"), "release")
    code, out = update("--yes")
    assert code == 1 and [t["status"] for t in out["targets"]] == ["blocked", "outdated"], out
    rec = load(config(home))
    assert rec["codex"]["ref"] == head and "lastUpdateHead" not in rec["codex"], "codex is migrated and updated"
    assert rec["claude"]["lastUpdateHead"] == old, "claude is not migrated yet"
    left = {p.name for p in trees.iterdir()}
    assert old in left, "the unmigrated record's tree stays"
    assert released not in left, "the tree only the migrated record read goes"


def test_link_mode_installs_alone_need_no_release_and_cross_no_major(home, upstream, update, push, clone):
    save(config(home), {"repoMode": "source", "claude": _link(home, clone, git(clone, "rev-parse", "HEAD"))})
    push(note("NEWS"), "minor")
    tip = push(note("MAJOR"), "major", tag="v1.0.0")
    code, out = update("--yes")
    assert code == 0, out
    assert out["run"]["tag"] is None and out["release"].get("newer") is None
    assert load(config(home))["claude"]["ref"] == tip
    git(upstream, "tag", "-d", "v0.1.0", "v0.1.1", "v1.0.0", OFF_MAIN)
    later = push(note("LATER"), "later", tag=None)
    code, out = update("--yes")
    assert code == 0, out
    assert load(config(home))["claude"]["ref"] == later


def test_the_major_prompt_shows_the_changelog_first(home, upstream, install, push, capsys):
    from daily_dev.commands.update import Options, execute
    from daily_dev.core.answers import Answers

    installed(install, home)
    push(lambda w: (w / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8"), "major", tag="v1.0.0")
    capsys.readouterr()
    asked: list[str] = []

    def ask(question):
        asked.append(question.text)
        printed = capsys.readouterr().err
        if question.id == "crossMajor":
            assert "the big change" in printed
        return "stay" if question.id == "crossMajor" else question.recommended

    report = execute(Options(Answers(interactive=True, ask=ask), dry_run=True), home)
    assert report.problems == [], report.problems
    assert asked[0] == "Update to v1 (changelog above)?"


def test_an_install_ahead_of_the_pin_still_runs_its_record_migrations(home, upstream, install, update, push, clone):
    ahead = push(add_skill("dd-unreleased"), "unreleased", tag=None)
    ahead_of_release(install, update, home, ahead)
    c = load(config(home))
    c["claude"]["lastUpdateHead"] = c["claude"].pop("ref")
    c["claude"]["configVersion"] = 11
    save(config(home), c)
    before = snapshot_tree(home / ".claude")
    code, out = update("--yes")
    assert code == 0, out
    claude = out["targets"][0]
    assert claude["status"] == "ahead" and [m["version"] for m in claude["migrations"]] == [12, 13, 14]
    rec = load(config(home))["claude"]
    assert rec["ref"] == ahead and "lastUpdateHead" not in rec and rec["configVersion"] == 14
    assert snapshot_tree(home / ".claude") == before


def test_a_run_planned_by_an_older_daily_dev_lands_on_its_commit_and_says_so(
    home, upstream, install, update, push, clone
):
    installed(install, home)
    push(note("NEWS"), "release")
    head = push(note("LATER"), "later", tag=None)
    git(clone, "fetch", "-q", "origin")  # as the older daily-dev did when it planned
    old = {"runId": "r", "remote": "origin", "branch": "main", "head": head, "planHash": "h", "created": "then"}
    path = home / STATE
    path.write_text(json.dumps({**old, "version": 1, "phase": "applying", "completed": []}), encoding="utf-8")
    code, out = update("--yes")
    assert code == 0, out["problems"]
    assert refs(home) == (head, head)
    assert any("an older daily-dev planned this update" in w for w in out["warnings"])


def test_a_fork_takes_its_releases_from_upstream_not_from_its_own_tags(home, upstream, install, update, push, clone):
    installed(install, home)
    fork = upstream.parent / "fork.git"
    git(upstream.parent, "clone", "-q", "--bare", str(upstream), str(fork))
    git(fork, "tag", "v0.5.0", "main")  # on upstream's main too, so only where it is fetched from keeps it out
    git(clone, "remote", "rename", "origin", "upstream")
    git(clone, "remote", "add", "origin", str(fork))
    c = load(config(home))
    c["repoMode"] = "fork"
    save(config(home), c)
    release = push(note("NEWS"), "release")
    code, out = update("--yes")
    assert code == 0, out
    assert (out["run"]["remote"], out["run"]["tag"]) == ("upstream", "v0.1.1") and refs(home) == (release, release)


def test_source_mode_lands_on_the_latest_release_and_skips_an_untagged_head(
    home, upstream, install, update, push, clone
):
    installed(install, home)
    c = load(config(home))
    c["repoMode"] = "source"
    save(config(home), c)
    release = push(add_skill("dd-released"), "release")
    push(add_skill("dd-unreleased"), "unreleased", tag=None)
    code, out = update("--yes")
    assert code == 0, out
    assert (out["run"]["remote"], out["run"]["tag"], out["run"]["head"]) == ("origin", "v0.1.1", release)
    assert refs(home) == (release, release)
    assert (home / ".claude/skills/dd-released").is_dir() and not (home / ".claude/skills/dd-unreleased").exists()


def test_to_a_branch_off_the_default_branch_asks_first(home, upstream, install, update):
    installed(install, home)
    git(upstream, "branch", "side", OFF_MAIN)
    code, out = update("--to", "side")
    assert code == 4 and [q["id"] for q in out["questions"]] == ["offBranch"], out


def test_a_rollback_through_to_asks_first_and_moves_only_on_yes(home, upstream, install, update, push, clone):
    installed(install, home)
    first = git(clone, "rev-parse", "HEAD")
    release = push(note("NEWS"), "release")
    assert update("--yes")[0] == 0 and refs(home) == (release, release)
    before = load(config(home))
    code, out = update("--to", "v0.1.0")
    assert code == 4 and [q["id"] for q in out["questions"]] == ["downgrade"], out
    (question,) = out["questions"]
    assert question["userOnly"] is True and "Claude Code, User scope" in question["text"]
    code, out = update("--yes", "--to", "v0.1.0")  # --yes refuses the rollback
    assert code == 0 and any("stopped before planning" in w for w in out["warnings"]), out
    code, out = update("--to", "v0.1.0", "--confirm-user-answers", answers={"downgrade": "stop"})
    assert code == 0 and any("stopped before planning" in w for w in out["warnings"]), out
    assert load(config(home)) == before and not (home / STATE).exists()
    answers = {"downgrade": "downgrade", "proceed": "update"}
    code, out = update("--to", "v0.1.0", "--confirm-user-answers", answers=answers)
    assert code == 0, out
    assert refs(home) == (first, first)


def test_to_a_later_commit_asks_no_rollback_question(home, upstream, install, update, push):
    installed(install, home)
    push(note("NEWS"), "release")
    later = push(note("LATER"), "later")
    code, out = update("--to", "v0.1.1")
    assert code == 4 and "downgrade" not in {q["id"] for q in out["questions"]}, out
    code, out = update("--yes", "--restart", "--to", later)
    assert code == 0 and refs(home) == (later, later), out


def test_a_rollback_leaves_the_cli_as_it_is(home, upstream, install, update, push, run, tools, clone, monkeypatch):
    installed(install, home)
    older = push(_cli("one\n"), "cli one")
    newer = push(_cli("two\n"), "cli two")
    monkeypatch.setattr(apply, "reexec", lambda as_json: None)
    run("update", "--json", "--yes", "--allow-self-update")
    assert update("--continue")[0] == 0 and load(config(home))["cli"]["buildRef"] == newer
    answers = {"downgrade": "downgrade", "proceed": "update"}
    code, out = update("--to", "v0.1.1", "--allow-self-update", "--confirm-user-answers", answers=answers)
    assert code == 0, out
    assert refs(home) == (older, older) and out["cli"]["older"] is True
    assert any("the CLI itself and the resolver stay" in w for w in out["warnings"])
    assert load(config(home))["cli"]["buildRef"] == newer
    assert len([x for x in tools.read_text(encoding="utf-8").splitlines() if " tool install " in x]) == 1


def test_update_fetches_no_tag_into_refs_tags(home, upstream, install, update, push, clone):
    installed(install, home)
    push(note("NEWS"), "release")
    code, out = update("--yes")
    assert code == 0, out
    assert out["run"]["tag"] == "v0.1.1"
    assert git(clone, "tag", "--list", "v0.1.1") == "", (
        "the branch fetch takes --no-tags; releases live only in the namespace"
    )
    assert (
        git(clone, "for-each-ref", "--format=%(refname)", "refs/daily-dev/tags/v0.1.1") == "refs/daily-dev/tags/v0.1.1"
    )


@pytest.mark.parametrize("name", ["main", "release/1.x", "dev-2"])
def test_a_plain_default_branch_name_is_valid(name, tmp_path):
    from daily_dev.core import releases

    assert releases.valid_branch(tmp_path, name)


@pytest.mark.parametrize("name", ["*", "main:refs/heads/evil", "+main", "-main", "@{-1}", "a b", "a..b", ""])
def test_a_default_branch_name_that_is_no_plain_branch_is_refused(name, tmp_path):
    from daily_dev.core import releases

    assert not releases.valid_branch(tmp_path, name)


def test_a_remote_naming_a_pattern_as_its_default_branch_fetches_nothing(
    home, upstream, install, update, clone, monkeypatch
):
    from daily_dev.core import gitops

    installed(install, home)
    before = git(clone, "for-each-ref", "--format=%(refname)", "refs/remotes")
    monkeypatch.setattr(gitops, "default_branch", lambda repo, remote: "*")
    code, out = update("--yes")
    assert code == 3 and "no plain branch name" in out["problems"][0]["message"], out
    assert git(clone, "for-each-ref", "--format=%(refname)", "refs/remotes") == before
