"""``daily-dev update`` applying the plan: the clone, the CLI itself, and every install, end to end."""

import json
import shutil
from pathlib import Path

import pytest

from daily_dev.ops.base import StepFailed
from daily_dev.update import apply
from tests.fixtures import git
from tests.update.conftest import FULL, config, load, save

STATE = ".daily-dev/update-state.json"
SETTINGS = ".claude/settings.json"


def installed(install, home: Path, **extra) -> dict:
    code, out = install("--edition", "all", "--scope", "user", "--yes", answers={**FULL, **extra})
    assert code == 0, out
    return load(config(home))


def release(work: Path) -> None:
    """An upstream release: one skill changed, one added, one renamed, one removed."""
    skills = work / "claude/skills"
    with (skills / "dd-help/SKILL.md").open("a", encoding="utf-8") as f:
        f.write("\nA new paragraph.\n")
    git(work, "mv", "claude/skills/dd-config", "claude/skills/dd-settings")
    shutil.rmtree(skills / "dd-consult-oracle")
    (skills / "dd-new").mkdir()
    body = "".join(f"new skill line {i}\n" for i in range(20))
    (skills / "dd-new/SKILL.md").write_text(f"---\nname: dd-new\ndescription: new\n---\n{body}", encoding="utf-8")


def test_an_update_brings_every_install_to_the_latest_release(home, upstream, install, update, push, clone):
    installed(install, home)
    before = git(clone, "rev-parse", "HEAD")
    head = push(release, "release")
    code, out = update("--yes")
    assert code == 0, out
    assert out["run"]["tag"] == "v0.1.1"
    assert git(clone, "rev-parse", "HEAD") == before  # the clone's branch is left alone
    skills = home / ".claude/skills"
    assert "A new paragraph." in (skills / "dd-help/SKILL.md").read_text(encoding="utf-8")
    assert (skills / "dd-new").is_dir() and (skills / "dd-settings").is_dir()
    assert not (skills / "dd-config").exists() and not (skills / "dd-consult-oracle").exists()
    c = load(config(home))
    assert c["claude"]["ref"] == head and c["codex"]["ref"] == head
    assert c["claude"]["configVersion"] == 14 and c["codex"]["configVersion"] == 10
    allow = load(home / SETTINGS)["permissions"]["allow"]
    assert "Skill(dd-new)" in allow and "Skill(dd-settings *)" in allow  # Converge: the new skills' rules
    assert not (home / STATE).exists()
    assert out["waiting"] == {"claude:config": [], "codex:config": []}
    # A second update finds nothing to do.
    code, out = update("--yes")
    assert code == 0 and out["changes"] == [] and [t["status"] for t in out["targets"]] == ["current", "current"]


def test_a_customized_skill_gets_a_merge_and_the_install_keeps_its_head(home, upstream, install, update, push):
    before = installed(install, home)["claude"]["ref"]
    mine = home / ".claude/skills/dd-help/SKILL.md"
    mine.write_text(mine.read_text(encoding="utf-8") + "\nMy own rule.\n", encoding="utf-8")
    push(release, "release")
    code, out = update("--yes")
    assert code == 0, out
    assert "My own rule." in mine.read_text(encoding="utf-8")
    assert "A new paragraph." not in mine.read_text(encoding="utf-8")
    assert (home / ".claude/skills/dd-new").is_dir()  # the clean changes still apply
    assert load(config(home))["claude"]["ref"] == before
    assert out["waiting"]["claude:config"] == ["dd-help"]
    assert any("dd-help" in w and "wait for their merge" in w for w in out["warnings"])
    assert [m["skill"] for m in out["merges"]] == ["dd-help"]


def test_presets_that_dropped_and_gained_rules_reconcile_only_managed_ones(
    home, upstream, install, update, push, clone
):
    repo = Path(__file__).resolve().parents[3]
    base = json.loads((repo / "claude/presets/dd-security-baseline.json").read_text(encoding="utf-8"))
    ro = json.loads((repo / "claude/presets/dd-readonly.json").read_text(encoding="utf-8"))
    user_deny, user_allow = base["deny"][0], ro["allow"][0]
    save(home / SETTINGS, {"permissions": {"deny": [user_deny], "allow": [user_allow]}, "model": "opus"})
    c = installed(install, home)
    sp, pp = c["claude"]["secretProtection"], c["claude"]["permissionPresets"]
    dropped_deny = next(r for r in sp["managedDeny"] if r in base["deny"])
    dropped_allow = next(r for r in pp["managed"]["allow"] if r in ro["allow"])

    def change(work: Path) -> None:
        b = json.loads((work / "claude/presets/dd-security-baseline.json").read_text(encoding="utf-8"))
        r = json.loads((work / "claude/presets/dd-readonly.json").read_text(encoding="utf-8"))
        b["deny"] = [x for x in b["deny"] if x not in (dropped_deny, user_deny)] + ["Read(./new-secret/**)"]
        r["allow"] = [x for x in r["allow"] if x not in (dropped_allow, user_allow)]
        r["ask"] = [*r.get("ask", []), "Bash(new-ask-tool *)"]
        (work / "claude/presets/dd-security-baseline.json").write_text(json.dumps(b), encoding="utf-8")
        (work / "claude/presets/dd-readonly.json").write_text(json.dumps(r), encoding="utf-8")

    push(change, "presets")
    code, out = update("--yes")
    assert code == 0, out
    perms = load(home / SETTINGS)["permissions"]
    c = load(config(home))
    sp, pp = c["claude"]["secretProtection"], c["claude"]["permissionPresets"]
    assert dropped_deny not in perms["deny"] and dropped_deny not in sp["managedDeny"]
    assert dropped_allow not in perms["allow"] and dropped_allow not in pp["managed"]["allow"]
    assert "Read(./new-secret/**)" in perms["deny"] and "Read(./new-secret/**)" in sp["managedDeny"]
    assert "Bash(new-ask-tool *)" in perms["ask"] and "Bash(new-ask-tool *)" in pp["managed"]["ask"]
    assert user_deny in perms["deny"] and user_allow in perms["allow"]  # the user's own rules stay
    assert load(home / SETTINGS)["model"] == "opus"


def test_a_preset_a_migration_recorded_is_installed_by_the_update(home, upstream, update, clone):
    head = git(clone, "rev-parse", "HEAD")
    rec = {
        "ref": head,
        "configVersion": 6,
        "excludeSkills": [],
        "autoMode": "add",
        "taskContinuation": {"enabled": False},
        "permissionPresets": {"presets": [], "managed": {"allow": [], "ask": [], "deny": []}},
    }
    save(config(home), {"repoMode": "clone", "claude": rec})
    code, out = update("--yes")  # Version 7 offers secret protection; --yes takes hooks and baseline rules
    assert code == 0, out
    c = load(config(home))["claude"]
    s = load(home / SETTINGS)
    assert c["secretProtection"]["enabled"] is True and c["secretProtection"]["managedDeny"]
    assert set(c["secretProtection"]["managedDeny"]) <= set(s["permissions"]["deny"])
    hooks = [h["command"] for group in s["hooks"]["PreToolUse"] for h in group["hooks"]]
    assert any(cmd.endswith("dd-secret-guard.sh") for cmd in hooks)
    assert (home / ".daily-dev/hooks/claude/dd-secret-guard.sh").is_file()
    assert c["configVersion"] == 14 and c["settingsAdded"] == ["env.CLAUDE_CODE_ENABLE_TODO_TOOLS"]


def test_an_interrupted_apply_resumes_at_the_step_that_failed(home, upstream, install, update, push, monkeypatch):
    installed(install, home)
    head = push(release, "release")
    real = apply.finish
    calls = {"n": 0}

    def flaky(ctx, *args):
        calls["n"] += 1
        if calls["n"] == 1:
            msg = "the disk was full"
            raise StepFailed(msg)
        return real(ctx, *args)

    monkeypatch.setattr(apply, "finish", flaky)
    code, out = update("--yes")
    assert code == 1 and "the disk was full" in out["problems"][0]["message"]
    saved = load(home / STATE)
    assert saved["phase"] == "applying" and "claude:config:hooks" in saved["completed"]
    assert "claude:config:finish" not in saved["completed"]
    newer = push(lambda w: (w / "codex/NEWS").write_text("x\n", encoding="utf-8"))
    code, out = update()  # no answers: the stored ones carry the resumed run
    assert code == 0, out
    c = load(config(home))
    assert c["claude"]["ref"] == head != newer  # the pinned head, not the newer one
    assert not (home / STATE).exists()


def test_continue_without_an_update_in_progress_refuses(home, upstream, install, update):
    installed(install, home)
    code, out = update("--continue")
    assert code == 3 and "no update to continue" in out["problems"][0]["message"]


def _cli_release(work: Path) -> None:
    (work / "cli").mkdir(exist_ok=True)
    (work / "cli/constraints.txt").write_text("\n", encoding="utf-8")
    (work / "cli/CHANGED").write_text("new\n", encoding="utf-8")


def test_a_self_update_reinstalls_once_and_hands_over(home, upstream, install, update, push, run, tools, monkeypatch):
    before = installed(install, home)
    head = push(_cli_release, "cli")
    handed: list[bool] = []
    monkeypatch.setattr(apply, "reexec", lambda as_json: handed.append(as_json))
    result = run("update", "--json", "--yes", "--allow-self-update")
    assert handed == [True], result.stdout
    saved = load(home / STATE)
    assert saved["phase"] == "applying" and saved["completed"] == ["clone", "selfUpdate"]
    c = load(config(home))
    assert c["cli"]["buildTree"] == git(home / ".daily-dev/repo", "rev-parse", f"{head}:cli")
    assert c["claude"]["ref"] == before["claude"]["ref"]  # no install changed yet
    installs = [line for line in tools.read_text(encoding="utf-8").splitlines() if " tool install " in line]
    assert len(installs) == 1 and "--reinstall" in installs[0]
    code, out = update("--continue")
    assert code == 0, out
    assert load(config(home))["claude"]["ref"] == head
    installs = [line for line in tools.read_text(encoding="utf-8").splitlines() if " tool install " in line]
    assert len(installs) == 1  # the run that continues never reinstalls again


def test_a_hand_over_without_daily_dev_on_path_reports_how_to_continue(
    home, upstream, install, update, push, monkeypatch
):
    installed(install, home)
    push(_cli_release, "cli")
    real = shutil.which
    monkeypatch.setattr(
        apply.shutil, "which", lambda name, *a, **k: None if name == "daily-dev" else real(name, *a, **k)
    )
    code, out = update("--yes", "--allow-self-update")
    assert code == 1, out
    (problem,) = out["problems"]
    assert problem["code"] == "step-failed" and "daily-dev update --continue" in problem["message"]
    assert load(home / STATE)["completed"] == ["clone", "selfUpdate"]


def test_a_hand_over_that_cannot_start_reports_how_to_continue(home, upstream, install, update, push, monkeypatch):
    installed(install, home)
    push(_cli_release, "cli")
    real = shutil.which
    monkeypatch.setattr(
        apply.shutil,
        "which",
        lambda name, *a, **k: "/nonexistent/daily-dev" if name == "daily-dev" else real(name, *a, **k),
    )

    def refuse(*args):
        raise PermissionError("not executable")

    monkeypatch.setattr(apply.os, "execv", refuse)
    code, out = update("--yes", "--allow-self-update")
    assert code == 1, out
    (problem,) = out["problems"]
    assert problem["code"] == "step-failed" and "daily-dev update --continue" in problem["message"]


def test_yes_alone_does_not_approve_a_self_update(home, upstream, install, update, push, tools):
    installed(install, home)
    head = push(_cli_release, "cli")
    code, out = update("--yes")
    assert code == 0, out
    assert " tool install " not in tools.read_text(encoding="utf-8")
    assert load(config(home))["claude"]["ref"] == head


def test_a_failed_reinstall_stops_before_any_install_changes(home, upstream, install, update, push, tmp_path):
    before = installed(install, home)
    push(_cli_release, "cli")
    uv = tmp_path / "tool-bin/uv"
    uv.write_text("#!/bin/sh\necho 'no network' >&2\nexit 1\n", encoding="utf-8")
    code, out = update("--yes", "--allow-self-update")
    assert code == 1 and "uv tool install failed" in out["problems"][0]["message"]
    after = load(config(home))
    assert after["claude"] == before["claude"] and after["codex"] == before["codex"]
    assert after.get("cli", {}).get("buildTree") == before.get("cli", {}).get("buildTree")


def link_record(head: str) -> dict:
    rec: dict = {"ref": head, "configVersion": 12, "autoMode": "auto", "excludeSkills": []}
    rec |= {"linkSkills": True, "secretProtection": {"enabled": False}, "taskContinuation": {"enabled": False}}
    rec |= {"permissionPresets": {"presets": [], "managed": {"allow": [], "ask": [], "deny": []}}}
    return rec


def test_a_dirty_clone_is_stashed_for_a_link_mode_install_when_the_user_says_so(home, upstream, update, push, clone):
    save(config(home), {"repoMode": "source", "claude": link_record(git(clone, "rev-parse", "HEAD"))})
    head = push(release, "release")
    (clone / "claude/skills/dd-help/local.md").write_text("draft\n", encoding="utf-8")
    code, out = update("--yes")
    assert code == 0 and "stopped before applying" in " ".join(out["warnings"])  # --yes answers Stop
    assert git(clone, "rev-parse", "HEAD") != head
    code, out = update("--yes", answers={"cloneDirty": "stash"})
    assert code == 0, out
    assert git(clone, "rev-parse", "HEAD") == head
    assert "daily-dev update" in git(clone, "stash", "list")


def test_a_dirty_clone_is_left_alone_without_a_link_mode_install(home, upstream, install, update, push, clone):
    installed(install, home)
    before = git(clone, "rev-parse", "HEAD")
    head = push(release, "release")
    (clone / "claude/skills/dd-help/local.md").write_text("draft\n", encoding="utf-8")
    code, out = update("--yes")
    assert code == 0, out
    assert "cloneDirty" not in {q["id"] for q in out.get("questions", [])}
    assert git(clone, "rev-parse", "HEAD") == before and git(clone, "stash", "list") == ""
    assert (clone / "claude/skills/dd-help/local.md").is_file()
    assert load(config(home))["claude"]["ref"] == head


def test_a_gone_repository_record_is_dropped(home, upstream, install, update, clone):
    installed(install, home)
    head = git(clone, "rev-parse", "HEAD")
    record = home / ".daily-dev/projects/gone.json"
    save(record, {"claude": {"root": str(home / "gone-repo"), "ref": head, "configVersion": 12}})
    code, out = update("--yes", answers={"dropRecord.gone": "drop"})
    assert code == 0, out
    assert not record.exists()


def test_link_mode_links_new_skills_and_drops_dead_links(home, upstream, update, push, clone):
    head = git(clone, "rev-parse", "HEAD")
    rec: dict = {"ref": head, "configVersion": 12, "autoMode": "auto", "excludeSkills": []}
    rec |= {"linkSkills": True, "secretProtection": {"enabled": False}, "taskContinuation": {"enabled": False}}
    rec |= {"permissionPresets": {"presets": [], "managed": {"allow": [], "ask": [], "deny": []}}}
    save(config(home), {"repoMode": "source", "claude": rec})
    skills = home / ".claude/skills"
    skills.mkdir(parents=True)
    for name in ("dd-help", "dd-consult-oracle"):
        (skills / name).symlink_to(clone / "claude/skills" / name, target_is_directory=True)
    (skills / "dd-config").mkdir()  # a real folder the user put there
    new = push(release, "release")
    code, out = update("--yes")
    assert code == 0, out
    assert (skills / "dd-new").is_symlink() and (skills / "dd-settings").is_symlink()
    assert not (skills / "dd-consult-oracle").is_symlink()  # its target is gone upstream
    assert (skills / "dd-config").is_dir() and not (skills / "dd-config").is_symlink()
    assert load(config(home))["claude"]["ref"] == new


@pytest.mark.parametrize("edition", ["claude", "codex"])
def test_a_second_repository_install_asks_under_its_own_prefix(home, upstream, update, clone, edition, tmp_path):
    from tests.fixtures import make_repo

    head = git(clone, "rev-parse", "HEAD")
    save(config(home), {"repoMode": "clone"})
    for name in ("one", "two"):
        root = make_repo(tmp_path / name)
        rec = {"root": str(root), "ref": head, "configVersion": 1}
        save(home / f".daily-dev/projects/{name}.json", {edition: rec})
    code, out = update()
    assert code == 4
    ids = {q["id"] for q in out["questions"]}
    if edition == "claude":
        assert {f"{edition}@one.autoMode", f"{edition}@two.autoMode"} <= ids
    assert not any(i.startswith(f"{edition}.") for i in ids)


def test_a_repository_install_updates_inside_its_repository(
    home, upstream, install, update, push, tmp_path, monkeypatch
):
    from tests.fixtures import make_repo

    root = make_repo(tmp_path / "project")
    monkeypatch.chdir(root)
    answers = {**FULL, "claude.skillsTracked": "commit"}
    code, out = install("--edition", "claude", "--scope", "repository", "--root", str(root), "--yes", answers=answers)
    assert code == 0, out
    head = push(release, "release")
    code, out = update("--yes")
    assert code == 0, out
    skills = root / ".claude/skills"
    assert (skills / "dd-new").is_dir() and not (skills / "dd-config").exists()
    assert str(skills / "dd-new") in " ".join(out["commit"])  # tracked skills, left for the user to commit
    (record,) = (home / ".daily-dev/projects").glob("*.json")
    assert load(record)["claude"]["ref"] == head


@pytest.mark.parametrize("edition", ["claude", "codex"])
def test_an_update_saves_the_head_in_the_repository_record_only(
    home, upstream, install, update, push, tmp_path, edition
):
    from tests.fixtures import make_repo

    root = make_repo(tmp_path / "project")
    code, out = install("--edition", edition, "--scope", "repository", "--root", str(root), "--yes", answers=FULL)
    assert code == 0, out
    (record,) = (home / ".daily-dev/projects").glob("*.json")
    before = load(record)[edition]["ref"]
    head = push(release, "release")
    code, out = update("--yes")
    assert code == 0, out
    assert before != head and load(record)[edition]["ref"] == head
    assert set(load(config(home))) == {"repoMode"}, "no User-scope record appears"


def test_an_update_that_resyncs_the_project_copy_reports_an_unchanged_example_as_no_change(
    home, upstream, install, update, push, tmp_path
):
    from tests.fixtures import make_repo

    root = make_repo(tmp_path / "project")
    code, out = install("--edition", "claude", "--scope", "repository", "--root", str(root), "--yes", answers=FULL)
    assert code == 0, out
    example = root / ".daily-dev/config.example.json"
    before = example.read_text(encoding="utf-8")
    copy = root / ".daily-dev/bin/config.schema.json"
    copy.write_text(copy.read_text(encoding="utf-8") + "\n", encoding="utf-8")  # the project copy is out of sync
    push(release, "release")
    code, out = update("--yes")
    assert code == 0, out
    files = {c["file"] for c in out["changes"]}
    assert str(root / ".daily-dev/bin") in files, "the update resynced the project copy"
    assert str(example) not in files and example.read_text(encoding="utf-8") == before


def test_changed_additions_append_new_sections_and_ask_about_edited_ones(home, upstream, install, update, push):
    installed(install, home)
    instructions = home / ".claude/CLAUDE.md"
    text = instructions.read_text(encoding="utf-8")
    instructions.write_text(text.replace("\n", "\nMy own line in it.\n", 2), encoding="utf-8")

    def additions(work: Path) -> None:
        with (work / "claude/ADDITIONS.md").open("a", encoding="utf-8") as f:
            f.write("\n## A Brand New Section\n\nNew text.\n")

    push(additions, "additions")
    code, out = update()
    assert code == 4
    ids = {q["id"] for q in out["questions"]}
    assert any(i.startswith("claude.replaceSection.") for i in ids), ids
    answers = {i: "keep" for i in ids if ".replaceSection." in i} | {"proceed": "update"}
    code, out = update(answers=answers)
    assert code == 0, out
    after = instructions.read_text(encoding="utf-8")
    assert "# A Brand New Section\n\nNew text.\n" in after and "My own line in it." in after


# Review regressions


def test_a_skill_whose_copy_failed_is_finished_by_the_resumed_run(home, upstream, install, update, push, monkeypatch):
    installed(install, home)
    head = push(release, "release")
    real = shutil.copytree
    failed = []

    def copytree(src, dst, *args, **kwargs):
        if Path(dst).name == "dd-help" and not failed:
            failed.append(dst)
            msg = "the disk was full"
            raise OSError(msg)
        return real(src, dst, *args, **kwargs)

    monkeypatch.setattr(shutil, "copytree", copytree)
    code, _ = update("--yes")
    assert code == 1 and not (home / ".claude/skills/dd-help").exists()  # in the trash, not yet copied back
    code, out = update()
    assert code == 0, out
    assert "A new paragraph." in (home / ".claude/skills/dd-help/SKILL.md").read_text(encoding="utf-8")
    assert load(config(home))["claude"]["ref"] == head


@pytest.mark.parametrize("recorded_choice", [True, False], ids=["recorded", "older-record"])
def test_codex_project_only_additions_stay_out_of_the_user_file(
    home, upstream, install, update, push, tmp_path, monkeypatch, recorded_choice
):
    from tests.fixtures import make_repo

    root = make_repo(tmp_path / "project")
    monkeypatch.chdir(root)
    code, out = install(
        "--edition", "codex", "--scope", "user", "--yes", answers={**FULL, "codex.instructionsTarget": "project"}
    )
    assert code == 0, out
    if not recorded_choice:
        c = load(config(home))
        del c["codex"]["instructionsTarget"]
        save(config(home), c)

    def additions(work: Path) -> None:
        with (work / "codex/ADDITIONS.md").open("a", encoding="utf-8") as f:
            f.write("\n## A Brand New Section\n\nNew text.\n")

    push(additions, "additions")
    code, out = update("--yes")
    assert code == 0, out
    assert not (home / ".codex/AGENTS.md").exists()
    assert "# A Brand New Section" in (root / "AGENTS.md").read_text(encoding="utf-8")


def test_a_rename_onto_a_folder_of_the_users_own_waits(home, upstream, install, update, push):
    installed(install, home)
    mine = home / ".claude/skills/dd-settings"
    mine.mkdir()
    (mine / "SKILL.md").write_text("---\nname: dd-settings\ndescription: mine\n---\n", encoding="utf-8")
    push(release, "release")
    code, out = update("--yes")
    assert code == 0, out
    assert "description: mine" in (mine / "SKILL.md").read_text(encoding="utf-8")
    assert out["waiting"]["claude:config"] == []  # --yes keeps the user's folder, a choice, so nothing waits


def test_a_last_update_head_the_clone_lacks_still_updates(home, upstream, install, update, push):
    installed(install, home)
    c = load(config(home))
    c["claude"]["ref"] = "1" * 40
    save(config(home), c)
    push(release, "release")
    code, out = update("--yes")
    assert code == 0, out
    assert (home / ".claude/skills/dd-new").is_dir()
    # Every installed skill counts as a collision, which --yes keeps; the install then moves to the head.
    claude = next(t for t in out["targets"] if t["edition"] == "claude")
    assert {e["category"] for e in claude["matrix"] if e["name"] == "dd-help"} == {"collision"}


def test_a_resumed_run_with_a_dirty_clone_finishes(home, upstream, install, update, push, clone, monkeypatch):
    installed(install, home)
    head = push(release, "release")
    real = apply.finish
    monkeypatch.setattr(apply, "finish", lambda *a: (_ for _ in ()).throw(StepFailed("stopped")))
    assert update("--yes")[0] == 1
    monkeypatch.setattr(apply, "finish", real)
    (clone / "scratch.txt").write_text("x\n", encoding="utf-8")
    code, out = update("--yes")
    assert code == 0, out
    assert load(config(home))["claude"]["ref"] == head
    assert not (home / STATE).exists()


def test_yes_keeps_an_instruction_section_the_user_edited(home, upstream, install, update, push):
    installed(install, home)
    instructions = home / ".claude/CLAUDE.md"
    instructions.write_text(
        instructions.read_text(encoding="utf-8").replace("\n", "\nMy own line.\n", 2), encoding="utf-8"
    )

    def additions(work: Path) -> None:
        with (work / "claude/ADDITIONS.md").open("a", encoding="utf-8") as f:
            f.write("\n## A Brand New Section\n\nNew text.\n")

    push(additions, "additions")
    code, out = update("--yes")
    assert code == 0, out
    text = instructions.read_text(encoding="utf-8")
    assert "My own line." in text and "# A Brand New Section" in text


def test_approving_a_self_update_without_a_cli_change_does_not_hand_over(
    home, upstream, install, update, push, monkeypatch
):
    installed(install, home)
    head = push(release, "release")
    monkeypatch.setattr(apply, "reexec", lambda as_json: pytest.fail("no reinstall, so no hand-over"))
    code, out = update("--yes", "--allow-self-update")
    assert code == 0, out
    assert load(config(home))["claude"]["ref"] == head


def test_link_mode_drops_a_link_to_a_folder_left_only_for_ignored_files(home, upstream, update, push, clone):
    head = git(clone, "rev-parse", "HEAD")
    rec: dict = {"ref": head, "configVersion": 12, "autoMode": "auto", "excludeSkills": []}
    rec |= {"linkSkills": True, "secretProtection": {"enabled": False}, "taskContinuation": {"enabled": False}}
    rec |= {"permissionPresets": {"presets": [], "managed": {"allow": [], "ask": [], "deny": []}}}
    save(config(home), {"repoMode": "source", "claude": rec})
    skills = home / ".claude/skills"
    skills.mkdir(parents=True)
    link = skills / "dd-consult-oracle"
    link.symlink_to(clone / "claude/skills/dd-consult-oracle", target_is_directory=True)
    push(release, "release")
    with (clone / ".git/info/exclude").open("a", encoding="utf-8") as f:
        f.write("*.pyc\n")
    (clone / "claude/skills/dd-consult-oracle/leftover.pyc").write_bytes(b"x")  # ignored, so the merge keeps it
    code, out = update("--yes")
    assert code == 0, out
    assert not link.is_symlink()


def test_user_installs_are_planned_and_applied_before_repository_installs(home, upstream, install, update, push, clone):
    from tests.fixtures import make_repo

    root = make_repo(home / "work")
    code, out = install("--edition", "claude", "--scope", "repository", "--root", str(root), "--yes", answers=FULL)
    assert code == 0, out
    code, out = install("--edition", "codex", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out

    def both_editions(work: Path) -> None:
        release(work)
        with (work / "codex/skills/dd-help/SKILL.md").open("a", encoding="utf-8") as f:
            f.write("\nA new paragraph.\n")

    head = push(both_editions, "release")
    code, out = update("--yes")
    assert code == 0, out
    assert [(t["edition"], t["scope"]) for t in out["targets"]] == [("codex", "user"), ("claude", "repository")]
    changed = [c["file"] for c in out["changes"]]
    user = min(i for i, f in enumerate(changed) if f.startswith(str(home / ".agents")))
    repository = min(i for i, f in enumerate(changed) if f.startswith(str(root)))
    assert user < repository, "the User install is applied first"
    (record,) = (home / ".daily-dev/projects").glob("*.json")
    assert load(config(home))["codex"]["ref"] == load(record)["claude"]["ref"] == head, "one version for every install"
    assert "A new paragraph." in (root / ".claude/skills/dd-help/SKILL.md").read_text(encoding="utf-8")


def test_an_update_leaves_an_old_global_line_and_says_doctor_removes_it(home, upstream, install, update, push):
    c = installed(install, home)
    c["claude"]["configVersion"], c["codex"]["configVersion"] = 13, 9
    save(config(home), c)
    ignore = home / ".config/git/ignore"
    ignore.parent.mkdir(parents=True, exist_ok=True)
    ignore.write_text("*.log\n.daily-dev/\n", encoding="utf-8")
    push(release, "release")
    code, out = update("--yes")
    assert code == 0, out
    assert ignore.read_text(encoding="utf-8") == "*.log\n.daily-dev/\n", "the update never edits the global gitignore"
    assert any("daily-dev doctor offers to remove it" in w for w in out["warnings"]), out["warnings"]
    c = load(config(home))
    assert c["claude"]["configVersion"] == 14 and c["codex"]["configVersion"] == 10


def test_an_update_writes_the_folder_gitignore_of_a_repository_install(home, upstream, install, update, push, tmp_path):
    from tests.fixtures import make_repo

    root = make_repo(tmp_path / "project")
    code, out = install("--edition", "claude", "--scope", "repository", "--root", str(root), "--yes", answers=FULL)
    assert code == 0, out
    path = root / ".daily-dev/.gitignore"
    path.write_text("/bin/\n/notes/\n", encoding="utf-8")
    push(release, "release")
    code, out = update("--yes")
    assert code == 0, out
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[:2] == ["/bin/", "/notes/"] and lines.count("/bin/") == 1 and "/handoff/" in lines
    assert "/.daily-dev/" not in (root / ".git/info/exclude").read_text(encoding="utf-8").splitlines()


def test_an_update_tells_about_an_old_folder_line_in_the_repository(home, upstream, install, update, push, tmp_path):
    from tests.fixtures import make_repo

    root = make_repo(tmp_path / "project")
    code, out = install("--edition", "claude", "--scope", "repository", "--root", str(root), "--yes", answers=FULL)
    assert code == 0, out
    (record,) = (home / ".daily-dev/projects").glob("*.json")
    rec = load(record)
    rec["claude"]["configVersion"] = 13
    save(record, rec)
    exclude = root / ".git/info/exclude"
    exclude.write_text(exclude.read_text(encoding="utf-8") + "/.daily-dev/\n", encoding="utf-8")
    push(release, "release")
    code, out = update("--yes")
    assert code == 0, out
    assert "/.daily-dev/" in exclude.read_text(encoding="utf-8").splitlines(), "the update leaves the line"
    assert any("daily-dev doctor offers to remove it" in w for w in out["warnings"]), out["warnings"]
