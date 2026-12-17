"""``install --reconfigure`` asks every recorded choice again and applies or undoes each change."""

import tomlkit

from tests.fixtures import git, install_user_resolver, make_repo
from tests.install.conftest import load, save
from tests.uninstall.conftest import FULL, fallback_trash  # noqa: F401 - never a system trash command

USER = ("--edition", "claude", "--scope", "user", "--yes")


def config(home):
    return home / ".daily-dev" / "config.json"


def test_auto_mode_removes_the_skill_rules_and_keeps_the_users_own(home, clone, install):
    code, out = install(*USER, answers=FULL)
    assert code == 0, out
    sl = home / ".claude/settings.json"
    data = load(sl)
    data["permissions"]["allow"].append("Bash(my-tool *)")
    save(sl, data)
    assert "Skill(dd-help)" in data["permissions"]["allow"]
    code, out = install(*USER, "--reconfigure", answers={**FULL, "claude.autoMode": "auto"})
    assert code == 0, out
    allow = load(sl)["permissions"]["allow"]
    assert not [r for r in allow if r.startswith("Skill(")] and "Bash(my-tool *)" in allow
    assert load(config(home))["claude"]["autoMode"] == "auto"
    code, out = install(*USER, "--reconfigure", answers={**FULL, "claude.autoMode": "add"})
    assert code == 0 and "Skill(dd-help)" in load(sl)["permissions"]["allow"]


def test_the_codex_optional_settings_turn_off(home, clone, install):
    args = ("--edition", "codex", "--scope", "user", "--yes")
    code, out = install(*args, answers=FULL)
    assert code == 0, out
    toml = home / ".codex/config.toml"
    assert "max_threads" in toml.read_text(encoding="utf-8")
    off = {**FULL, "codex.userInput": "skip", "codex.maxThreads": "skip"}
    code, out = install(*args, "--reconfigure", answers=off)
    assert code == 0, out
    doc = tomlkit.parse(toml.read_text(encoding="utf-8")).unwrap()
    assert "agents" not in doc and "default_mode_request_user_input" not in doc.get("features", {})
    assert doc["tools"]["update_plan"]["enabled"] is True, "the plan tool is no optional setting"
    added = load(config(home))["codex"]["settingsAdded"]
    assert "agents.max_threads" not in added and "features.default_mode_request_user_input" not in added
    code, again = install(*args, answers=off)
    assert code == 0 and again["changes"] == []


def test_a_trust_entry_install_did_not_record_is_not_removed(home, clone, install):
    root = make_repo(home / "trusted")
    args = ("--edition", "codex", "--scope", "repository", "--root", str(root), "--yes")
    answers = {**FULL, "codex.trust": "add"}
    code, out = install(*args, answers=answers, confirm=True)
    assert code == 0, out
    before = (home / ".codex/config.toml").read_text(encoding="utf-8")
    code, out = install(*args, "--reconfigure", answers={**answers, "codex.trust": "prompt"}, confirm=True)
    assert code == 3 and "trust_level" in out["problems"][0]["message"], out
    assert (home / ".codex/config.toml").read_text(encoding="utf-8") == before


def test_tracking_the_skills_drops_the_exclude_lines(home, clone, install):
    root = make_repo(home / "team")
    args = ("--edition", "claude", "--scope", "repository", "--root", str(root), "--yes")
    code, out = install(*args, answers=FULL)
    assert code == 0, out
    exclude = root / ".git/info/exclude"
    assert "/.claude/skills/" in exclude.read_text(encoding="utf-8")
    code, out = install(*args, "--reconfigure", answers={**FULL, "claude.skillsTracked": "commit"})
    assert code == 0, out
    assert "/.claude/skills/" not in exclude.read_text(encoding="utf-8")
    assert "/CLAUDE.local.md" in exclude.read_text(encoding="utf-8"), "the personal file stays ignored"
    assert (
        next((home / ".daily-dev/projects").glob("*.json")).read_text(encoding="utf-8").count('"skillsTracked": true')
    )


def test_untracking_committed_skills_refuses_with_the_git_command(home, clone, install):
    root = make_repo(home / "team")
    args = ("--edition", "claude", "--scope", "repository", "--root", str(root), "--yes")
    tracked = {**FULL, "claude.skillsTracked": "commit"}
    code, out = install(*args, answers=tracked)
    assert code == 0, out
    git(root, "add", ".claude")
    code, out = install(*args, "--reconfigure", answers={**tracked, "claude.skillsTracked": "keep"})
    assert code == 3 and "rm -r --cached" in out["problems"][0]["message"], out


def test_moving_the_instructions_moves_only_daily_devs_sections(home, clone, install):
    root = make_repo(home / "team")
    args = ("--edition", "claude", "--scope", "repository", "--root", str(root), "--yes")
    code, out = install(*args, answers=FULL)
    assert code == 0, out
    local = root / "CLAUDE.local.md"
    text = local.read_text(encoding="utf-8")
    local.write_text("# Mine\n\nmy own rules\n\n" + text.replace("\n", "\nedited by me\n", 1), encoding="utf-8")
    code, out = install(*args, "--reconfigure", answers={**FULL, "claude.instructions": "CLAUDE.md"})
    assert code == 0, out
    shared = (root / "CLAUDE.md").read_text(encoding="utf-8")
    assert "# Skill Loading" in shared and "# User Input Gates" in shared
    left = local.read_text(encoding="utf-8")
    assert "my own rules" in left and "edited by me" in left, "the user's text and edited section stay"
    assert "# User Input Gates" not in left, "an unedited Daily-Dev section moves"
    assert any("which you edited" in w for w in out["warnings"])
    assert load(next((home / ".daily-dev/projects").glob("*.json")))["claude"]["instructions"] == "CLAUDE.md"


def test_switching_between_copies_and_links(home, clone, install):
    save(config(home), {"repoMode": "source"})
    answers = {**FULL, "repoMode": "source", "claude.skillMode": "copy"}
    code, out = install(*USER, answers=answers)
    assert code == 0, out
    mine = home / ".claude/skills/dd-config/SKILL.md"
    mine.write_text(mine.read_text(encoding="utf-8") + "\nmine\n", encoding="utf-8")
    code, out = install(*USER, "--reconfigure", answers={**answers, "claude.skillMode": "link"})
    assert code == 0, out
    help_ = home / ".claude/skills/dd-help"
    assert help_.is_symlink() and help_.resolve() == (clone / "claude/skills/dd-help").resolve()
    assert not mine.parent.is_symlink() and mine.read_text(encoding="utf-8").endswith("mine\n")
    assert load(config(home))["claude"]["linkSkills"] is True
    code, out = install(*USER, "--reconfigure", answers={**answers, "claude.skillMode": "copy"})
    assert code == 0, out
    assert help_.is_dir() and not help_.is_symlink() and (help_ / "SKILL.md").is_file()
    assert "linkSkills" not in load(config(home))["claude"]


def test_turning_one_mcp_server_off_keeps_the_others(home, clone, install):
    install_user_resolver(home)
    servers = {"context7": {"enabled": True}, "gitnexus": {"enabled": True}}
    save(config(home), {"settings": {"mcpServers": servers}})
    args = ("--edition", "codex", "--scope", "user", "--yes")
    code, out = install(*args, answers=FULL)
    assert code == 0, out
    toml = home / ".codex/config.toml"
    assert {"context7", "gitnexus"} <= set(tomlkit.parse(toml.read_text(encoding="utf-8"))["mcp_servers"])
    choose = {**FULL, "mcp": "choose", "mcpServers": ["gitnexus"]}
    code, out = install(*args, "--reconfigure", answers=choose)
    assert code == 0, out
    tables = tomlkit.parse(toml.read_text(encoding="utf-8"))["mcp_servers"]
    assert "context7" not in tables and "gitnexus" in tables
    assert load(config(home))["codex"]["mcpServers"] == {"managed": ["gitnexus"]}
    assert load(config(home))["settings"]["mcpServers"]["context7"] == {"enabled": False}


def _allow(home):
    return load(home / ".claude/settings.json")["permissions"]["allow"]


def test_a_users_own_skill_rule_survives_the_auto_switch_and_an_exclusion(home, clone, install):
    save(home / ".claude/settings.json", {"permissions": {"allow": ["Skill(dd-help)", "Skill(dd-config)"]}})
    code, out = install(*USER, answers=FULL)
    assert code == 0, out
    recorded = load(config(home))["claude"]["skillRules"]
    assert "Skill(dd-help)" not in recorded and "Skill(dd-help *)" in recorded, "only the rules install added"
    code, out = install(*USER, "--reconfigure", answers={**FULL, "claude.excludeSkills": ["dd-config"]})
    assert code == 0, out
    assert "Skill(dd-config)" in _allow(home) and "Skill(dd-config *)" not in _allow(home)
    assert any("Skill(dd-config)" in w and "did not record" in w for w in out["warnings"])
    code, out = install(
        *USER, "--reconfigure", answers={**FULL, "claude.excludeSkills": ["dd-config"], "claude.autoMode": "auto"}
    )
    assert code == 0, out
    assert sorted(r for r in _allow(home) if r.startswith("Skill(")) == ["Skill(dd-config)", "Skill(dd-help)"]
    assert load(config(home))["claude"]["skillRules"] == []


def test_an_older_record_keeps_its_skill_rules_with_a_warning(home, clone, install):
    code, out = install(*USER, answers=FULL)
    assert code == 0, out
    rec = load(config(home))
    del rec["claude"]["skillRules"]  # as an install from before the rules were recorded
    save(config(home), rec)
    before = [r for r in _allow(home) if r.startswith("Skill(")]
    code, out = install(*USER, "--reconfigure", answers={**FULL, "claude.autoMode": "auto"})
    assert code == 0, out
    assert [r for r in _allow(home) if r.startswith("Skill(")] == before
    assert any("did not record adding them" in w for w in out["warnings"])


def test_uninstall_removes_only_the_skill_rules_install_added(home, clone, install, run):
    save(home / ".claude/settings.json", {"permissions": {"allow": ["Skill(dd-help)"]}})
    code, out = install(*USER, answers=FULL)
    assert code == 0, out
    answers = home / "uninstall-answers.json"
    answers.write_text('{"claude.removeShared": "remove"}', encoding="utf-8")
    result = run("uninstall", "--edition", "claude", "--scope", "user", "--yes", "--json", "--answers", str(answers))
    assert result.exit_code == 0, result.stdout
    assert [r for r in _allow(home) if r.startswith("Skill(")] == ["Skill(dd-help)"]
