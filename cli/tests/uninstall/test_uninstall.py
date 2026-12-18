"""What uninstall keeps, asks, and removes; the uninstall checks of scripts/test-dd-setup-blocks.py among them."""

import os
import shutil
from pathlib import Path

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
    assert {"/.daily-dev/", "/.claude/settings.local.json", "/CLAUDE.local.md"} <= set(lines)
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
