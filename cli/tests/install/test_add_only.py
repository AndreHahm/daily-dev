"""A new install lands on the latest release; a rerun adds only the missing parts, from the source tree at ``ref``."""

import shutil
from pathlib import Path

import tomlkit

from tests.fixtures import git, install_user_resolver
from tests.install.conftest import commands, load, save
from tests.uninstall.conftest import FULL, fallback_trash  # noqa: F401 - never a system trash command
from tests.update.conftest import push, update, upstream  # noqa: F401 - the update fixtures, shared

ARGS = ("--edition", "all", "--scope", "user", "--yes")


def config(home: Path) -> Path:
    return home / ".daily-dev" / "config.json"


def skill(name: str):
    def change(work: Path) -> None:
        for edition in ("claude", "codex"):
            folder = work / edition / "skills" / name
            folder.mkdir(parents=True)
            (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: test\n---\n", encoding="utf-8")

    return change


def head_commit(clone: Path, message: str) -> str:
    """A commit only the clone has, as a maintainer's in source mode: a new skill, a changed hook, a new section."""
    for edition in ("claude", "codex"):
        folder = clone / edition / "skills" / "dd-head-only"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\nname: dd-head-only\ndescription: test\n---\n", encoding="utf-8")
        with (clone / edition / "hooks" / "dd-secret-guard.sh").open("a", encoding="utf-8") as f:
            f.write("# only at HEAD\n")
        with (clone / edition / "ADDITIONS.md").open("a", encoding="utf-8") as f:
            f.write("\n## Only At Head\n\nA section the release does not have.\n")
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "-m", message)
    return git(clone, "rev-parse", "HEAD")


def test_a_new_install_records_the_latest_release_while_main_is_ahead(home, clone, upstream, install, push):  # noqa: F811
    release = git(clone, "rev-parse", "HEAD")
    push(skill("dd-unreleased"), "unreleased", tag=None)
    git(clone, "pull", "-q", "--ff-only", "origin", "main")  # the clone's checkout is ahead of the release too
    code, out = install(*ARGS, answers=FULL)
    assert code == 0, out["problems"]
    rec = load(config(home))
    assert rec["claude"]["ref"] == release and rec["codex"]["ref"] == release
    assert not (home / ".claude/skills/dd-unreleased").exists()
    assert (home / ".claude/skills/dd-help/SKILL.md").is_file()


def test_a_second_run_asks_nothing_and_changes_nothing(home, clone, install):
    code, out = install(*ARGS, answers=FULL)
    assert code == 0, out["problems"]
    code, again = install("--edition", "all", "--scope", "user")  # no --yes, no answers: a question exits 4
    assert code == 0, again
    assert again["changes"] == [] and not again.get("questions")


def test_missing_parts_come_back_from_ref_while_the_clone_is_ahead(home, clone, install):
    install_user_resolver(home)
    save(config(home), {"settings": {"mcpServers": {"context7": {"enabled": True}}}})
    code, out = install(*ARGS, answers=FULL)
    assert code == 0, out["problems"]
    ref = load(config(home))["codex"]["ref"]
    released_guard = (home / ".daily-dev/hooks/claude/dd-secret-guard.sh").read_text(encoding="utf-8")
    head = head_commit(clone, "ahead of the release")
    shutil.rmtree(home / ".claude/skills/dd-help")
    (home / ".daily-dev/hooks/claude/dd-secret-guard.sh").unlink()
    agents = home / ".codex/AGENTS.md"
    agents.write_text(
        agents.read_text(encoding="utf-8").replace("# Skill Loading", "# Renamed By Me"), encoding="utf-8"
    )
    toml = home / ".codex/config.toml"
    doc = tomlkit.parse(toml.read_text(encoding="utf-8"))
    del doc["mcp_servers"]["context7"]
    toml.write_text(tomlkit.dumps(doc), encoding="utf-8")

    code, out = install(*ARGS, answers=FULL)
    assert code == 0, out["problems"]
    assert (home / ".claude/skills/dd-help/SKILL.md").is_file()
    assert (home / ".daily-dev/hooks/claude/dd-secret-guard.sh").read_text(encoding="utf-8") == released_guard
    assert "# Skill Loading" in agents.read_text(encoding="utf-8")
    assert "context7" in tomlkit.parse(toml.read_text(encoding="utf-8"))["mcp_servers"]
    # Only what the release has comes back: nothing of the clone's own commit.
    assert not (home / ".claude/skills/dd-head-only").exists() and not (home / ".agents/skills/dd-head-only").exists()
    assert "Only At Head" not in agents.read_text(encoding="utf-8")
    rec = load(config(home))
    assert rec["claude"]["ref"] == rec["codex"]["ref"] == ref != head, "an add-only run never moves ref"


def test_a_customized_skill_and_a_changed_hook_script_stay(home, clone, install):
    code, out = install(*ARGS, answers=FULL)
    assert code == 0, out["problems"]
    mine = home / ".claude/skills/dd-help/SKILL.md"
    mine.write_text(mine.read_text(encoding="utf-8") + "\nmine\n", encoding="utf-8")
    script = home / ".daily-dev/hooks/claude/dd-secret-guard.sh"
    script.write_text(script.read_text(encoding="utf-8") + "# mine\n", encoding="utf-8")
    code, out = install(*ARGS, answers=FULL)
    assert code == 0 and out["changes"] == [], out
    assert mine.read_text(encoding="utf-8").endswith("mine\n") and script.read_text(encoding="utf-8").endswith(
        "# mine\n"
    )


def test_a_new_unrecorded_choice_is_the_only_question(home, clone, install):
    code, out = install(*ARGS, answers=FULL)
    assert code == 0, out["problems"]
    rec = load(config(home))
    del rec["claude"]["taskContinuation"]  # as a record from before the question existed
    save(config(home), rec)
    code, out = install("--edition", "all", "--scope", "user")
    assert code == 4, out
    assert [q["id"] for q in out["questions"]] == ["claude.taskContinuation"]


def test_reconfigure_turns_secret_protection_off_and_task_continuation_stays(home, clone, install):
    code, out = install(*ARGS, answers=FULL)
    assert code == 0, out["problems"]
    settings = home / ".claude/settings.json"
    denied = set(load(config(home))["claude"]["secretProtection"]["managedDeny"])
    assert denied
    off = {**FULL, "claude.secretProtection": "skip"}
    code, out = install("--edition", "claude", "--scope", "user", "--yes", "--reconfigure", answers=off)
    assert code == 0, out["problems"]
    hooks = load(settings)["hooks"]
    folder = home / ".daily-dev/hooks/claude"
    assert commands(hooks, "Stop") == [f"{folder}/dd-task-continuation.sh"]
    assert commands(hooks, "SessionStart") == [f"{folder}/dd-compact-reminder.sh"]
    assert "PreToolUse" not in hooks and "PostToolUse" not in hooks
    assert sorted(p.name for p in folder.iterdir()) == ["dd-compact-reminder.sh", "dd-task-continuation.sh"]
    assert not denied & set(load(settings).get("permissions", {}).get("deny", [])), "the managed deny rules go"
    rec = load(config(home))["claude"]
    assert rec["secretProtection"] == {"enabled": False, "presets": [], "managedDeny": []}
    assert rec["taskContinuation"] == {"enabled": True}
    assert rec["permissionPresets"]["presets"] == ["dd-dev-tools", "dd-readonly"], "other features stay as they are"
    code, again = install("--edition", "claude", "--scope", "user", "--yes", answers=off)
    assert code == 0 and again["changes"] == []


def test_reconfigure_with_yes_keeps_every_choice(home, clone, install):
    code, out = install(*ARGS, answers=FULL)
    assert code == 0, out["problems"]
    code, out = install("--edition", "all", "--scope", "user", "--yes", "--reconfigure")
    assert code == 0 and out["changes"] == [], out


def test_reconfigure_leaves_out_a_newly_excluded_skill(home, clone, install):
    code, out = install(*ARGS, answers=FULL)
    assert code == 0, out["problems"]
    answers = {**FULL, "claude.excludeSkills": ["dd-config"]}
    code, out = install("--edition", "claude", "--scope", "user", "--yes", "--reconfigure", answers=answers)
    assert code == 0, out["problems"]
    assert not (home / ".claude/skills/dd-config").exists() and (home / ".claude/skills/dd-help").is_dir()
    rec = load(config(home))["claude"]
    assert "dd-config" in rec["excludeSkills"] and "dd-config" not in rec["installed"]["skills"]


def test_a_ref_the_clone_lacks_refuses_before_any_write(home, clone, install):
    code, out = install(*ARGS, answers=FULL)
    assert code == 0, out["problems"]
    rec = load(config(home))
    rec["claude"]["ref"] = "1" * 40
    save(config(home), rec)
    shutil.rmtree(home / ".agents/skills/dd-help")
    code, out = install(*ARGS, answers=FULL)
    assert code == 3, out
    assert "daily-dev update" in out["problems"][0]["message"] and "111111111111" in out["problems"][0]["message"]
    assert not (home / ".agents/skills/dd-help").exists(), "the refusal comes before any write"
    assert load(config(home)) == rec


def test_without_a_release_a_new_install_refuses_and_names_install_to(home, clone, upstream, install):  # noqa: F811
    git(upstream, "tag", "-d", "v0.1.0")
    code, out = install(*ARGS, answers=FULL)
    assert code == 3, out
    assert "no release" in out["problems"][0]["message"] and "install --to" in out["problems"][0]["message"]
    assert not config(home).exists() and not (home / ".claude").exists()


def test_a_new_install_refuses_when_the_remote_is_out_of_reach(home, clone, install, tmp_path):
    git(clone, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    code, out = install(*ARGS, "--dry-run", answers=FULL)
    assert code == 3 and "could not fetch" in out["problems"][0]["message"], out
    assert "run install again" in out["problems"][0]["message"] and "update" not in out["problems"][0]["message"]
    code, out = install(*ARGS, answers=FULL)
    assert code == 3 and "could not fetch" in out["problems"][0]["message"], out
    assert not config(home).exists() and not (home / ".claude").exists()


def test_an_existing_install_needs_no_fetch(home, clone, install, tmp_path):
    code, out = install(*ARGS, answers=FULL)
    assert code == 0, out["problems"]
    git(clone, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    shutil.rmtree(home / ".claude/skills/dd-help")
    code, out = install(*ARGS, answers=FULL)
    assert code == 0, out["problems"]
    assert (home / ".claude/skills/dd-help/SKILL.md").is_file()


def test_a_link_mode_install_follows_the_clone(home, clone, install):
    save(config(home), {"repoMode": "source"})
    answers = {**FULL, "repoMode": "source", "claude.skillMode": "link"}
    args = ("--edition", "claude", "--scope", "user", "--yes")
    code, out = install(*args, answers=answers)
    assert code == 0, out["problems"]
    head = head_commit(clone, "a maintainer's own commit")
    link = home / ".claude/skills/dd-help"
    link.unlink()
    code, out = install(*args, answers=answers)
    assert code == 0, out["problems"]
    assert link.is_symlink() and link.resolve() == (clone / "claude/skills/dd-help").resolve()
    assert (home / ".claude/skills/dd-head-only").is_symlink(), "a link-mode install has what the clone has"
    assert load(config(home))["claude"]["ref"] == head


def test_a_new_machine_keeps_no_clone_when_install_refuses(home, install, tmp_path, monkeypatch):
    from daily_dev.ops import clone as clone_op
    from tests.fixtures import make_full_clone

    shutil.rmtree(home / ".daily-dev" / "repo")
    source = make_full_clone(tmp_path / "upstream-home")  # no release
    monkeypatch.setattr(clone_op, "UPSTREAM", str(source))
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers={**FULL, "repoMode": "clone"})
    assert code == 3 and "install --to" in out["problems"][0]["message"], out
    assert not (home / ".daily-dev/repo").exists() and not config(home).exists()


def test_a_new_link_mode_install_needs_no_release_or_network(home, clone, upstream, install, tmp_path):  # noqa: F811
    git(upstream, "tag", "-d", "v0.1.0")
    git(clone, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    save(config(home), {"repoMode": "source"})
    answers = {**FULL, "repoMode": "source", "claude.skillMode": "link"}
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=answers)
    assert code == 0, out["problems"]
    assert (home / ".claude/skills/dd-help").is_symlink()
    assert load(config(home))["claude"]["ref"] == git(clone, "rev-parse", "HEAD")


def test_install_to_a_commit_on_the_default_branch(home, clone, upstream, install, push):  # noqa: F811
    commit = push(skill("dd-unreleased"), "unreleased", tag=None)
    code, out = install(*ARGS, "--to", commit, answers=FULL)
    assert code == 0, out["problems"]
    assert load(config(home))["claude"]["ref"] == commit and (home / ".claude/skills/dd-unreleased").is_dir()


def test_install_to_a_commit_off_the_default_branch_asks_first(home, clone, install):
    commit = head_commit(clone, "a local commit")
    code, out = install(*ARGS, "--to", commit, answers=FULL)
    assert code == 3 and "not on origin/main" in out["problems"][0]["message"], "--yes stops"
    assert not (home / ".claude").exists()
    code, out = install(*ARGS, "--to", commit, answers={**FULL, "offBranch": "install"})
    assert code == 3, "the answers file answers a question only the user may answer only when confirmed"
    code, out = install(*ARGS, "--to", commit, answers={**FULL, "offBranch": "install"}, confirm=True)
    assert code == 0, out["problems"]
    assert load(config(home))["claude"]["ref"] == commit and (home / ".claude/skills/dd-head-only").is_dir()


def test_install_to_rejects_a_refspec(home, clone, install):
    code, out = install(*ARGS, "--to", "+refs/heads/x:refs/heads/main", answers=FULL)
    assert code == 2 and not (home / ".claude").exists(), out
