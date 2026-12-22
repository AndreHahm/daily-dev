"""The Codex scenarios of scripts/test-dd-setup-blocks.py, plus the Codex config.toml edits, through install."""

import os
import re
import subprocess

import tomlkit

from tests.fixtures import git, make_repo
from tests.install.conftest import commands, load, save

USER_HOOK = "/usr/local/bin/my-own-guard.sh"
BASE = {"codex.excludeSkills": [], "codex.secretProtection": "enable", "codex.taskContinuation": "enable"}


def tree(path):
    return {str(p): None if p.is_dir() else p.read_bytes() for p in sorted(path.rglob("*"))} if path.exists() else {}


def test_user_install_keeps_the_user_hook_and_other_records(home, clone, install):
    user_group = {"matcher": "^Bash$", "hooks": [{"type": "command", "command": USER_HOOK}]}
    save(home / ".codex/hooks.json", {"hooks": {"PreToolUse": [user_group]}})
    (home / ".codex/config.toml").write_text(
        'model = "gpt"\n# my comment\n[tools.update_plan]\nenabled = false\n', encoding="utf-8"
    )
    other = {"repoMode": "clone", "oracle": {"chromeProfile": "Default"}, "claude": {"configVersion": 5}}
    save(home / ".daily-dev/config.json", {**other, "codex": {}})
    answers = {**BASE, "codex.userInput": "enable", "codex.maxThreads": "raise", "codex.instructionsTarget": "user"}
    for _ in range(2):
        code, out = install("--edition", "codex", "--scope", "user", "--yes", answers=answers)
        assert code == 0, out["problems"]
    assert out["changes"] == []
    h, c = load(home / ".codex/hooks.json")["hooks"], load(home / ".daily-dev/config.json")
    hooks_dir = f"{home}/.daily-dev/hooks/codex/"
    assert commands(h, "PreToolUse") == [USER_HOOK, hooks_dir + "dd-secret-guard.sh", hooks_dir + "dd-secret-scrub.sh"]
    assert h["PreToolUse"][0] == user_group, "the user's group keeps its index, so Codex keeps trusting it"
    assert commands(h, "SessionStart") == [hooks_dir + "dd-compact-reminder.sh"]
    assert c["codex"]["secretProtection"] == {"enabled": True} and c["codex"]["taskContinuation"] == {"enabled": True}
    assert all(c.get(k) == v for k, v in other.items())
    assert re.fullmatch(r"[0-9a-f]{40}", c["codex"]["ref"]) and c["codex"]["configVersion"] == 10
    text = (home / ".codex/config.toml").read_text(encoding="utf-8")
    doc = tomlkit.parse(text).unwrap()
    assert doc["tools"]["update_plan"]["enabled"] is True and doc["model"] == "gpt" and "# my comment" in text
    assert doc["features"]["default_mode_request_user_input"] is True and doc["agents"]["max_threads"] == 16
    assert "# Skill Loading" in (home / ".codex/AGENTS.md").read_text(encoding="utf-8")


def test_hooks_json_matches_what_the_jq_blocks_write(home, clone, install):
    """Codex keys hook trust by position and hashes a normalized form, so the bytes need not match; they do."""
    code, out = install("--edition", "codex", "--scope", "user", "--yes", answers=BASE)
    assert code == 0, out["problems"]
    text = (home / ".codex/hooks.json").read_text(encoding="utf-8")
    jq = subprocess.run(["jq", "."], input=text, capture_output=True, text=True, check=True).stdout
    assert text == jq


def test_threads_stay_when_multi_agent_v2_is_on(home, clone, install):
    (home / ".codex").mkdir()
    (home / ".codex/config.toml").write_text("[features.multi_agent_v2]\nenabled = true\n", encoding="utf-8")
    code, out = install("--edition", "codex", "--scope", "user", "--yes", answers={**BASE, "codex.maxThreads": "raise"})
    assert code == 0
    assert "max_threads" not in (home / ".codex/config.toml").read_text(encoding="utf-8")
    assert any("multi_agent_v2" in w for w in out["warnings"])


def test_repository_install_leaves_the_user_codex_files_alone(home, clone, install, tmp_path):
    root = make_repo(home / "work" / "my proj")
    save(
        home / ".codex/hooks.json",
        {"hooks": {"PreToolUse": [{"matcher": "^Bash$", "hooks": [{"type": "command", "command": USER_HOOK}]}]}},
    )
    (home / ".codex/config.toml").write_text('model = "gpt"\n', encoding="utf-8")
    before = {d: tree(home / d) for d in (".codex", ".agents", ".daily-dev/hooks")}
    rid = re.sub(r"[^A-Za-z0-9]", "-", str(root))
    save(
        home / ".daily-dev/projects" / f"{rid}.json",
        {"claude": {"root": str(root)}, "codex": {"root": str(root), "excludeSkills": ["dd-config"]}},
    )
    answers = {**BASE, "codex.skillsTracked": "keep", "codex.instructions": "AGENTS.md"}
    for _ in range(2):
        code, out = install(
            "--edition", "codex", "--scope", "repository", "--root", str(root), "--yes", answers=answers
        )
        assert code == 0, out["problems"]
    assert out["changes"] == []
    assert (root / ".agents/skills/dd-help").is_dir() and not (root / ".agents/skills/dd-config").exists()
    assert os.access(root / ".codex/hooks/dd-secret-guard.sh", os.X_OK)
    prefix, tail = 'f="$(git rev-parse --show-toplevel 2>/dev/null)"/.codex/hooks/', '; [ ! -x "$f" ] || exec "$f"'
    h = load(root / ".codex/hooks.json")["hooks"]
    assert commands(h, "PreToolUse") == [prefix + "dd-secret-guard.sh" + tail, prefix + "dd-secret-scrub.sh" + tail]
    rec = load(home / ".daily-dev/projects" / f"{rid}.json")
    assert rec["claude"] == {"root": str(root)} and rec["codex"]["root"] == str(root)
    assert tomlkit.parse((root / ".codex/config.toml").read_text(encoding="utf-8")).unwrap() == {
        "tools": {"update_plan": {"enabled": True}},
        "features": {"default_mode_request_user_input": True},
        "agents": {"max_threads": 16},
    }
    assert "# Skill Loading" in (root / "AGENTS.md").read_text(encoding="utf-8")
    for d, tree_before in before.items():
        assert tree(home / d) == tree_before, f"nothing under ~/{d} should change"
    assert any("trust prompt" in w for w in out["warnings"])
    # Codex runs the command through the user's shell, from wherever the session started.
    sub = root / "src" / "deep"
    sub.mkdir(parents=True)
    env = {"HOME": str(home), "PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    guard = prefix + "dd-secret-guard.sh" + tail
    r = subprocess.run(
        ["bash", "-lc", guard],
        check=False,
        input='{"tool_input": {"command": "env"}}',
        cwd=sub,
        capture_output=True,
        text=True,
        env=env,
    )
    assert r.returncode == 2, r.stderr
    other = make_repo(tmp_path / "other clone")
    r = subprocess.run(
        ["bash", "-lc", guard],
        check=False,
        input='{"tool_input": {"command": "env"}}',
        cwd=other,
        capture_output=True,
        text=True,
        env=env,
    )
    assert r.returncode == 0 and not r.stderr.strip()


def test_trust_entry_needs_the_user(home, clone, install):
    root = make_repo(home / "trusted")
    args = ("--edition", "codex", "--scope", "repository", "--root", str(root), "--yes")
    answers = {**BASE, "codex.skillsTracked": "keep", "codex.instructions": "AGENTS.md", "codex.trust": "add"}
    code, out = install(*args, answers=answers)
    assert code == 0
    assert any("trust" in w and "--confirm-user-answers" in w for w in out["warnings"])
    assert (
        "trust_level" not in (home / ".codex/config.toml").read_text(encoding="utf-8")
        if (home / ".codex/config.toml").exists()
        else True
    )
    code, out = install(*args, answers=answers, confirm=True)
    user_toml = home / ".codex/config.toml"
    assert code == 0 and (not user_toml.exists() or "trust_level" not in user_toml.read_text(encoding="utf-8"))
    code, out = install(*args, "--reconfigure", answers=answers, confirm=True)
    assert code == 0, out["problems"]
    doc = tomlkit.parse((home / ".codex/config.toml").read_text(encoding="utf-8")).unwrap()
    assert doc["projects"][str(root)]["trust_level"] == "trusted"


def test_a_hooks_table_in_the_project_config_refuses(home, clone, install):
    root = make_repo(home / "hooked")
    (root / ".codex").mkdir()
    (root / ".codex/config.toml").write_text("[hooks]\nPreToolUse = []\n", encoding="utf-8")
    answers = {**BASE, "codex.skillsTracked": "keep", "codex.instructions": "AGENTS.md"}
    code, out = install("--edition", "codex", "--scope", "repository", "--root", str(root), "--yes", answers=answers)
    assert code == 3 and "[hooks]" in out["problems"][0]["message"]
    assert not (root / ".agents").exists() and not (root / ".codex/hooks.json").exists()


def test_user_scope_project_instructions_need_a_repository(home, clone, install, monkeypatch):
    root = make_repo(home / "proj")
    monkeypatch.chdir(root)
    code, out = install(
        "--edition", "codex", "--scope", "user", "--yes", answers={**BASE, "codex.instructionsTarget": "both"}
    )
    assert code == 0, out["problems"]
    assert "# Skill Loading" in (root / "AGENTS.md").read_text(encoding="utf-8")
    assert "# Skill Loading" in (home / ".codex/AGENTS.md").read_text(encoding="utf-8")
    assert git(root, "status", "--porcelain").startswith("??")
