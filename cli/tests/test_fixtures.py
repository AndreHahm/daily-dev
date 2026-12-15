"""The fixtures later phases build on work as described."""

import json
import subprocess

from tests.fixtures import USER_HOOK, USER_RULE, make_clone, user_settings


def test_the_clone_holds_both_editions_and_a_working_resolver(home):
    clone = make_clone(home)
    assert (clone / "claude" / "skills" / "dd-alpha" / "SKILL.md").is_file()
    assert (clone / "codex" / "skills" / "dd-beta" / "SKILL.md").is_file()
    out = subprocess.run([str(clone / "config" / "dd-config"), "example"], capture_output=True, text=True, check=True)
    assert "subagents" in json.loads(out.stdout)


def test_user_settings_hold_the_users_own_hook_and_rule(tmp_path):
    data = user_settings(tmp_path / ".claude" / "settings.json")
    assert USER_RULE in data["permissions"]["allow"]
    assert (
        json.loads((tmp_path / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"][0][
            "hooks"
        ][0]["command"]
        == USER_HOOK
    )


def test_stubs_record_their_calls(stubs):
    subprocess.run(["claude", "mcp", "list"], check=True)
    subprocess.run(["gh", "pr", "view"], check=True)
    calls = stubs.read_text(encoding="utf-8").splitlines()
    assert [c.split("/")[-1] for c in calls] == ["claude mcp list", "gh pr view"]
