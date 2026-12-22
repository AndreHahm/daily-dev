"""The Claude scenarios of scripts/test-dd-setup-blocks.py, run through ``daily-dev install``."""

import os
import re
import subprocess

from tests.fixtures import REPO, make_repo
from tests.install.conftest import commands, load, save

USER_HOOK = "/usr/local/bin/my-own-guard.sh"
FULL = {
    "claude.excludeSkills": [],
    "claude.autoMode": "auto",
    "claude.secretProtection": "hooks-baseline",
    "claude.tripwires": "yes",
    "claude.taskContinuation": "enable",
    "claude.permissionPresets": "readonly-dev",
    "claude.agentBrowser": "skip",
}


def preset(clone, name):
    return load(clone / "claude" / "presets" / f"{name}.json")


def test_user_entries_survive_a_repeated_install(home, clone, install):
    base, ro = preset(clone, "dd-security-baseline"), preset(clone, "dd-readonly")
    trip, dev = preset(clone, "dd-security-tripwires"), preset(clone, "dd-dev-tools")
    user_deny, user_allow = [base["deny"][0], "Read(./my-secrets/**)"], [ro["allow"][0], "Bash(make *)"]
    s_path, c_path = home / ".claude/settings.json", home / ".daily-dev/config.json"
    save(
        s_path,
        {
            "model": "opus",
            "permissions": {"deny": list(user_deny), "allow": list(user_allow)},
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": USER_HOOK}]}]},
        },
    )
    other = {"repoMode": "clone", "oracle": {"chromeProfile": "Default"}, "codex": {"configVersion": 5}}
    save(c_path, {**other, "claude": {}})

    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out["problems"]
    code, again = install("--edition", "claude", "--scope", "user", "--yes", answers=FULL)
    assert code == 0 and again["changes"] == [], "a repeated install should report no changes"

    s, c = load(s_path), load(c_path)
    hooks_dir = f"{home}/.daily-dev/hooks/claude/"
    hooks = s["hooks"]
    assert commands(hooks, "PreToolUse") == [USER_HOOK, hooks_dir + "dd-secret-guard.sh"]
    assert commands(hooks, "PostToolUse") == [hooks_dir + "dd-secret-scrub.sh"]
    assert hooks["PostToolUse"][0]["matcher"] == "Bash|mcp__.*"
    assert hooks["Stop"] == [
        {"hooks": [{"type": "command", "command": hooks_dir + "dd-task-continuation.sh", "timeout": 10}]}
    ]
    assert [g.get("matcher") for g in hooks["SessionStart"]] == ["compact"]
    deny, allow = s["permissions"]["deny"], s["permissions"]["allow"]
    assert len(deny) == len(set(deny)) and len(allow) == len(set(allow))
    assert set(deny) == set(user_deny) | set(base["deny"]) | set(trip["deny"]) | set(ro.get("deny", [])) | set(
        dev.get("deny", [])
    )
    assert set(allow) == set(user_allow) | set(ro["allow"]) | set(dev.get("allow", []))
    sp, pp = c["claude"]["secretProtection"], c["claude"]["permissionPresets"]
    assert set(sp["managedDeny"]) == (set(base["deny"]) | set(trip["deny"])) - set(user_deny)
    assert set(pp["managed"]["allow"]) == (set(ro["allow"]) | set(dev.get("allow", []))) - set(user_allow)
    assert set(pp["managed"]["deny"]) == (set(ro.get("deny", [])) | set(dev.get("deny", []))) - set(user_deny) - set(
        base["deny"]
    ) - set(trip["deny"])
    assert sp["presets"] == ["dd-security-baseline", "dd-security-tripwires"] and pp["presets"] == [
        "dd-dev-tools",
        "dd-readonly",
    ]
    assert sp["enabled"] is True and c["claude"]["taskContinuation"] == {"enabled": True}
    assert s["model"] == "opus" and all(c.get(k) == v for k, v in other.items())
    assert re.fullmatch(r"[0-9a-f]{40}", c["claude"]["ref"])
    assert c["claude"]["configVersion"] == 14
    assert s["env"] == {"CLAUDE_CODE_ENABLE_TODO_TOOLS": "1"} and "statusLine" in s
    assert "Skill(dd-help)" not in allow, "auto mode adds no skill permissions"


def test_fresh_install_without_a_settings_file(home, clone, install):
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers={"claude.agentBrowser": "skip"})
    assert code == 0, out
    s = load(home / ".claude/settings.json")
    assert len(commands(s["hooks"], "PreToolUse")) == 1
    assert {"Skill(dd-help)", "Skill(dd-help *)"} <= set(s["permissions"]["allow"])
    assert (home / ".claude/skills/dd-help/SKILL.md").is_file()
    assert not (home / ".claude/skills/dd-consult-oracle").exists() or os.uname().sysname == "Darwin"
    assert load(home / ".daily-dev/config.json")["claude"]["excludeSkills"][-1] == "dd-contribute-daily-dev"
    assert not (home / ".config/git/ignore").exists(), "setup never writes the global gitignore"


def test_repository_scope_keeps_the_user_files_alone(home, clone, install, tmp_path):
    root = make_repo(home / "work" / "my proj")  # a space, as real paths can have
    user_s = home / ".claude/settings.json"
    save(user_s, {"model": "opus"})
    answers = {
        **FULL,
        "claude.skillsTracked": "keep",
        "claude.instructions": "CLAUDE.local.md",
        "claude.excludeSkills": ["dd-config"],
        "claude.autoMode": "add",
    }
    for _ in range(2):
        code, out = install(
            "--edition", "claude", "--scope", "repository", "--root", str(root), "--yes", answers=answers
        )
        assert code == 0, out["problems"]
    assert out["changes"] == []
    assert (root / ".claude/skills/dd-help").is_dir() and not (root / ".claude/skills/dd-config").exists()
    assert not (home / ".claude/skills").exists()
    assert os.access(root / ".claude/hooks/dd-secret-guard.sh", os.X_OK)
    assert load(user_s) == {"model": "opus"}
    s = load(root / ".claude/settings.json")
    sl = load(root / ".claude/settings.local.json")
    assert "Skill(dd-help)" in sl["permissions"]["allow"] and "statusLine" in sl
    assert "Skill(dd-help)" not in s.get("permissions", {}).get("allow", [])
    prefix, tail = 'f="$CLAUDE_PROJECT_DIR"/.claude/hooks/', '; [ ! -x "$f" ] || exec "$f"'
    guard = prefix + "dd-secret-guard.sh" + tail
    assert guard in commands(s["hooks"], "PreToolUse")
    record_path = home / ".daily-dev/projects" / (re.sub(r"[^A-Za-z0-9]", "-", str(root)) + ".json")
    rec = load(record_path)["claude"]
    assert rec["root"] == str(root) and rec["skillsTracked"] is False and rec["instructions"] == "CLAUDE.local.md"
    assert rec["secretProtection"]["enabled"] is True
    assert not (home / ".daily-dev/config.json").exists() or "claude" not in load(home / ".daily-dev/config.json")
    exclude = (root / ".git/info/exclude").read_text(encoding="utf-8").splitlines()
    for line in (
        "/.claude/settings.local.json",
        "/.claude/skills/dd-*/",
        "/.claude/hooks/dd-*.sh",
        "/CLAUDE.local.md",
    ):
        assert exclude.count(line) == 1, line
    assert "/.daily-dev/" not in exclude, "an uncommitted install no longer hides all of .daily-dev/"
    assert "/handoff/" in (root / ".daily-dev/.gitignore").read_text(encoding="utf-8").splitlines()
    assert (root / ".daily-dev/bin/dd-config").is_file() and (root / ".daily-dev/config.example.json").is_file()
    assert "# Skill Loading" in (root / "CLAUDE.local.md").read_text(encoding="utf-8")
    assert out["problems"] == []
    # Claude Code runs the command through a shell with CLAUDE_PROJECT_DIR set.
    env = {"HOME": str(home), "PATH": os.environ["PATH"], "CLAUDE_PROJECT_DIR": str(root)}
    r = subprocess.run(
        ["bash", "-c", guard],
        check=False,
        input='{"tool_input": {"command": "env"}}',
        capture_output=True,
        text=True,
        env=env,
    )
    assert r.returncode == 2, r.stderr
    env["CLAUDE_PROJECT_DIR"] = str(tmp_path / "elsewhere")
    r = subprocess.run(["bash", "-c", guard], check=False, input="{}", capture_output=True, text=True, env=env)
    assert r.returncode == 0 and not r.stderr.strip()


def test_committed_install_lists_the_files_to_commit(home, clone, install):
    root = make_repo(home / "team")
    answers = {**FULL, "claude.skillsTracked": "commit", "claude.instructions": "CLAUDE.md"}
    code, out = install("--edition", "claude", "--scope", "repository", "--root", str(root), "--yes", answers=answers)
    assert code == 0, out["problems"]
    assert str(root / ".claude/settings.json") in out["commit"] and str(root / "CLAUDE.md") in out["commit"]
    assert str(root / ".claude/settings.local.json") not in out["commit"]
    assert (
        not (root / ".gitignore").exists()
        or "/.daily-dev/" not in (root / ".gitignore").read_text(encoding="utf-8").splitlines()
    )
    ignore = (root / ".daily-dev/.gitignore").read_text(encoding="utf-8")
    assert ignore == (REPO / "config/daily-dev.gitignore").read_text(encoding="utf-8")
    assert str(root / ".daily-dev/.gitignore") in out["commit"]
    assert "/.claude/skills/dd-*/" not in (root / ".git/info/exclude").read_text(encoding="utf-8")
