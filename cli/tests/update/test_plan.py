"""``daily-dev update``: the plan pass, the run state, and the changelog, end to end."""

import shutil
from pathlib import Path

from tests.fixtures import git
from tests.update.conftest import FULL, config, legacy_claude, load, save, snapshot_tree

STATE = ".daily-dev/update-state.json"


def installed(install, home: Path) -> dict:
    code, out = install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out
    return load(config(home))


def files(home: Path) -> dict[str, bytes]:
    # A dry run may fill the source-tree cache, and nothing else.
    skip = (home / ".daily-dev/repo", home / ".daily-dev/.lock", home / ".daily-dev/trees")
    return snapshot_tree(home, skip=skip)


def test_an_install_at_the_head_is_current_and_nothing_is_written(home, upstream, install, update):
    installed(install, home)
    before = files(home)
    code, out = update()
    assert code == 0, out
    assert [t["status"] for t in out["targets"]] == ["current", "current"]
    assert all(t["migrations"] == [] and t["changelog"] is None for t in out["targets"])
    assert out["dryRun"] is True and out["changes"] == []
    assert files(home) == before


def test_the_changelog_lists_added_modified_renamed_and_removed_skills(home, upstream, install, update, push):
    installed(install, home)

    def release(work: Path) -> None:
        skills = work / "claude/skills"
        (skills / "dd-help/SKILL.md").write_text("---\nname: dd-help\ndescription: changed\n---\n", encoding="utf-8")
        git(work, "mv", "claude/skills/dd-config", "claude/skills/dd-settings")
        shutil.rmtree(skills / "dd-consult-oracle")
        (skills / "dd-new").mkdir()
        (skills / "dd-new/SKILL.md").write_text("---\nname: dd-new\ndescription: new\n---\n", encoding="utf-8")
        with (work / "claude/ADDITIONS.md").open("a", encoding="utf-8") as f:
            f.write("\n## A New Section\n\nText.\n")

    head = push(release, "release")
    code, out = update("--dry-run", "--yes")
    assert code == 0, out
    assert out["run"]["head"] == head
    claude, codex = out["targets"]
    assert claude["status"] == "outdated" and codex["status"] == "outdated"
    log = claude["changelog"]
    assert log["to"] == head
    assert log["skills"] == [
        {"name": "dd-consult-oracle", "status": "removed"},
        {"name": "dd-help", "status": "modified"},
        {"name": "dd-new", "status": "added"},
        {"name": "dd-settings", "status": "renamed", "from": "dd-config"},
    ]
    assert [c["subject"] for c in log["commits"]] == ["release"]
    assert log["additions"]["status"] == "modified" and "+## A New Section" in log["additions"]["diff"]
    assert codex["changelog"]["skills"] == [] and codex["changelog"]["additions"] is None


def test_the_changelog_leaves_out_the_skills_an_install_excludes(home, upstream, install, update, push):
    rec = installed(install, home)
    rec["claude"]["excludeSkills"] = ["dd-help", "dd-config"]
    save(config(home), rec)

    def release(work: Path) -> None:
        skills = work / "claude/skills"
        (skills / "dd-help/SKILL.md").write_text("---\nname: dd-help\ndescription: changed\n---\n", encoding="utf-8")
        git(work, "mv", "claude/skills/dd-config", "claude/skills/dd-settings")
        (skills / "dd-new").mkdir()
        (skills / "dd-new/SKILL.md").write_text("---\nname: dd-new\ndescription: new\n---\n", encoding="utf-8")

    push(release, "release")
    code, out = update("--dry-run", "--yes")
    assert code == 0, out
    claude, codex = out["targets"]
    # A rename counts as excluded when either name is, as the update itself treats it.
    assert claude["changelog"]["skills"] == [{"name": "dd-new", "status": "added"}]
    assert codex["changelog"]["skills"] == []


def test_answers_for_every_target_come_in_one_round_and_the_head_stays_pinned(home, upstream, update, push, clone):
    head = git(clone, "rev-parse", "HEAD")
    legacy_claude(home, head, codex={"lastUpdateHead": head, "configVersion": 2})
    gone = home / "gone-repo"
    save(home / ".daily-dev/projects/gone.json", {"claude": {"root": str(gone), "ref": head}})
    code, out = update()
    assert code == 4
    assert {q["id"] for q in out["questions"]} == {
        "claude.secretProtection",
        "claude.taskContinuation",
        "claude.permissionPresets",
        "claude.pythonShims",
        "codex.secretProtection",
        "codex.taskContinuation",
        "codex.pythonShims",
        "dropRecord.gone",
        "claude.autoMode",
        "proceed",
    }
    saved = load(home / STATE)
    assert saved["head"] == head and saved["remote"] == "origin" and saved["branch"] == "main"

    newer = push(lambda w: (w / "codex/NEWS").write_text("x\n", encoding="utf-8"))
    answers = {
        "claude.secretProtection": "skip",
        "claude.taskContinuation": "skip",
        "claude.permissionPresets": "skip",
        "claude.pythonShims": "skip",
        "codex.secretProtection": "enable",
        "codex.taskContinuation": "enable",
        "codex.pythonShims": "skip",
        "dropRecord.gone": "keep",
        "claude.autoMode": "add",
        "proceed": "stop",
    }
    code, out = update(answers=answers)
    assert code == 0, (out["problems"], out["questions"])
    assert out["run"]["head"] == head != newer and out["run"]["resumed"] is True
    assert out["run"]["planHash"] == saved["planHash"]
    assert [t["status"] for t in out["targets"]] == ["outdated", "outdated", "gone"]
    assert out["targets"][2]["dropRecord"] == "keep"
    assert not (home / STATE).exists()  # the run is complete
    assert "lastUpdateHead" in load(config(home))  # still legacy: the plan pass wrote nothing
    assert update()[0] == 4
    assert load(home / STATE)["head"] == newer  # a new run fetches again


def test_a_change_to_the_installs_since_the_plan_refuses(home, upstream, update, clone):
    head = git(clone, "rev-parse", "HEAD")
    save(config(home), {"repoMode": "clone", "claude": {"ref": head, "configVersion": 6, "autoMode": "add"}})
    assert update()[0] == 4
    save(config(home), {"repoMode": "clone", "claude": {"ref": head, "configVersion": 8, "autoMode": "add"}})
    code, out = update(answers={"claude.permissionPresets": "skip", "claude.pythonShims": "skip", "proceed": "stop"})
    assert code == 3 and "--restart" in out["problems"][0]["message"]
    code, out = update(
        "--restart", answers={"claude.permissionPresets": "skip", "claude.pythonShims": "skip", "proceed": "stop"}
    )
    assert code == 0, out
    assert out["run"]["resumed"] is False


def test_a_dry_run_leaves_no_run_state(home, upstream, update, clone):
    head = git(clone, "rev-parse", "HEAD")
    save(config(home), {"repoMode": "clone", "claude": {"ref": head, "configVersion": 6, "autoMode": "add"}})
    assert update("--dry-run")[0] == 4
    assert not (home / STATE).exists()


def test_yes_answers_the_migrations_with_the_recommended_options(home, upstream, update, clone):
    head = git(clone, "rev-parse", "HEAD")
    legacy_claude(home, head, configVersion=6)
    code, out = update("--dry-run", "--yes")
    assert code == 0, out
    (claude,) = out["targets"]
    assert [m["version"] for m in claude["migrations"] if m["status"] == "run"] == [7, 8, 9, 10, 11, 13]
    assert claude["configVersion"] == {"from": 6, "to": 13}
    keys = {c["key"] for c in out["changes"]}
    assert {
        "claude.secretProtection",
        "claude.taskContinuation",
        "claude.permissionPresets",
        "claude.pythonShims",
    } <= keys
    assert "claude.configVersion" in keys


def test_a_fork_updates_from_upstream_and_its_default_branch(home, update, clone, tmp_path):
    bare = tmp_path / "real-upstream.git"
    git(clone, "remote", "rename", "origin", "fork-origin")  # a fork updates from upstream only
    git(clone, "branch", "-m", "main", "trunk")
    git(tmp_path, "clone", "-q", "--bare", str(clone), str(bare))
    git(bare, "tag", "-f", "v0.1.0", "HEAD")
    git(clone, "remote", "add", "upstream", str(bare))
    head = git(clone, "rev-parse", "HEAD")
    save(config(home), {"repoMode": "fork", "claude": {"ref": head, "configVersion": 13, "autoMode": "add"}})
    code, out = update()
    assert code == 0, out
    assert (out["run"]["remote"], out["run"]["branch"], out["run"]["head"]) == ("upstream", "trunk", head)


def test_a_missing_remote_refuses(home, update, clone):
    git(clone, "remote", "remove", "origin")
    head = git(clone, "rev-parse", "HEAD")
    save(config(home), {"repoMode": "clone", "claude": {"ref": head, "configVersion": 13, "autoMode": "add"}})
    code, out = update()
    assert code == 3 and "no remote named origin" in out["problems"][0]["message"]


def test_an_interrupted_user_install_is_left_for_install(home, upstream, update, clone):
    head = git(clone, "rev-parse", "HEAD")
    save(
        config(home),
        {
            "repoMode": "clone",
            "claude": {"ref": head, "configVersion": 13, "autoMode": "add"},
            "codex": {"excludeSkills": []},
        },
    )
    code, out = update()
    assert code == 0, out
    assert [t["edition"] for t in out["targets"]] == ["claude"]
    assert any("Codex User install did not finish" in w for w in out["warnings"])


def test_a_local_change_in_the_clone_is_reported(home, upstream, update, clone):
    head = git(clone, "rev-parse", "HEAD")
    save(config(home), {"repoMode": "clone", "claude": {"ref": head, "configVersion": 13, "autoMode": "add"}})
    (clone / "claude/skills/dd-help/SKILL.md").write_text("edited\n", encoding="utf-8")
    code, out = update(answers={"cloneDirty": "stop"})
    assert code == 0
    assert out["clone"]["dirty"] == [" M claude/skills/dd-help/SKILL.md"]
    assert any("local changes" in w for w in out["warnings"])


def test_no_install_refuses(home, upstream, update):
    save(config(home), {"repoMode": "clone"})
    code, out = update()
    assert code == 3 and "no Daily-Dev install" in out["problems"][0]["message"]


def test_the_text_output_lists_the_plan(home, upstream, install, run, push):
    installed(install, home)
    push(lambda w: (w / "claude/skills/dd-help/extra.md").write_text("x\n", encoding="utf-8"))
    result = run("update", "--dry-run", "--yes")
    assert result.exit_code == 0, result.output
    assert "claude, User scope: outdated" in result.stdout
    assert "modified: dd-help" in result.stdout


def test_keys_the_plan_does_not_read_may_change_between_the_runs(home, upstream, update, clone):
    head = git(clone, "rev-parse", "HEAD")
    save(config(home), {"repoMode": "clone", "claude": {"ref": head, "configVersion": 8, "autoMode": "add"}})
    save(home / ".claude/settings.json", {"permissions": {"allow": ["Bash(ls)"]}})
    assert update()[0] == 4
    data = load(config(home))
    data["cli"] = {"buildTree": "f" * 40}  # as a self-update records it
    data["settings"] = {"artifactRoot": "docs"}
    save(config(home), data)
    save(home / ".claude/settings.json", {"permissions": {"allow": ["Bash(ls)", "Bash(make test)"]}})
    (home / ".claude/skills/someone-elses-skill").mkdir(parents=True)
    code, out = update(answers={"claude.permissionPresets": "skip", "claude.pythonShims": "skip", "proceed": "stop"})
    assert code == 0, out
    assert out["run"]["resumed"] is True


def test_a_daily_dev_skill_rule_or_folder_changing_between_the_runs_refuses(home, upstream, update, clone):
    head = git(clone, "rev-parse", "HEAD")
    save(config(home), {"repoMode": "clone", "claude": {"ref": head, "configVersion": 8, "autoMode": "add"}})
    assert update()[0] == 4
    (home / ".claude/skills/dd-help").mkdir(parents=True)
    assert update(answers={"claude.permissionPresets": "skip", "claude.pythonShims": "skip", "proceed": "stop"})[0] == 3


def test_a_build_tree_that_is_not_an_object_id_reaches_git_as_no_option(home, upstream, update, clone, push, tmp_path):
    push(lambda w: ((w / "cli").mkdir(), (w / "cli/x").write_text("x\n", encoding="utf-8")))
    head = git(clone, "rev-parse", "HEAD")
    target_file = tmp_path / "written-by-git"
    rec = {"ref": head, "configVersion": 13, "autoMode": "add"}
    save(config(home), {"repoMode": "clone", "cli": {"buildTree": f"--output={target_file}"}, "claude": rec})
    code, out = update("--dry-run", "--yes")
    assert code == 0, out
    assert out["cli"]["changed"] is True and out["cli"]["diffstat"] is None
    assert not target_file.exists()


def test_the_questions_come_with_the_plan_they_decide(home, upstream, update, clone):
    head = git(clone, "rev-parse", "HEAD")
    legacy_claude(home, head)
    code, out = update()
    assert code == 4
    assert "proceed" in {q["id"] for q in out["questions"]}
    assert out["run"]["head"] == head
    (target,) = out["targets"]
    assert target["edition"] == "claude" and target["status"] == "outdated"
    assert target["migrations"], "the pending migrations are part of the plan the user approves"
    assert out["notes"][0].startswith(f"Update to {head[:12]}")


def test_a_blocked_migration_is_reported_with_the_questions_and_after_applying(home, upstream, update, clone):
    head = git(clone, "rev-parse", "HEAD")
    legacy_claude(home, head)
    agents = home / ".agents/skills/finalize"
    agents.mkdir(parents=True)
    (home / ".claude/skills").mkdir(parents=True)
    (home / ".claude/skills/finalize").symlink_to(agents)
    code, out = update()
    assert code == 4
    assert [p["code"] for p in out["problems"]] == ["migration-blocked"]
    code, out = update("--yes")
    assert code == 1, out
    assert "migration-blocked" in [p["code"] for p in out["problems"]]
