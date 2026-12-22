"""What uninstall keeps, asks, and removes; the uninstall checks of scripts/test-dd-setup-blocks.py among them."""

import json
import os
import shutil
from pathlib import Path

import pytest
import tomlkit

from tests.fixtures import git, make_repo
from tests.install.conftest import commands, load, save
from tests.uninstall.conftest import ALL, FULL, trash

USER_HOOK = "/usr/local/bin/my-own-guard.sh"
USER = ("--edition", "claude", "--scope", "user", "--yes")


def repo_args(root: Path, edition: str = "claude") -> tuple[str, ...]:
    return ("--edition", edition, "--scope", "repository", "--root", str(root), "--yes")


def test_the_users_own_hooks_rules_and_keys_survive(home, clone, install, uninstall):
    user_deny, user_allow = ["Read(./my-secrets/**)"], ["Bash(make *)"]
    hook = {"matcher": "Bash", "hooks": [{"type": "command", "command": USER_HOOK}]}
    save(
        home / ".claude/settings.json",
        {"model": "opus", "permissions": {"deny": user_deny, "allow": user_allow}, "hooks": {"PreToolUse": [hook]}},
    )
    install(*USER, answers=FULL)
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0, out["problems"]
    s = load(home / ".claude/settings.json")
    assert s == {
        "model": "opus",
        "permissions": {"deny": user_deny, "allow": user_allow},
        "hooks": {"PreToolUse": [hook]},
    }
    assert not (home / ".daily-dev/hooks").exists() and not (home / ".claude/skills").exists()
    assert "claude" not in load(home / ".daily-dev/config.json")


def test_a_rule_the_user_also_had_stays_after_uninstall(home, clone, install, uninstall):
    """A rule present before install is never recorded as managed, so uninstall leaves it."""
    base = load(clone / "claude/presets/dd-security-baseline.json")["deny"][0]
    save(home / ".claude/settings.json", {"permissions": {"deny": [base]}})
    install(*USER, answers=FULL)
    uninstall(*USER, answers=ALL)
    assert load(home / ".claude/settings.json") == {"permissions": {"deny": [base]}}


def test_shared_settings_stay_unless_the_user_agrees(home, clone, install, uninstall):
    install(*USER, answers=FULL)
    code, out = uninstall(*USER)
    assert code == 0, out["problems"]
    s = load(home / ".claude/settings.json")
    assert s["env"] == {"CLAUDE_CODE_ENABLE_TODO_TOOLS": "1"} and "statusLine" in s
    assert "Skill(dd-help)" in s["permissions"]["allow"]
    assert "hooks" not in s and "deny" not in s["permissions"]
    assert any("shared settings stayed" in n for n in out["notes"])


def test_the_shared_settings_question_recommends_keeping_them(home, clone, install, uninstall):
    install(*USER, answers=FULL)
    before = load(home / ".claude/settings.json")
    code, out = uninstall("--edition", "claude", "--scope", "user")
    assert code == 4, out
    [question] = [q for q in out["questions"] if q["id"] == "claude.removeShared"]
    first = question["options"][0]
    assert (first["value"], first["recommended"]) == ("keep", True), question
    assert [o["value"] for o in question["options"] if o["recommended"]] == ["keep"]
    assert load(home / ".claude/settings.json") == before, "nothing changes before every answer is in"


def test_a_customized_skill_is_asked_about_and_kept_by_default(home, clone, install, uninstall):
    install(*USER, answers=FULL)
    skill = home / ".claude/skills/dd-help/SKILL.md"
    skill.write_text("mine\n", encoding="utf-8")
    code, out = uninstall("--edition", "claude", "--scope", "user")
    assert code == 4
    assert "claude.removeCustomized.dd-help" in [q["id"] for q in out["questions"]]
    assert skill.read_text(encoding="utf-8") == "mine\n", "nothing changes before every answer is in"
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0 and skill.read_text(encoding="utf-8") == "mine\n"
    assert f"kept your customized skill: {skill.parent}" in out["warnings"]
    assert not (home / ".claude/skills/dd-config").exists()


def test_the_last_uninstall_without_a_trash_command_moves_everything_to_the_fallback_trash(
    home, clone, install, uninstall
):
    install(*USER, answers=FULL)
    (home / ".claude/skills/dd-help/SKILL.md").write_text("mine\n", encoding="utf-8")
    answers = {**ALL, "claude.removeCustomized.dd-help": "trash", "removeHome": "remove"}
    code, out = uninstall(*USER, answers=answers, confirm=True)
    assert code == 0, out["problems"]
    assert not (home / ".daily-dev").exists() and not (home / ".claude/skills").exists()
    assert (trash(home) / "dd-help/SKILL.md").read_text(encoding="utf-8") == "mine\n"
    assert (trash(home) / ".daily-dev/repo/claude").is_dir(), "the clone went to the trash, not away"


def test_the_home_question_is_only_the_users(home, clone, install, uninstall):
    install(*USER, answers=FULL)
    code, out = uninstall(*USER, answers={**ALL, "removeHome": "remove"})
    assert code == 0 and (home / ".daily-dev/repo").is_dir(), "--yes keeps the home without the user"
    assert any("only the user may answer" in w for w in out["warnings"])


def test_the_home_stays_while_another_install_remains(home, clone, install, uninstall):
    install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0, out["problems"]
    assert "removeHome" not in [q["id"] for q in out["questions"]]
    code, out = uninstall("--edition", "codex", "--scope", "user", answers=ALL)
    assert code == 4 and {"removeHome", "removeSelf"} <= {q["id"] for q in out["questions"]}


def test_several_installs_need_a_choice(home, clone, install, uninstall):
    install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    code, out = uninstall("--yes")
    assert code == 4 and [q["id"] for q in out["questions"]] == ["install"]
    code, out = uninstall("--yes", answers={**ALL, "install": "codex:user:"}, confirm=True)
    assert code == 0, out["problems"]
    assert "codex" not in load(home / ".daily-dev/config.json") and "claude" in load(home / ".daily-dev/config.json")
    code, out = uninstall("--edition", "codex", "--yes")
    assert code == 2 and "no recorded install matches" in out["problems"][0]["message"]


def test_stop_at_the_confirmation_changes_nothing(home, clone, install, uninstall):
    install(*USER, answers=FULL)
    before = load(home / ".claude/settings.json")
    code, out = uninstall("--edition", "claude", "--scope", "user", answers=ALL)
    assert code == 4 and "confirm" not in [q["id"] for q in out["questions"]], "confirmed once all else is known"
    answers = {**ALL, "claude.removeSections": "remove", "removeHome": "keep", "removeSelf": "keep"}
    code, out = uninstall("--edition", "claude", "--scope", "user", answers=answers, confirm=True)
    confirm = [q for q in out["questions"] if q["id"] == "confirm"]
    assert code == 4 and confirm and "dd-secret-guard.sh" in confirm[0]["text"], "the removal list is shown"
    code, out = uninstall(
        "--edition", "claude", "--scope", "user", answers={**answers, "confirm": "stop"}, confirm=True
    )
    assert code == 0 and out["changes"] == [] and load(home / ".claude/settings.json") == before


def test_nothing_recorded_is_not_an_error(home, uninstall):
    code, out = uninstall("--yes")
    assert code == 0 and out["changes"] == [] and "No Daily-Dev install is recorded." in out["notes"]
    assert not (home / ".daily-dev").exists(), "uninstall creates no Daily-Dev home"


def test_instruction_sections_go_and_the_users_stay(home, clone, install, uninstall):
    instr = home / ".claude/CLAUDE.md"
    instr.parent.mkdir(parents=True, exist_ok=True)
    instr.write_text("# My Rules\n\nBe kind.\n", encoding="utf-8")
    install(*USER, answers=FULL)
    text = instr.read_text(encoding="utf-8").replace("# Skill Loading\n", "# Skill Loading\n\nmy edit\n")
    instr.write_text(text + "\n# After\n\nmine too\n", encoding="utf-8")
    code, out = uninstall("--edition", "claude", "--scope", "user", answers=ALL)
    asked = next(q for q in out["questions"] if q["id"] == "claude.removeSections")
    assert code == 4 and "Skill Loading (edited)" in asked["text"]
    edited = instr.read_text(encoding="utf-8")
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0 and instr.read_text(encoding="utf-8") == edited, "--yes keeps sections the user edited"
    install(*USER, answers={**FULL, "claude.replaceSection.skill-loading": "keep"})
    code, out = uninstall(*USER, answers={**ALL, "claude.removeSections": "remove"})
    assert code == 0
    assert instr.read_text(encoding="utf-8") == "# My Rules\n\nBe kind.\n\n# After\n\nmine too\n"
    assert "my edit" in (trash(home) / "CLAUDE.md").read_text(encoding="utf-8"), "a copy went to the trash"


def test_codex_warns_when_your_hooks_move_to_a_new_position(home, clone, install, uninstall):
    install("--edition", "codex", "--scope", "user", "--yes", answers=FULL)
    hooks = load(home / ".codex/hooks.json")
    mine = {"matcher": "^Bash$", "hooks": [{"type": "command", "command": USER_HOOK}]}
    hooks["hooks"]["PreToolUse"].append(mine)
    save(home / ".codex/hooks.json", hooks)
    code, out = uninstall("--edition", "codex", "--scope", "user", "--yes", answers=ALL)
    assert code == 0, out["problems"]
    assert load(home / ".codex/hooks.json") == {"hooks": {"PreToolUse": [mine]}}
    assert any("may ask you to trust them again" in w for w in out["warnings"])


def test_codex_hooks_before_yours_keep_your_position(home, clone, install, uninstall):
    mine = {"matcher": "^Bash$", "hooks": [{"type": "command", "command": USER_HOOK}]}
    save(home / ".codex/hooks.json", {"hooks": {"PreToolUse": [mine]}})
    install("--edition", "codex", "--scope", "user", "--yes", answers=FULL)
    _, out = uninstall("--edition", "codex", "--scope", "user", "--yes", answers=ALL)
    assert load(home / ".codex/hooks.json") == {"hooks": {"PreToolUse": [mine]}}
    assert not any("trust them again" in w for w in out["warnings"])


def test_a_foreign_link_and_another_skill_folder_stay(home, clone, install, uninstall, tmp_path):
    (home / ".claude/skills").mkdir(parents=True)
    (home / ".claude/skills/dd-consult-oracle").symlink_to(tmp_path)
    (home / ".claude/skills/my-skill").mkdir()
    install(*USER, answers=FULL)
    code, _ = uninstall(*USER, answers=ALL)
    assert code == 0
    assert (home / ".claude/skills/dd-consult-oracle").readlink() == tmp_path
    assert (home / ".claude/skills/my-skill").is_dir() and not (home / ".claude/skills/dd-help").exists()


def test_the_python_shims_folder_goes_and_a_folder_of_the_users_stays(home, clone, install, uninstall):
    hooks = home / ".daily-dev/hooks/claude"
    install(*USER, answers=FULL)
    assert (hooks / "dd-python-shims/python3").is_file() and (hooks / "dd-python-policy.sh").is_file()
    (hooks / "dd-my-own").mkdir()
    code, _ = uninstall(*USER, answers=ALL)
    assert code == 0
    assert sorted(p.name for p in hooks.iterdir()) == ["dd-my-own"], "only the folders Daily-Dev ships go"


def test_a_linked_shims_folder_is_left_as_it_is(home, clone, install, tmp_path):
    hooks, elsewhere = home / ".daily-dev/hooks/claude", tmp_path / "elsewhere"
    hooks.mkdir(parents=True)
    elsewhere.mkdir()
    (hooks / "dd-python-shims").symlink_to(elsewhere)
    code, out = install(*USER, answers=FULL)
    assert code == 0, out["problems"]
    assert (hooks / "dd-python-shims").readlink() == elsewhere and not any(elsewhere.iterdir())
    assert any("dd-python-shims is a link" in w for w in out["warnings"])


def test_linked_skills_go_as_links(home, clone, install, uninstall):
    save(home / ".daily-dev/config.json", {"repoMode": "source"})
    install(*USER, answers={**FULL, "claude.skillMode": "link"})
    assert (home / ".claude/skills/dd-help").is_symlink()
    code, _ = uninstall(*USER, answers=ALL)
    assert code == 0 and not os.path.lexists(home / ".claude/skills/dd-help")
    assert (clone / "claude/skills/dd-help/SKILL.md").is_file(), "the clone's skill stays"


def test_repository_uninstall_keeps_the_exclude_lines_a_worktree_shares(home, clone, install, uninstall):
    root = make_repo(home / "work")
    tree = home / "work-feature"
    git(root, "worktree", "add", "-q", "-b", "feature", str(tree))
    for r in (root, tree):
        code, out = install(*repo_args(r), answers=FULL)
        assert code == 0, out["problems"]
    exclude = root / ".git/info/exclude"
    code, out = uninstall(*repo_args(root), answers=ALL)
    assert code == 0, out["problems"]
    assert "/.claude/skills/dd-*/" in exclude.read_text(encoding="utf-8")
    assert any("shares it" in w for w in out["warnings"])
    code, out = uninstall(*repo_args(tree), answers=ALL)
    assert code == 0, out["problems"]
    lines = exclude.read_text(encoding="utf-8").splitlines()
    assert "/.claude/skills/dd-*/" not in lines and "/.claude/hooks/dd-*.sh" not in lines
    assert {"/.claude/settings.local.json", "/CLAUDE.local.md"} <= set(lines)
    assert not list((home / ".daily-dev/projects").glob("*.json")), "an empty record file goes"


def test_repository_uninstall_leaves_the_team_mcp_servers(home, clone, install, uninstall):
    root = make_repo(home / "work")
    save(root / ".daily-dev.json", {"mcpServers": {"serena": {"enabled": True}}})
    install(*repo_args(root), answers=FULL)
    before = (root / ".mcp.json").read_bytes()
    code, out = uninstall(*repo_args(root), answers=ALL)
    assert code == 0, out["problems"]
    assert (root / ".mcp.json").read_bytes() == before
    assert any("team settings" in n for n in out["notes"])
    assert (root / ".daily-dev/bin/dd-config").is_file(), "the project's .daily-dev folder is never touched"


def test_a_committed_repository_install_lists_the_removals_to_commit(home, clone, install, uninstall):
    root = make_repo(home / "team")
    answers = {**FULL, "claude.skillsTracked": "commit", "claude.instructions": "CLAUDE.md"}
    install(*repo_args(root), answers=answers)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "daily-dev")
    code, out = uninstall(*repo_args(root), answers=ALL)
    assert code == 0, out["problems"]
    assert str(root / ".claude/settings.json") in out["commit"] and str(root / "CLAUDE.md") in out["commit"]
    assert any(n.startswith("Commit these removals yourself") for n in out["notes"])


def test_claude_user_servers_go_through_the_claude_cli(home, clone, install, uninstall, tools):
    save(home / ".daily-dev/config.json", {"settings": {"mcpServers": {"linear": {"enabled": True}}}})
    install(*USER, answers=FULL)
    assert load(home / ".daily-dev/config.json")["claude"]["mcpServers"]["managed"] == ["linear"]
    save(home / ".claude.json", {"mcpServers": {"linear": {"url": "x"}, "mine": {"url": "y"}}})
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0, out["problems"]
    calls = tools.read_text(encoding="utf-8")
    assert "mcp remove -s user linear" in calls and "remove -s user mine" not in calls
    assert any("claude mcp logout" in n and "linear" in n for n in out["notes"])
    assert load(home / ".daily-dev/config.json")["settings"] == {"mcpServers": {"linear": {"enabled": True}}}


def test_codex_user_servers_lose_only_their_tables(home, clone, install, uninstall):
    save(home / ".daily-dev/config.json", {"settings": {"mcpServers": {"linear": {"enabled": True}}}})
    (home / ".codex").mkdir()
    (home / ".codex/config.toml").write_text('[mcp_servers.mine]\ncommand = "x"\n', encoding="utf-8")
    install("--edition", "codex", "--scope", "user", "--yes", answers=FULL)
    code, out = uninstall("--edition", "codex", "--scope", "user", "--yes", answers=ALL)
    assert code == 0, out["problems"]
    assert tomlkit.parse((home / ".codex/config.toml").read_text(encoding="utf-8")).unwrap() == {
        "mcp_servers": {"mine": {"command": "x"}}
    }


def test_codex_repository_trust_stays_unless_asked(home, clone, install, uninstall):
    root = make_repo(home / "work")
    install(*repo_args(root, "codex"), answers={**FULL, "codex.trust": "add"}, confirm=True)
    user_toml = home / ".codex/config.toml"
    assert "trust_level" in user_toml.read_text(encoding="utf-8")
    code, out = uninstall(*repo_args(root, "codex"), answers=ALL)
    assert code == 0 and "trust_level" in user_toml.read_text(encoding="utf-8")
    install(*repo_args(root, "codex"), answers=FULL)
    code, out = uninstall(*repo_args(root, "codex"), answers={**ALL, "codex.removeTrust": "remove"})
    assert code == 0, out["problems"]
    assert not user_toml.exists(), "a config.toml that held only the trust entry goes"


def test_self_runs_uv_tool_uninstall(home, clone, install, uninstall, tools):
    install(*USER, answers=FULL)
    code, out = uninstall(*USER, "--self", answers=ALL)
    assert code == 0, out["problems"]
    assert "uv tool uninstall daily-dev" in tools.read_text(encoding="utf-8")
    code, out = uninstall("--self", "--yes")
    assert code == 0 and tools.read_text(encoding="utf-8").count("tool uninstall daily-dev") == 2


def test_the_cli_stays_unless_the_user_asks(home, clone, install, uninstall, tools):
    install(*USER, answers=FULL)
    uninstall(*USER, answers={**ALL, "removeSelf": "remove"})
    assert "tool uninstall" not in tools.read_text(encoding="utf-8"), "--yes never removes the CLI"


def test_install_can_uninstall_the_other_scope_first(home, clone, install):
    install(*USER, answers=FULL)
    root = make_repo(home / "work")
    code, out = install(*repo_args(root), answers=FULL)
    assert code == 3 and out["problems"][0]["code"] == "scope-conflict", "--yes answers Stop"
    answers = {**FULL, **ALL, "claude.otherScope": "uninstall"}
    code, out = install(*repo_args(root), "--dry-run", answers=answers, confirm=True)
    assert code == 0, out["problems"]
    assert (home / ".claude/skills/dd-help").is_dir() and not (root / ".claude").exists()
    code, out = install(*repo_args(root), answers=answers, confirm=True)
    assert code == 0, out["problems"]
    assert not (home / ".claude/skills/dd-help").exists() and "claude" not in load(home / ".daily-dev/config.json")
    assert (root / ".claude/skills/dd-help").is_dir()
    assert commands(load(root / ".claude/settings.json")["hooks"], "Stop")


def test_install_refuses_before_removing_when_a_kept_skill_would_shadow(home, clone, install):
    install(*USER, answers=FULL)
    (home / ".claude/skills/dd-help/SKILL.md").write_text("mine\n", encoding="utf-8")
    root = make_repo(home / "work")
    answers = {**FULL, **ALL, "claude.otherScope": "uninstall", "claude.confirmUninstall": "remove"}
    for extra in (("--dry-run",), ()):
        code, out = install(*repo_args(root), *extra, answers=answers, confirm=True)
        assert code == 3 and "would shadow" in out["problems"][0]["message"]
    assert load(home / ".daily-dev/config.json")["claude"]["ref"], "the User install is untouched"
    assert (home / ".claude/skills/dd-config").is_dir() and not (root / ".claude").exists()


def test_install_for_both_editions_removes_nothing_when_one_stops(home, clone, install):
    root = make_repo(home / "work")
    for edition in ("claude", "codex"):
        install(*repo_args(root, edition), answers=FULL)
    answers = {**FULL, **ALL, "claude.otherScope": "uninstall", "claude.confirmUninstall": "remove"}
    code, out = install("--edition", "all", "--scope", "user", "--yes", answers=answers, confirm=True)
    assert code == 3 and out["problems"][0]["code"] == "scope-conflict"
    assert (root / ".claude/skills/dd-help").is_dir(), "the Claude install stays when the Codex check refuses"


def test_install_confirms_the_other_install_removal_list(home, clone, install):
    install(*USER, answers=FULL)
    root = make_repo(home / "work")
    answers = {**FULL, **ALL, "claude.otherScope": "uninstall", "claude.removeSections": "remove"}
    code, out = install(
        "--edition", "claude", "--scope", "repository", "--root", str(root), answers=answers, confirm=True
    )
    asked = [q for q in out["questions"] if q["id"] == "claude.confirmUninstall"]
    assert code == 4 and asked and "dd-secret-guard.sh" in asked[0]["text"]
    code, out = install(*repo_args(root), answers={**answers, "claude.confirmUninstall": "stop"}, confirm=True)
    assert code == 3 and (home / ".claude/skills/dd-help").is_dir()


def test_several_installs_in_the_other_scope_are_not_offered(home, clone, install):
    for name in ("a", "b"):
        install(*repo_args(make_repo(home / name)), answers=FULL)
    code, out = install(*USER, answers={**FULL, "claude.otherScope": "uninstall"}, confirm=True)
    assert code == 3 and str(home / "a") in out["problems"][0]["message"]
    assert (home / "a/.claude/skills/dd-help").is_dir() and (home / "b/.claude/skills/dd-help").is_dir()


def test_codex_project_instructions_are_found_through_the_record(home, clone, install, uninstall, monkeypatch):
    project = make_repo(home / "project")
    (project / "AGENTS.md").write_text("# Team\n\nShip small.\n", encoding="utf-8")
    monkeypatch.chdir(project)
    args = ("--edition", "codex", "--scope", "user", "--yes")
    code, out = install(*args, answers={**FULL, "codex.instructionsTarget": "both"})
    assert code == 0, out["problems"]
    assert load(home / ".daily-dev/config.json")["codex"]["instructionsFiles"] == [str(project / "AGENTS.md")]
    team = make_repo(home / "team")
    team_text = "# Team\n\n# Skill Loading\n\nthe team's own text\n"
    (team / "AGENTS.md").write_text(team_text, encoding="utf-8")
    monkeypatch.chdir(team)
    code, out = uninstall(*args, answers={**ALL, "codex.removeSections": "remove"})
    assert code == 0, out["problems"]
    assert (project / "AGENTS.md").read_text(encoding="utf-8") == "# Team\n\nShip small.\n"
    assert (team / "AGENTS.md").read_text(encoding="utf-8") == team_text, "an unrecorded file is never touched"
    assert str(project / "AGENTS.md") in out["commit"]


def test_a_deleted_repository_can_still_be_uninstalled(home, clone, install, uninstall):
    root = make_repo(home / "work")
    install(*repo_args(root), answers=FULL)
    shutil.rmtree(root)
    code, out = uninstall("--edition", "claude", "--root", str(root), "--yes", answers=ALL)
    assert code == 0, out["problems"]
    assert not list((home / ".daily-dev/projects").glob("*.json"))


def test_a_broken_other_record_does_not_block_uninstall(home, clone, install, uninstall):
    a, b = make_repo(home / "a"), make_repo(home / "b")
    for root in (a, b):
        install(*repo_args(root), answers=FULL)
    shutil.rmtree(b / ".git")
    code, out = uninstall(*repo_args(a), answers=ALL)
    assert code == 0, out["problems"]


def test_a_user_hook_in_the_repository_hooks_folder_stays(home, clone, install, uninstall):
    root = make_repo(home / "work")
    install(*repo_args(root), answers=FULL)
    s = load(root / ".claude/settings.json")
    mine = {"hooks": [{"type": "command", "command": 'f="$CLAUDE_PROJECT_DIR"/.claude/hooks/lint.sh; exec "$f"'}]}
    s["hooks"]["Stop"].append(mine)
    save(root / ".claude/settings.json", s)
    (root / ".claude/hooks/lint.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    code, out = uninstall(*repo_args(root), answers=ALL)
    assert code == 0, out["problems"]
    assert load(root / ".claude/settings.json")["hooks"] == {"Stop": [mine]}
    assert (root / ".claude/hooks/lint.sh").is_file()


def test_a_linked_settings_file_is_emptied_where_it_points(home, clone, install, uninstall, tmp_path):
    dotfiles = tmp_path / "dotfiles"
    dotfiles.mkdir()
    (dotfiles / "hooks.json").write_text('{"hooks": {}}\n', encoding="utf-8")
    (home / ".codex").mkdir()
    (home / ".codex/hooks.json").symlink_to(dotfiles / "hooks.json")
    install("--edition", "codex", "--scope", "user", "--yes", answers=FULL)
    assert "dd-secret-guard" in (dotfiles / "hooks.json").read_text(encoding="utf-8")
    code, out = uninstall("--edition", "codex", "--scope", "user", "--yes", answers=ALL)
    assert code == 0, out["problems"]
    assert (home / ".codex/hooks.json").is_symlink()
    assert load(dotfiles / "hooks.json") == {"hooks": {}}


def test_shared_settings_the_user_already_had_stay(home, clone, install, uninstall):
    (home / ".codex").mkdir()
    (home / ".codex/config.toml").write_text("[agents]\nmax_threads = 16\n", encoding="utf-8")
    save(home / ".claude/settings.json", {"env": {"CLAUDE_CODE_ENABLE_TODO_TOOLS": "1"}})
    install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    rec = load(home / ".daily-dev/config.json")
    assert "agents.max_threads" not in rec["codex"]["settingsAdded"]
    assert "env.CLAUDE_CODE_ENABLE_TODO_TOOLS" not in rec["claude"]["settingsAdded"]
    for edition in ("claude", "codex"):
        code, out = uninstall("--edition", edition, "--scope", "user", "--yes", answers=ALL)
        assert code == 0, out["problems"]
    assert (home / ".codex/config.toml").read_text(encoding="utf-8") == "[agents]\nmax_threads = 16\n"
    assert load(home / ".claude/settings.json") == {"env": {"CLAUDE_CODE_ENABLE_TODO_TOOLS": "1"}}


def _shared(home: Path, edition: str, root: Path | None) -> dict:
    """The shared settings install writes that are in place now, by key."""
    base = root or home
    if edition == "codex":
        toml = base / ".codex/config.toml"
        doc = tomlkit.parse(toml.read_text(encoding="utf-8")) if toml.is_file() else {}
        found = {"tools.update_plan.enabled": doc.get("tools", {}).get("update_plan", {}).get("enabled")}
        return {k: v for k, v in found.items() if v is not None}
    s = load(base / ".claude/settings.json") if (base / ".claude/settings.json").is_file() else {}
    sl_file = base / (".claude/settings.local.json" if root else ".claude/settings.json")
    sl = load(sl_file) if sl_file.is_file() else {}
    found = {
        "env": s.get("env", {}).get("CLAUDE_CODE_ENABLE_TODO_TOOLS"),
        "statusLine": sl.get("statusLine"),
        "Skill(dd-help)": "Skill(dd-help)" in sl.get("permissions", {}).get("allow", []) or None,
    }
    return {k: v for k, v in found.items() if v is not None}


@pytest.mark.parametrize("edition", ["claude", "codex"])
@pytest.mark.parametrize("scope", ["user", "repository"])
def test_kept_shared_settings_stay_claimed_until_a_later_uninstall_removes_them(
    home, clone, install, uninstall, run, monkeypatch, edition, scope
):
    root = make_repo(home / "work") if scope == "repository" else None
    args = ("--edition", edition, *(repo_args(root, edition)[2:] if root else ("--scope", "user", "--yes")))
    install(*args, answers=FULL)
    shared = _shared(home, edition, root)
    assert shared, "install wrote the shared settings"
    code, out = uninstall(*args)  # --yes keeps the shared settings
    assert code == 0, out["problems"]
    assert any("shared settings stayed" in n for n in out["notes"])
    assert _shared(home, edition, root) == shared
    record = home / ".daily-dev/config.json" if root is None else next((home / ".daily-dev/projects").glob("*.json"))
    claim = load(record)[edition]
    assert set(claim) <= {"settingsAdded", "skillRules", "root"} and claim["settingsAdded"], claim
    monkeypatch.chdir(root or home)
    status = json.loads(run("status", "--json").stdout)
    assert status["installs"] == {"claude": None, "codex": None}, "a claim is no install"
    findings = {f["id"]: f for f in json.loads(run("doctor", "--json").stdout)["findings"]}
    assert "install.none" in findings, findings
    kept = findings["install.sharedKept"]
    assert (kept["severity"], kept["fix"]) == ("note", "user") and "daily-dev uninstall" in kept["message"], kept

    code, out = uninstall("--edition", edition, *(("--root", str(root)) if root else ()))
    assert code == 4, out
    asked = [q["id"] for q in out["questions"] if q["id"].startswith(edition)]
    assert asked == [f"{edition}.removeShared"], "only the shared settings are asked"
    code, out = uninstall(*args, answers={f"{edition}.removeShared": "keep"})
    assert code == 0 and _shared(home, edition, root) == shared and edition in load(record), "keep keeps the claim"

    code, out = uninstall(*args, answers={f"{edition}.removeShared": "remove"})
    assert code == 0, out["problems"]
    assert _shared(home, edition, root) == {}
    assert not record.exists() if root else edition not in load(record)
    assert not any("shared settings stayed" in n for n in out["notes"])
    code, out = uninstall(*args)
    assert code == 0 and out["changes"] == [] and "No Daily-Dev install is recorded." in out["notes"]


def test_a_claim_keeps_only_the_shared_settings_that_still_hold_daily_devs_value(home, clone, install, uninstall):
    install(*USER, answers=FULL)
    s = load(home / ".claude/settings.json")
    s["statusLine"] = {"type": "command", "command": "mine"}
    save(home / ".claude/settings.json", s)
    uninstall(*USER)
    claim = load(home / ".daily-dev/config.json")["claude"]
    assert claim["settingsAdded"] == ["env.CLAUDE_CODE_ENABLE_TODO_TOOLS"], "the changed status line is the user's"
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0, out["problems"]
    s = load(home / ".claude/settings.json")
    assert s.get("statusLine") == {"type": "command", "command": "mine"} and "env" not in s


def test_no_claim_stays_when_no_shared_setting_is_left(home, clone, install, uninstall):
    """With nothing left to claim, a kept answer leaves no record, and no note promises another question."""
    install(*USER, answers=FULL)
    s = load(home / ".claude/settings.json")
    for key in ("env", "statusLine", "permissions"):
        s.pop(key, None)
    save(home / ".claude/settings.json", s)
    code, out = uninstall(*USER)
    assert code == 0, out["problems"]
    assert "claude" not in load(home / ".daily-dev/config.json")
    assert not any("shared settings stayed" in n for n in out["notes"])


def test_the_home_and_cli_questions_say_that_removing_drops_a_kept_claim(home, clone, install, uninstall):
    install(*USER, answers=FULL)
    plain = ("--edition", "claude", "--scope", "user")
    code, out = uninstall(*plain, answers=ALL)
    texts = {q["id"]: q["text"] for q in out["questions"]}
    assert code == 4 and "claimed" not in texts["removeHome"] and "claimed" not in texts["removeSelf"], texts
    code, out = uninstall(*plain, answers={"claude.removeShared": "keep"})
    texts = {q["id"]: q["text"] for q in out["questions"]}
    assert code == 4 and "no later run can remove those settings" in texts["removeHome"], texts
    assert "until a reinstalled daily-dev uninstalls them" in texts["removeSelf"], texts
    code, out = uninstall(*USER, answers={"claude.removeShared": "keep", "removeHome": "remove"}, confirm=True)
    assert code == 0, out["problems"]
    assert not (home / ".daily-dev").exists(), "removing the home drops the claim with it"
    assert _shared(home, "claude", None), "the kept settings stay"
    assert not any("shared settings stayed" in n for n in out["notes"]), "no claim is left to ask about them"


def _claim(home: Path, install, uninstall, edition: str = "claude") -> dict:
    install("--edition", edition, "--scope", "user", "--yes", answers=FULL)
    code, out = uninstall("--edition", edition, "--scope", "user", "--yes")
    assert code == 0, out["problems"]
    claim = load(home / ".daily-dev/config.json")[edition]
    assert set(claim) <= {"settingsAdded", "skillRules"}, claim
    return claim


def test_a_real_install_is_picked_before_a_claim(home, clone, install, uninstall):
    _claim(home, install, uninstall)
    install("--edition", "codex", "--scope", "user", "--yes", answers=FULL)
    code, out = uninstall("--yes", answers=ALL)
    assert code == 0, out
    assert [t["edition"] for t in out["targets"]] == ["codex"], "the install, never the claim, without a pick"
    assert "claude" in load(home / ".daily-dev/config.json")
    code, out = uninstall("--yes", answers=ALL)
    assert code == 0 and [t["edition"] for t in out["targets"]] == ["claude"], "only a claim is left, so it goes"
    assert "claude" not in load(home / ".daily-dev/config.json")


def test_several_claims_are_picked_with_a_label_that_says_so(home, clone, install, uninstall):
    _claim(home, install, uninstall, "claude")
    _claim(home, install, uninstall, "codex")
    code, out = uninstall()
    [pick] = [q for q in out["questions"] if q["id"] == "install"]
    labels = [o["label"] for o in pick["options"]]
    assert code == 4 and all(label.endswith("(shared settings kept)") for label in labels), labels
    code, out = uninstall("--all", "--yes", answers={"claude.removeShared": "remove", "codex.removeShared": "remove"})
    assert code == 0 and {"claude", "codex"}.isdisjoint(load(home / ".daily-dev/config.json")), out


def test_all_with_kept_shared_settings_leaves_each_claim(home, clone, install, uninstall):
    install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    code, out = uninstall("--all", "--yes")
    assert code == 0, out["problems"]
    rec = load(home / ".daily-dev/config.json")
    assert all(set(rec[e]) <= {"settingsAdded", "skillRules"} for e in ("claude", "codex")), rec
    code, out = uninstall("--all", "--yes")
    assert code == 0 and {"claude", "codex"} <= set(load(home / ".daily-dev/config.json")), "keep keeps them"


def test_self_warns_that_a_kept_claim_stays_without_the_cli(home, clone, install, uninstall, tools):
    install(*USER, answers=FULL)
    code, out = uninstall(*USER, "--self", answers=ALL)
    assert code == 0 and not any("stay claimed" in w for w in out["warnings"]), out["warnings"]
    install(*USER, answers=FULL)
    code, out = uninstall(*USER, "--self")
    assert code == 0, out["problems"]
    assert tools.read_text(encoding="utf-8").count("tool uninstall daily-dev") == 2, "the CLI still goes"
    assert any("stay claimed in" in w and "reinstalled daily-dev" in w for w in out["warnings"]), out["warnings"]


def test_a_claim_with_nothing_left_goes_unasked(home, clone, install, uninstall):
    _claim(home, install, uninstall)
    s = load(home / ".claude/settings.json")
    for key in ("env", "statusLine", "permissions"):
        s.pop(key, None)
    save(home / ".claude/settings.json", s)
    code, out = uninstall()
    ids = [q["id"] for q in out["questions"]]
    assert "claude.removeShared" not in ids and "confirm" not in ids, ids
    code, out = uninstall("--yes")
    assert code == 0, out["problems"]
    assert "claude" not in load(home / ".daily-dev/config.json")
    assert {"key": "claude", "action": "removed"}.items() <= out["changes"][0].items(), out["changes"]


def test_a_claim_run_notes_only_what_it_touched(home, clone, install, uninstall):
    root = make_repo(home / "work")
    install(*repo_args(root), answers=FULL)
    uninstall(*repo_args(root))
    code, out = uninstall(*repo_args(root))  # --yes keeps them again
    assert code == 0, out["problems"]
    assert not any("Left in place" in n or "MCP" in n for n in out["notes"]), out["notes"]
    assert any("shared settings stayed" in n for n in out["notes"])


def test_a_claim_is_removed_without_the_clone(home, clone, install, uninstall, tmp_path):
    _claim(home, install, uninstall)
    shutil.move(clone, tmp_path / "moved-clone")
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0, out["problems"]
    assert _shared(home, "claude", None) == {} and "claude" not in load(home / ".daily-dev/config.json")


def test_a_repository_claim_is_no_conflict_for_a_user_install(home, clone, install, uninstall, run, monkeypatch):
    root = make_repo(home / "work")
    install(*repo_args(root), answers=FULL)
    uninstall(*repo_args(root))
    code, out = install(*USER, answers=FULL)
    assert code == 0, out["problems"]
    monkeypatch.chdir(root)
    findings = {f["id"] for f in json.loads(run("doctor", "--all", "--json").stdout)["findings"]}
    assert "scope.both" not in findings and "install.sharedKept" in findings, findings
    status = json.loads(run("status", "--json").stdout)["installs"]["claude"]
    assert status["scope"] == "user" and "install.sharedKept" not in status["reasons"], status


def test_install_notes_the_claim_its_other_scope_uninstall_kept(home, clone, install):
    install(*USER, answers=FULL)
    root = make_repo(home / "work")
    answers = {**FULL, "claude.otherScope": "uninstall"}
    code, out = install(*repo_args(root), answers=answers, confirm=True)
    assert code == 0, out["problems"]
    assert set(load(home / ".daily-dev/config.json")["claude"]) <= {"settingsAdded", "skillRules"}
    assert any("stayed; a later daily-dev uninstall can remove them" in n for n in out["notes"]), out["notes"]
    root2 = make_repo(home / "work2")
    install(*repo_args(root2), answers=FULL)
    code, out = install(*repo_args(root), answers={**answers, **ALL}, confirm=True)
    assert not any("a later daily-dev uninstall" in n for n in out["notes"]), "nothing was uninstalled this time"


def test_a_fresh_install_adopts_the_claim_an_uninstall_kept(home, clone, install, uninstall):
    install(*USER, answers=FULL)
    uninstall(*USER)
    claim = load(home / ".daily-dev/config.json")["claude"]
    code, out = install(*USER, answers=FULL)
    assert code == 0, out["problems"]
    rec = load(home / ".daily-dev/config.json")["claude"]
    assert set(claim["settingsAdded"]) <= set(rec["settingsAdded"]) and set(claim["skillRules"]) <= set(
        rec["skillRules"]
    )
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0, out["problems"]
    assert _shared(home, "claude", None) == {}, "the adopted claim goes with the install"


def test_an_empty_claim_with_the_home_going_still_confirms_the_list(home, clone, install, uninstall):
    _claim(home, install, uninstall)
    s = load(home / ".claude/settings.json")
    for key in ("env", "statusLine", "permissions"):
        s.pop(key, None)
    save(home / ".claude/settings.json", s)
    code, out = uninstall(answers={"removeHome": "remove", "removeSelf": "keep"}, confirm=True)
    [confirm] = [q for q in out["questions"] if q["id"] == "confirm"]
    assert code == 4 and str(home / ".daily-dev") in confirm["text"], out
    assert (home / ".daily-dev/repo").is_dir(), "nothing goes before the list is confirmed"
    code, out = uninstall(answers={"removeHome": "remove", "removeSelf": "keep", "confirm": "remove"}, confirm=True)
    assert code == 0 and not (home / ".daily-dev").exists(), out["problems"]


def test_a_claim_run_does_not_ask_about_the_codex_trust_again(home, clone, install, uninstall):
    root = make_repo(home / "work")
    install(*repo_args(root, "codex"), answers={**FULL, "codex.trust": "add"}, confirm=True)
    user_toml = home / ".codex/config.toml"
    code, out = uninstall(*repo_args(root, "codex"))  # --yes keeps the trust entry and the shared settings
    assert code == 0 and "trust_level" in user_toml.read_text(encoding="utf-8"), out["problems"]
    code, out = uninstall("--edition", "codex", "--root", str(root))
    asked = [q["id"] for q in out["questions"] if q["id"].startswith("codex")]
    assert code == 4 and asked == ["codex.removeShared"], asked
    code, out = uninstall(*repo_args(root, "codex"), answers={"codex.removeShared": "remove"})
    assert code == 0 and "trust_level" in user_toml.read_text(encoding="utf-8"), "the trust entry stays"


def test_all_offers_the_home_and_cli_questions_with_the_claim_warning(home, clone, install, uninstall):
    install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    answers: dict = {}
    while True:
        code, out = uninstall("--all", answers=answers, confirm=True)
        rest = [q for q in out.get("questions", []) if q["id"] not in answers]
        if code != 4 or {"removeHome", "removeSelf"} & {q["id"] for q in rest}:
            break
        answers.update({q["id"]: q["options"][0]["value"] for q in rest})  # keep the shared settings, confirm
    texts = {q["id"]: q["text"] for q in out["questions"]}
    assert "no later run can remove those settings" in texts["removeHome"], texts
    assert "until a reinstalled daily-dev uninstalls them" in texts["removeSelf"], texts


def test_uninstall_leaves_an_old_global_line_and_names_it(home, clone, install, uninstall):
    install(*USER, answers=FULL)
    ignore = home / ".config/git/ignore"
    ignore.parent.mkdir(parents=True, exist_ok=True)
    ignore.write_text(".daily-dev/\n", encoding="utf-8")
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0, out["problems"]
    assert ignore.read_text(encoding="utf-8") == ".daily-dev/\n"
    assert any("still ignores .daily-dev/" in n and "daily-dev doctor" in n for n in out["notes"]), out["notes"]
