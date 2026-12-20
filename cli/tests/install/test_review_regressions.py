"""Defects an independent review found in install, each kept from coming back."""

import shutil

from tests.fixtures import git, install_user_resolver, make_repo
from tests.install.conftest import load, save

ANSWERS = {"repoMode": "clone", "claude.excludeSkills": [], "claude.agentBrowser": "skip", "codex.excludeSkills": []}
CLAUDE_REPO = {**ANSWERS, "claude.skillsTracked": "keep", "claude.instructions": "CLAUDE.md"}


def test_a_symlink_inside_a_skill_folder_is_never_written_through(home, clone, install, tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("keep me\n", encoding="utf-8")
    root = make_repo(home / "team")
    skill = root / ".claude/skills/dd-help"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").symlink_to(victim)
    code, out = install(
        "--edition", "claude", "--scope", "repository", "--root", str(root), "--yes", answers=CLAUDE_REPO
    )
    assert code == 3 and "symbolic link" in out["problems"][0]["message"]
    assert victim.read_text(encoding="utf-8") == "keep me\n"
    user_skill = home / ".claude/skills/dd-config"
    user_skill.mkdir(parents=True)
    (user_skill / "SKILL.md").symlink_to(victim)
    shutil.rmtree(home / ".daily-dev/projects")
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=ANSWERS)
    assert code == 3 and victim.read_text(encoding="utf-8") == "keep me\n"


def test_project_instructions_in_user_scope_refuse_a_link(home, clone, install, tmp_path, monkeypatch):
    victim = home / ".bashrc"
    victim.write_text("export A=1\n", encoding="utf-8")
    root = make_repo(home / "proj")
    (root / "AGENTS.md").symlink_to(victim)
    monkeypatch.chdir(root)
    code, out = install(
        "--edition", "codex", "--scope", "user", "--yes", answers={**ANSWERS, "codex.instructionsTarget": "project"}
    )
    assert code == 3 and "symbolic link" in out["problems"][0]["message"]
    assert victim.read_text(encoding="utf-8") == "export A=1\n"
    assert not (home / ".codex/hooks.json").exists(), "the refusal comes at planning time, before the step's writes"


def test_project_instructions_outside_a_repository_are_a_usage_problem(home, clone, install, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    code, out = install(
        "--edition", "codex", "--scope", "user", "--yes", answers={**ANSWERS, "codex.instructionsTarget": "both"}
    )
    assert code == 2 and "need a repository" in out["problems"][0]["message"]


def test_a_recorded_fork_without_its_clone_asks_for_the_fork(home, install):
    shutil.rmtree(home / ".daily-dev/repo")
    save(home / ".daily-dev/config.json", {"repoMode": "fork"})
    code, out = install("--edition", "claude", "--scope", "user", "--yes", "--dry-run")
    assert code == 4 and [q["id"] for q in out["questions"]] == ["githubUser"]
    code, out = install(
        "--edition", "claude", "--scope", "user", "--yes", "--dry-run", answers={"githubUser": "someone"}
    )
    assert out["changes"][0]["value"] == "https://github.com/someone/daily-dev.git"


def test_the_companion_skill_folder_is_excluded_as_one_line(home, clone, install, tmp_path):
    npx = tmp_path / "tool-bin" / "npx"
    npx.write_text(
        "#!/bin/sh\nmkdir -p .claude/skills/agent-browser\necho x > .claude/skills/agent-browser/SKILL.md\necho {} > skills-lock.json\n",
        encoding="utf-8",
    )
    root = make_repo(home / "team")
    answers = {**CLAUDE_REPO, "claude.agentBrowser": "install"}
    code, out = install("--edition", "claude", "--scope", "repository", "--root", str(root), "--yes", answers=answers)
    assert code == 0, out["problems"]
    exclude = (root / ".git/info/exclude").read_text(encoding="utf-8").splitlines()
    assert "/.claude/skills/agent-browser/" in exclude and "/skills-lock.json" in exclude
    assert ".claude/skills/agent-browser" not in git(root, "status", "--porcelain", "--untracked-files=all")


def test_the_companion_gets_the_absolute_config_home(home, clone, install, tmp_path, monkeypatch):
    """skills add writes a global Claude Code skill to $CLAUDE_CONFIG_DIR/skills, relative to its own working
    directory (the home folder), so it gets the folder install resolved from this run's working directory."""
    npx = tmp_path / "tool-bin" / "npx"
    npx.write_text(
        '#!/bin/sh\nprintf %s "$CLAUDE_CONFIG_DIR" > "$HOME/npx-env"\n'
        'mkdir -p "$CLAUDE_CONFIG_DIR/skills/agent-browser"\n',
        encoding="utf-8",
    )
    (tmp_path / "work").mkdir()
    monkeypatch.chdir(tmp_path / "work")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "cc")
    answers = {"claude.agentBrowser": "install", "claude.excludeSkills": []}
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=answers)
    assert code == 0, out["problems"]
    assert (home / "npx-env").read_text(encoding="utf-8") == str(tmp_path / "work" / "cc")
    assert (tmp_path / "work" / "cc" / "skills" / "agent-browser").is_dir()
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=answers)
    assert code == 0 and out["changes"] == [], "the companion counts as present in the config home"


def test_both_editions_share_one_mcp_answer(home, clone, install):
    root = make_repo(home / "team")
    answers = {
        **CLAUDE_REPO,
        "codex.skillsTracked": "keep",
        "codex.instructions": "AGENTS.md",
        "mcp": "choose",
        "mcpServers": ["context7"],
    }
    args = ("--edition", "all", "--scope", "repository", "--root", str(root), "--yes")
    code, out = install(*args, answers=answers, confirm=True)
    assert code == 0, out["problems"]
    assert load(root / ".daily-dev.json")["mcpServers"] == {"context7": {"enabled": True}}
    assert "context7" in load(root / ".mcp.json")["mcpServers"]
    assert "context7" in (root / ".codex/config.toml").read_text(encoding="utf-8")
    code, again = install(*args, answers=answers, confirm=True)
    assert again["changes"] == []


def test_the_commit_list_leaves_out_the_git_folder(home, clone, install):
    root = make_repo(home / "team")
    code, out = install(
        "--edition", "claude", "--scope", "repository", "--root", str(root), "--yes", answers=CLAUDE_REPO
    )
    assert code == 0 and out["commit"] and not any("/.git/" in path for path in out["commit"])


def test_a_repository_dry_run_plans_the_mcp_changes_of_the_real_run(home, clone, install):
    root = make_repo(home / "team")
    answers = {
        **CLAUDE_REPO,
        "codex.skillsTracked": "keep",
        "codex.instructions": "AGENTS.md",
        "mcp": "choose",
        "mcpServers": ["context7"],
    }
    args = ("--edition", "all", "--scope", "repository", "--root", str(root), "--yes")
    code, dry = install(*args, "--dry-run", answers=answers, confirm=True)
    assert code == 0, dry["problems"]
    assert not (root / ".daily-dev").exists() and not (home / ".daily-dev/bin").exists()
    code, real = install(*args, answers=answers, confirm=True)
    assert code == 0
    assert {(c["file"], c["key"]) for c in dry["changes"]} == {(c["file"], c["key"]) for c in real["changes"]}


def test_skipping_presets_records_none_as_enabled(home, clone, install):
    install_user_resolver(home)
    args = ("--edition", "claude", "--scope", "user", "--yes")
    install(
        *args, answers={**ANSWERS, "claude.permissionPresets": "readonly", "claude.secretProtection": "hooks-baseline"}
    )
    off = {**ANSWERS, "claude.permissionPresets": "skip", "claude.secretProtection": "skip"}
    code, out = install(*args, answers=off)
    assert code == 0 and out["changes"] == [], "the choices are recorded, so only --reconfigure changes them"
    code, _ = install(*args, "--reconfigure", answers=off)
    assert code == 0
    rec = load(home / ".daily-dev/config.json")["claude"]
    assert rec["permissionPresets"]["presets"] == [] and rec["permissionPresets"]["managed"]["allow"] == []
    assert rec["secretProtection"]["enabled"] is False and rec["secretProtection"]["presets"] == []
    assert rec["secretProtection"]["managedDeny"] == []
    assert "permissions" not in load(home / ".claude/settings.json") or not any(
        load(home / ".claude/settings.json")["permissions"].get(k) for k in ("deny", "ask")
    )
    code, again = install(*args, answers=ANSWERS)
    assert again["changes"] == [], "a later --yes keeps the skip"


def test_link_mode_refuses_a_linked_skills_folder(home, clone, install, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    root = make_repo(home / "team")
    (root / ".claude").symlink_to(outside)
    save(home / ".daily-dev/config.json", {"repoMode": "source"})
    answers = {**CLAUDE_REPO, "claude.skillMode": "link"}
    code, out = install("--edition", "claude", "--scope", "repository", "--root", str(root), "--yes", answers=answers)
    assert code == 3 and "symbolic link" in out["problems"][0]["message"]
    assert list(outside.iterdir()) == []


def test_install_records_no_shared_setting_the_user_already_had(home, install):
    import json

    settings = home / ".claude/settings.json"
    settings.parent.mkdir(parents=True)
    own = {"type": "command", "command": "my-status-line"}
    settings.write_text(
        json.dumps({"env": {"CLAUDE_CODE_ENABLE_TODO_TOOLS": "1"}, "statusLine": own}), encoding="utf-8"
    )
    code, out = install("--edition", "claude", "--scope", "user", "--yes")
    assert code == 0, out
    rec = json.loads((home / ".daily-dev/config.json").read_text(encoding="utf-8"))["claude"]
    assert rec["settingsAdded"] == []


def test_reinstalling_an_install_from_before_the_record_keeps_its_ownership(home, install, clone):
    import json

    from tests.fixtures import git

    settings = home / ".claude/settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(json.dumps({"env": {"CLAUDE_CODE_ENABLE_TODO_TOOLS": "1"}}), encoding="utf-8")
    head = git(clone, "rev-parse", "HEAD")
    record = {"repoMode": "clone", "claude": {"ref": head, "configVersion": 9, "excludeSkills": []}}
    (home / ".daily-dev/config.json").write_text(json.dumps(record), encoding="utf-8")
    code, out = install("--edition", "claude", "--scope", "user", "--yes")
    assert code == 0, out
    rec = json.loads((home / ".daily-dev/config.json").read_text(encoding="utf-8"))["claude"]
    # The install exists, so only what is missing comes back; a status line the user removed stays removed.
    assert rec["settingsAdded"] == ["env.CLAUDE_CODE_ENABLE_TODO_TOOLS"] and rec["configVersion"] == 9
