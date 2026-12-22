"""Each migration from its pre-state to its post-state, applied through a workspace that writes."""

import pytest

from daily_dev.core.editions import EDITIONS
from daily_dev.ops import claude_settings
from daily_dev.update import migrations
from tests.update.conftest import config, legacy_claude, load, migrate, save

HEAD = "0" * 40
SETTINGS = ".claude/settings.json"


def statuses(out) -> dict[int, str]:
    return {s["version"]: s["status"] for s in out.steps}


@pytest.mark.parametrize("edition", list(EDITIONS.values()), ids=lambda e: e.name)
def test_versions_are_contiguous_and_end_at_the_edition_version(edition):
    versions = [m.version for m in migrations.for_edition(edition)]
    assert versions == list(range(1, edition.config_version + 1))


def test_a_legacy_claude_record_is_nested_and_migrated_to_the_current_version(home, clone):
    legacy_claude(home, HEAD, excludeSkills=["help"], configVersion=2, oracle={"chromeProfile": "Default"})
    save(home / SETTINGS, {"permissions": {"allow": ["Skill(help)", "Skill(help *)", "Bash(ls)"]}})
    answers = {
        "claude.autoMode": "add",
        "claude.secretProtection": "hooks-baseline",
        "claude.tripwires": "no",
        "claude.taskContinuation": "enable",
        "claude.permissionPresets": "readonly",
        "claude.pythonShims": "enable",
    }
    out, _ = migrate(home, clone, "claude", answers)
    assert out.version == 2 and out.blocked is None
    assert statuses(out) == {
        3: "run",
        4: "skipped",
        5: "run",
        6: "run",
        7: "run",
        8: "run",
        9: "run",
        10: "run",
        11: "run",
        12: "run",
        13: "run",
        14: "skipped",
    }
    c = load(config(home))
    assert set(c) == {"repoMode", "oracle", "claude"}  # the top-level keys moved, the shared ones stayed
    assert c["oracle"] == {"chromeProfile": "Default"}
    rec = c["claude"]
    assert rec["ref"] == HEAD and rec["excludeSkills"] == ["dd-help"] and rec["configVersion"] == 14
    assert "lastUpdateHead" not in rec and "installed" not in rec  # the clone lacks HEAD, so nothing to rebuild
    assert rec["secretProtection"] == {"enabled": True, "presets": ["dd-security-baseline"], "managedDeny": []}
    assert rec["taskContinuation"] == {"enabled": True} and rec["pythonShims"] == {"enabled": True}
    assert rec["permissionPresets"] == {"presets": ["dd-readonly"], "managed": {"allow": [], "ask": [], "deny": []}}
    # Version 5 set the task tools; the backfill records it as added, since it holds Daily-Dev's value.
    assert rec["settingsAdded"] == [f"env.{claude_settings.TASK_TOOLS}"]
    s = load(home / SETTINGS)
    assert s["env"] == {claude_settings.TASK_TOOLS: "1"}
    # Version 4 found no installed skill folder to allow; Version 6 renamed the old rules.
    assert s["permissions"]["allow"] == ["Skill(dd-help)", "Skill(dd-help *)", "Bash(ls)"]


def test_auto_mode_removes_only_daily_devs_skill_rules(home, clone):
    legacy_claude(home, HEAD, configVersion=1)
    rules = ["Skill(help)", "Skill(dd-config *)", "Skill(my-own-skill)", "Bash(ls)"]
    save(home / SETTINGS, {"permissions": {"allow": rules}})
    out, _ = migrate(home, clone, "claude", {"claude.autoMode": "auto"} | _offers_declined())
    assert statuses(out)[2] == "run"
    assert load(home / SETTINGS)["permissions"]["allow"] == ["Skill(my-own-skill)", "Bash(ls)"]


def test_version_4_allows_the_installed_skills_outside_auto_mode(home, clone):
    save(config(home), {"repoMode": "clone", "claude": {"ref": HEAD, "configVersion": 3}})
    for name in ("dd-help", "dd-config", "my-own-skill"):
        (home / ".claude/skills" / name).mkdir(parents=True)
    out, _ = migrate(home, clone, "claude", {"claude.autoMode": "add"} | _offers_declined())
    assert statuses(out)[4] == "run"
    allow = load(home / SETTINGS)["permissions"]["allow"]
    assert allow == ["Skill(dd-config)", "Skill(dd-config *)", "Skill(dd-help)", "Skill(dd-help *)"]


def test_an_excluded_skill_gets_no_rule(home, clone):
    rec = {"ref": HEAD, "configVersion": 3, "excludeSkills": ["dd-config"]}
    save(config(home), {"repoMode": "clone", "claude": rec})
    for name in ("dd-help", "dd-config"):
        (home / ".claude/skills" / name).mkdir(parents=True)
    migrate(home, clone, "claude", {"claude.autoMode": "add"} | _offers_declined())
    assert load(home / SETTINGS)["permissions"]["allow"] == ["Skill(dd-help)", "Skill(dd-help *)"]


def test_a_recorded_offer_is_not_asked_again(home, clone):
    rec = {"ref": HEAD, "configVersion": 6, "secretProtection": {"enabled": False}}
    save(config(home), {"repoMode": "clone", "claude": rec})
    answers = {"claude.taskContinuation": "skip", "claude.permissionPresets": "skip", "claude.pythonShims": "skip"}
    out, _ = migrate(home, clone, "claude", answers)
    assert statuses(out)[7] == "skipped"
    assert {q.id for q in out.questions} == {
        "claude.taskContinuation",
        "claude.permissionPresets",
        "claude.pythonShims",
    }
    c = load(config(home))["claude"]
    assert c["secretProtection"] == {"enabled": False}
    assert c["taskContinuation"] == {"enabled": False}
    assert c["permissionPresets"]["presets"] == []


def test_an_unanswered_offer_waits_and_the_rest_still_run(home, clone):
    save(config(home), {"repoMode": "clone", "claude": {"ref": HEAD, "configVersion": 6}})
    out, ws = migrate(home, clone, "claude", {}, dry_run=True)
    assert statuses(out) == {
        7: "waiting",
        8: "waiting",
        9: "waiting",
        10: "run",
        11: "run",
        12: "skipped",
        13: "waiting",
        14: "skipped",
    }
    assert [q.id for q in out.questions] == [
        "claude.secretProtection",
        "claude.taskContinuation",
        "claude.permissionPresets",
        "claude.pythonShims",
    ]
    assert load(config(home))["claude"] == {"ref": HEAD, "configVersion": 6}  # a dry run writes nothing
    assert any(c.key == "claude.configVersion" for c in ws.changes)


def test_the_tripwire_follow_up_comes_with_the_baseline_answer(home, clone):
    save(config(home), {"repoMode": "clone", "claude": {"ref": HEAD, "configVersion": 6}})
    out, _ = migrate(home, clone, "claude", {"claude.secretProtection": "hooks-baseline"}, dry_run=True)
    assert "claude.tripwires" in {q.id for q in out.questions}


def test_the_backfill_claims_only_settings_with_daily_devs_value(home, clone):
    rec = {"ref": HEAD, "configVersion": 10}
    save(config(home), {"repoMode": "clone", "claude": rec})
    own_line = {"type": "command", "command": "my-status-line"}
    save(home / SETTINGS, {"env": {claude_settings.TASK_TOOLS: "1"}, "statusLine": own_line})
    migrate(home, clone, "claude", {})
    assert load(config(home))["claude"]["settingsAdded"] == [f"env.{claude_settings.TASK_TOOLS}"]


def test_the_backfill_leaves_a_recorded_list_alone(home, clone):
    rec = {"ref": HEAD, "configVersion": 10, "settingsAdded": []}
    save(config(home), {"repoMode": "clone", "claude": rec})
    save(home / SETTINGS, {"env": {claude_settings.TASK_TOOLS: "1"}, "statusLine": claude_settings.STATUS_LINE})
    out, _ = migrate(home, clone, "claude", {})
    assert statuses(out)[11] == "skipped"
    assert load(config(home))["claude"]["settingsAdded"] == []


def test_an_npx_skills_install_is_reported_not_migrated(home, clone):
    legacy_claude(home, HEAD)
    agents = home / ".agents/skills/finalize"
    agents.mkdir(parents=True)
    (home / ".claude/skills").mkdir(parents=True)
    (home / ".claude/skills/finalize").symlink_to(agents)
    out, _ = migrate(home, clone, "claude", {})
    assert out.steps == [{"version": 1, "title": "Migrate from npx skills", "status": "blocked"}]
    assert "npx skills" in str(out.blocked)
    assert "claude" not in load(config(home))  # nothing after the blocked migration ran


def test_a_repository_install_starts_at_the_current_version(home, clone):
    from daily_dev.core.editions import Scope
    from daily_dev.core.target import InstallTarget
    from daily_dev.ops.base import Context, Workspace
    from daily_dev.update import plan

    record = home / ".daily-dev/projects/r.json"
    save(record, {"claude": {"root": str(home / "r"), "ref": HEAD, "configVersion": 9}})
    ws = Workspace(home)
    target = InstallTarget(EDITIONS["claude"], Scope.repository, home, record, home / "r")
    out = plan.migrate(Context(ws, target, clone, {}, "clone"), HEAD)
    ws.apply()
    # The Python shims came after Repository scope, so their offer reaches a Repository install too.
    assert out.steps == [
        {"version": 12, "title": "Record the install's ref and what it installed", "status": "skipped"},
        {"version": 13, "title": "Offer pythonShims", "status": "waiting"},
        {"version": 14, "title": "Keep .daily-dev/ out of git with its own .gitignore", "status": "skipped"},
    ]
    assert load(record)["claude"]["configVersion"] == 14


# Codex


def test_codex_migrations_from_zero(home, clone):
    save(config(home), {"repoMode": "clone", "codex": {"ref": HEAD, "excludeSkills": ["help"]}})
    toml = home / ".codex/config.toml"
    toml.parent.mkdir(parents=True)
    toml.write_text('model = "x"\n\n[features]\ndefault_mode_request_user_input = true\n', encoding="utf-8")
    answers = {"codex.secretProtection": "enable", "codex.taskContinuation": "skip", "codex.pythonShims": "enable"}
    out, _ = migrate(home, clone, "codex", answers)
    assert statuses(out) == {
        1: "run",
        2: "run",
        3: "run",
        4: "run",
        5: "run",
        6: "run",
        7: "run",
        8: "skipped",
        9: "run",
        10: "skipped",
    }
    rec = load(config(home))["codex"]
    assert (
        rec["excludeSkills"] == ["dd-help"] and rec["configVersion"] == 10 and rec["pythonShims"] == {"enabled": True}
    )
    assert rec["secretProtection"] == {"enabled": True} and rec["taskContinuation"] == {"enabled": False}
    # The plan tool is Version 4's; the backfill claims it and the feature the user already had at that value.
    assert rec["settingsAdded"] == ["features.default_mode_request_user_input", "tools.update_plan.enabled"]
    text = toml.read_text(encoding="utf-8")
    assert text.startswith('model = "x"\n') and "[tools.update_plan]\nenabled = true" in text


def test_codex_plan_tool_set_where_it_is_already_defined(home, clone):
    save(config(home), {"repoMode": "clone", "codex": {"ref": HEAD, "configVersion": 3}})
    toml = home / ".codex/config.toml"
    toml.parent.mkdir(parents=True)
    toml.write_text("[tools]\nupdate_plan = false\n", encoding="utf-8")
    migrate(home, clone, "codex", {"codex.taskContinuation": "enable"})
    assert toml.read_text(encoding="utf-8") == "[tools]\nupdate_plan = true\n"


def _offers_declined() -> dict[str, str]:
    return {
        "claude.secretProtection": "skip",
        "claude.taskContinuation": "skip",
        "claude.permissionPresets": "skip",
        "claude.pythonShims": "skip",
    }


def test_version_4_allows_skills_still_under_their_old_names(home, clone):
    rec = {"ref": HEAD, "configVersion": 3, "excludeSkills": ["config"]}
    save(config(home), {"repoMode": "clone", "claude": rec})
    for name in ("help", "config"):
        (home / ".claude/skills" / name).mkdir(parents=True)
    out, _ = migrate(home, clone, "claude", {"claude.autoMode": "add"} | _offers_declined())
    assert statuses(out)[4] == "run" and statuses(out)[6] == "run"
    # Added under the folder's name, then renamed with it by Version 6; the excluded skill gets none.
    assert load(home / SETTINGS)["permissions"]["allow"] == ["Skill(dd-help)", "Skill(dd-help *)"]
    assert load(config(home))["claude"]["excludeSkills"] == ["dd-config"]


def test_a_rule_that_is_not_a_string_stays_and_breaks_nothing(home, clone):
    legacy_claude(home, HEAD, excludeSkills=["help"], configVersion=1)
    odd = {"not": "a rule"}
    save(home / SETTINGS, {"permissions": {"allow": [odd, "Skill(help)", "Skill(help)", "Bash(ls)"]}})
    for name in ("dd-config",):
        (home / ".claude/skills" / name).mkdir(parents=True)
    out, _ = migrate(home, clone, "claude", {"claude.autoMode": "add"} | _offers_declined())
    assert out.blocked is None
    allow = load(home / SETTINGS)["permissions"]["allow"]
    assert allow == [odd, "Skill(dd-help)", "Bash(ls)", "Skill(dd-config)", "Skill(dd-config *)"]
    legacy_claude(home, HEAD, configVersion=1)
    save(home / SETTINGS, {"permissions": {"allow": [odd, "Skill(dd-help)"]}})
    migrate(home, clone, "claude", {"claude.autoMode": "auto"} | _offers_declined())
    assert load(home / SETTINGS)["permissions"]["allow"] == [odd]


@pytest.mark.parametrize("edition", list(EDITIONS.values()), ids=lambda e: e.name)
def test_migration_md_lists_every_version_the_cli_runs(edition):
    import re
    from pathlib import Path

    text = (Path(__file__).resolve().parents[3] / edition.source / "MIGRATION.md").read_text(encoding="utf-8")
    versions = [int(n) for n in re.findall(r"^## Version (\d+):", text, re.MULTILINE)]
    assert versions == list(range(1, edition.config_version + 1))
    titles = re.findall(
        r"^\*\*Current version: (\d+)\*\*",
        (Path(__file__).resolve().parents[3] / edition.source / "UPDATE.md").read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    assert titles == [str(edition.config_version)]
