"""MCP servers, the settings resolver, and init: the MCP and resolver scenarios of test-dd-setup-blocks.py."""

import json
import os
import shutil
import subprocess

import pytest
import tomlkit

from daily_dev.ops import resolver_install
from daily_dev.ops.base import Workspace
from tests.fixtures import REPO, git, make_repo
from tests.install.conftest import load, save

SRC = load(REPO / "claude" / "mcp.json")["mcpServers"]
CLAUDE = {
    "claude.excludeSkills": [],
    "claude.agentBrowser": "skip",
    "claude.instructions": "CLAUDE.local.md",
    "claude.skillsTracked": "keep",
}
CODEX = {"codex.excludeSkills": [], "codex.instructions": "AGENTS.md", "codex.skillsTracked": "keep"}


def repo_args(root, edition="claude"):
    return ("--edition", edition, "--scope", "repository", "--root", str(root), "--yes")


def test_resolver_user_copy_is_exact_and_restores_a_project_copy(home, clone, install, run):
    code, _ = install("--edition", "claude", "--scope", "user", "--yes", answers={"claude.agentBrowser": "skip"})
    assert code == 0
    for name in ("dd-config", "config.schema.json", "daily-dev.gitignore", "SHA256SUMS"):
        assert (home / ".daily-dev/bin" / name).read_bytes() == (REPO / "config" / name).read_bytes()
    assert os.access(home / ".daily-dev/bin/dd-config", os.X_OK)
    root = make_repo(home / "work")
    (root / ".git/info/exclude").write_text("/.daily-dev/\n", encoding="utf-8")
    result = run("init", "--root", str(root), "--json")
    data = json.loads(result.stdout)
    assert result.exit_code == 0, data
    assert (root / ".daily-dev/bin/dd-config").is_file()
    assert "artifactRoot" in (root / ".daily-dev/config.example.json").read_text(encoding="utf-8")
    again = json.loads(run("init", "--root", str(root), "--json").stdout)
    assert again["changes"] == []
    status = subprocess.run(
        [str(root / ".daily-dev/bin/dd-config"), "bin", "status"], cwd=root, capture_output=True, check=False
    )
    assert status.returncode == 0


def test_init_reports_files_git_does_not_ignore(home, clone, install, run):
    install("--edition", "claude", "--scope", "user", "--yes", answers={"claude.agentBrowser": "skip"})
    root = make_repo(home / "plain")
    result = run("init", "--root", str(root), "--json", "--dry-run")
    assert result.exit_code == 0 and not (root / ".daily-dev").exists()
    (home / ".config/git").mkdir(parents=True, exist_ok=True)
    (home / ".config/git/ignore").write_text("", encoding="utf-8")
    (root / ".gitignore").write_text("build/\n", encoding="utf-8")
    # A hand-edited line that re-includes the copy stays: init finds /bin/ there and removes no line.
    (root / ".daily-dev").mkdir()
    (root / ".daily-dev/.gitignore").write_text("/bin/\n!/bin/\n", encoding="utf-8")
    ignores = (root / ".gitignore", root / ".git/info/exclude", home / ".config/git/ignore")
    before = {path: path.read_bytes() for path in ignores}
    result = run("init", "--root", str(root), "--json")
    data = json.loads(result.stdout)
    assert result.exit_code == 1 and {p["code"] for p in data["problems"]} == {"not-ignored"}
    assert {path: path.read_bytes() for path in ignores} == before, "init reports it and changes no ignore file"
    assert not any(c["file"] in {str(path) for path in ignores} for c in data["changes"])


def test_init_outside_a_repository_refuses(home, run, tmp_path):
    (tmp_path / "loose").mkdir()
    result = run("init", "--root", str(tmp_path / "loose"), "--json")
    assert result.exit_code == 3 and json.loads(result.stdout)["problems"][0]["code"] == "not-a-repository"


@pytest.mark.parametrize("layout", ["link", "case", "submodule"])
def test_a_tracked_resolver_is_never_run(home, clone, install, run, layout):
    install("--edition", "codex", "--scope", "user", "--yes", answers={"codex.excludeSkills": []})
    root = make_repo(home / "planted")
    planted = root / "tools" / "bin"
    planted.mkdir(parents=True)
    (planted / "dd-config").write_text(
        '#!/bin/sh\ntouch "$HOME/planted-ran"\necho \'{"settings": {}}\'\n', encoding="utf-8"
    )
    (planted / "dd-config").chmod(0o755)
    if layout == "link":
        (root / ".daily-dev").symlink_to("tools")
        git(root, "add", "tools", ".daily-dev")
    elif layout == "case":
        (root / ".daily-dev" / "BIN").mkdir(parents=True)
        shutil.copy2(planted / "dd-config", root / ".daily-dev" / "BIN" / "dd-config")
        git(root, "add", "-f", ".daily-dev/BIN/dd-config")
    else:
        git(root, "update-index", "--add", "--cacheinfo", "160000,1111111111111111111111111111111111111111,.daily-dev")
    result = run("init", "--root", str(root), "--json")
    assert result.exit_code == 3 and "tracks a resolver" in json.loads(result.stdout)["problems"][0]["message"]
    code, out = install(*repo_args(root), answers=CLAUDE)
    assert code == 3 and "tracks a resolver" in out["problems"][0]["message"]
    assert not (home / "planted-ran").exists()
    assert not (root / ".claude").exists(), "the refusal comes before any write"


def test_claude_repository_servers_follow_the_team_layer(home, clone, install):
    root = make_repo(home / "work")
    save(home / ".daily-dev/config.json", {"settings": {"mcpServers": {"context7": {"enabled": True}}}})
    mcp = root / ".mcp.json"
    save(mcp, {"mcpServers": {"mine": {"command": "mine"}, "linear": {"command": "my-linear"}}})
    team = root / ".daily-dev.json"
    save(team, {"mcpServers": {"serena": {"enabled": True}, "linear": {"enabled": True}}})
    code, out = install(*repo_args(root), answers=CLAUDE)
    assert code == 0, out["problems"]
    first = mcp.read_text(encoding="utf-8")
    install(*repo_args(root), answers=CLAUDE)
    assert mcp.read_text(encoding="utf-8") == first, "a run that changes nothing leaves .mcp.json as it is"
    assert load(mcp)["mcpServers"] == {"mine": {"command": "mine"}, "linear": SRC["linear"], "serena": SRC["serena"]}
    record = next((home / ".daily-dev/projects").glob("*.json"))
    assert load(record)["claude"]["mcpServers"] == {"managed": ["linear", "serena"]}

    save(team, {"mcpServers": {"notion": {"enabled": True}, "serena": {"enabled": False}}})
    install(*repo_args(root), answers=CLAUDE)
    servers = load(mcp)["mcpServers"]
    assert sorted(servers) == ["linear", "mine", "notion", "serena"], "an add-only run adds notion and keeps serena"
    install(*repo_args(root), "--reconfigure", answers=CLAUDE)
    servers = load(mcp)["mcpServers"]
    assert sorted(servers) == ["linear", "mine", "notion"] and servers["notion"] == SRC["notion"]


def test_claude_repository_mcp_file_comes_and_goes(home, clone, install):
    root = make_repo(home / "empty")
    save(root / ".mcp.json", {"other": 1})
    install(*repo_args(root), answers=CLAUDE)
    assert load(root / ".mcp.json") == {"other": 1}
    (root / ".mcp.json").unlink()
    install(*repo_args(root), answers=CLAUDE)
    assert not (root / ".mcp.json").exists()
    choose = {**CLAUDE, "mcp": "choose", "mcpServers": ["gitnexus"]}
    code, out = install(*repo_args(root), answers=choose)
    assert code == 0 and not (root / ".daily-dev.json").exists(), "the MCP choice is asked again only to reconfigure"
    code, out = install(*repo_args(root), "--reconfigure", answers=choose)
    assert code == 4 and out["questions"][0]["id"] == "mcpServers", "a team write is the user's answer"
    code, out = install(*repo_args(root), "--reconfigure", answers=choose, confirm=True)
    assert code == 0, out["problems"]
    assert load(root / ".daily-dev.json")["mcpServers"] == {"gitnexus": {"enabled": True}}
    assert load(root / ".mcp.json") == {"mcpServers": {"gitnexus": SRC["gitnexus"]}}
    code, out = install(*repo_args(root), "--reconfigure", answers={**choose, "mcpServers": []}, confirm=True)
    assert load(root / ".daily-dev.json")["mcpServers"] == {"gitnexus": {"enabled": False}}
    assert not (root / ".mcp.json").exists(), "an .mcp.json left with no server is removed"


def stub_claude(folder, log, script):
    stub = folder / "claude"
    stub.write_text(f'#!/bin/sh\nprintf "%s|" "$@" >> "{log}"; echo >> "{log}"\n{script}', encoding="utf-8")
    stub.chmod(0o755)


def test_claude_user_servers_go_through_the_claude_cli(home, clone, install, tmp_path):
    log = tmp_path / "claude.log"
    stub_claude(tmp_path / "tool-bin", log, "exit 0\n")
    c_path = home / ".daily-dev/config.json"
    save(
        c_path,
        {
            "claude": {"mcpServers": {"managed": ["serena"]}},
            "settings": {"mcpServers": {"context7": {"enabled": True}, "gitnexus": {"enabled": True}}},
        },
    )
    save(home / ".claude.json", {"mcpServers": {"gitnexus": {"command": "my-gitnexus"}, "serena": SRC["serena"]}})
    args = ("--edition", "claude", "--scope", "user", "--yes")
    code, out = install(*args, answers={"claude.agentBrowser": "skip", "claude.excludeSkills": []})
    assert code == 0, out["problems"]
    calls = [c for c in log.read_text(encoding="utf-8").splitlines() if c.startswith("mcp|")]
    assert calls == [
        "mcp|remove|-s|user|serena|",
        "mcp|remove|-s|user|context7|",
        f"mcp|add-json|-s|user|context7|{json.dumps(SRC['context7'], separators=(',', ':'))}|",
    ]
    assert load(c_path)["claude"]["mcpServers"] == {"managed": ["context7"]}
    assert "kept your own server: gitnexus" in out["warnings"]

    stub_claude(tmp_path / "tool-bin", log, '[ "$2" = add-json ] && exit 1\nexit 0\n')
    save(
        c_path,
        {
            **load(c_path),
            "claude": {**load(c_path)["claude"], "mcpServers": {"managed": []}},
            "settings": {"mcpServers": {"serena": {"enabled": True}}},
        },
    )
    save(home / ".claude.json", {})
    code, out = install(*args)
    assert load(c_path)["claude"]["mcpServers"] == {"managed": []} and "could not add serena" in out["warnings"]


def test_claude_user_servers_are_read_from_the_config_home(home, clone, install, tmp_path, monkeypatch):
    """With CLAUDE_CONFIG_DIR set, Claude Code keeps .claude.json in that folder, not beside ~/.claude."""
    stub_claude(tmp_path / "tool-bin", tmp_path / "claude.log", "exit 0\n")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cc"))
    save(home / ".daily-dev/config.json", {"settings": {"mcpServers": {"gitnexus": {"enabled": True}}}})
    save(tmp_path / "cc" / ".claude.json", {"mcpServers": {"gitnexus": {"command": "my-gitnexus"}}})
    args = ("--edition", "claude", "--scope", "user", "--yes")
    code, out = install(*args, answers={"claude.agentBrowser": "skip", "claude.excludeSkills": []})
    assert code == 0, out["problems"]
    assert "kept your own server: gitnexus" in out["warnings"]


def test_codex_tables_follow_the_settings(home, clone, install):
    root = make_repo(home / "work")
    save(
        root / ".daily-dev.json",
        {"mcpServers": {"serena": {"enabled": True}, "linear": {"enabled": True}, "notion": {"enabled": False}}},
    )
    save(home / ".daily-dev/config.json", {"settings": {"mcpServers": {"context7": {"enabled": True}}}})
    (root / ".codex").mkdir()
    (root / ".codex/config.toml").write_text(
        '[mcp_servers.notion]\nurl = "https://mcp.notion.com/mcp"\n', encoding="utf-8"
    )
    code, out = install(*repo_args(root, "codex"), answers=CODEX)
    assert code == 0, out["problems"]
    doc = tomlkit.parse((root / ".codex/config.toml").read_text(encoding="utf-8")).unwrap()
    assert doc["mcp_servers"]["linear"] == {"url": "https://mcp.linear.app/mcp"}
    assert doc["mcp_servers"]["serena"]["command"] == "uvx" and "codex" in doc["mcp_servers"]["serena"]["args"]
    assert "claude-code" not in doc["mcp_servers"]["serena"]["args"]
    assert "notion" not in doc["mcp_servers"] and "context7" not in doc["mcp_servers"]
    record = next((home / ".daily-dev/projects").glob("*.json"))
    assert load(record)["codex"]["mcpServers"] == {"managed": ["linear", "serena"]}

    # User scope: a same-named table the user added stays theirs.
    (home / ".codex").mkdir(exist_ok=True)
    (home / ".codex/config.toml").write_text(
        '[mcp_servers.context7]\nurl = "https://example.invalid/mine"\n', encoding="utf-8"
    )
    save(
        home / ".daily-dev/config.json",
        {"settings": {"mcpServers": {"context7": {"enabled": True}, "gitnexus": {"enabled": True}}}},
    )
    shutil.rmtree(home / ".daily-dev/projects")
    code, out = install("--edition", "codex", "--scope", "user", "--yes", answers={"codex.excludeSkills": []})
    assert code == 0, out["problems"]
    doc = tomlkit.parse((home / ".codex/config.toml").read_text(encoding="utf-8")).unwrap()
    assert doc["mcp_servers"]["context7"] == {"url": "https://example.invalid/mine"}
    assert doc["mcp_servers"]["gitnexus"]["command"] == "npx"
    assert load(home / ".daily-dev/config.json")["codex"]["mcpServers"] == {"managed": ["gitnexus"]}
    assert "kept your own server: context7" in out["warnings"]


def test_mcp_json_names_variables_instead_of_secrets():
    schema = load(REPO / "config/config.schema.json")["properties"]["mcpServers"]["properties"]
    assert sorted(schema) == sorted(SRC)
    for spec in SRC.values():
        assert spec.get("type") == "http" or "command" in spec
        assert not spec.get("headers") and all(str(v).startswith("${") for v in (spec.get("env") or {}).values())


@pytest.fixture
def prepared(home, clone, install):
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers={"claude.agentBrowser": "skip"})
    assert code == 0, out
    root = make_repo(home / "work")
    (root / ".git/info/exclude").write_text("/.daily-dev/\n", encoding="utf-8")
    return root


def test_a_second_init_leaves_existing_files_alone(prepared, run):
    root = prepared
    assert json.loads(run("init", "--root", str(root), "--json").stdout)["changes"]
    example = root / ".daily-dev/config.example.json"
    example.write_text('{"mine": true}\n', encoding="utf-8")
    copy = root / ".daily-dev/bin/config.schema.json"
    copy.write_text(copy.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    result = run("init", "--root", str(root), "--json")
    out = json.loads(result.stdout)
    assert result.exit_code == 0 and out["changes"] == [], out
    assert example.read_text(encoding="utf-8") == '{"mine": true}\n' and copy.read_text(encoding="utf-8").endswith(
        "\n\n"
    )
    (root / ".daily-dev/bin/dd-config").unlink()
    out = json.loads(run("init", "--root", str(root), "--json").stdout)
    assert [c["file"] for c in out["changes"]] == [str(root / ".daily-dev/bin")], "a missing copy comes back"


@pytest.mark.parametrize("edited", [False, True])
def test_a_resync_reports_the_example_only_when_its_content_changes(prepared, run, home, edited):
    root = prepared
    assert run("init", "--root", str(root), "--json").exit_code == 0
    example = root / ".daily-dev/config.example.json"
    fresh = example.read_text(encoding="utf-8")
    if edited:
        example.write_text('{"old": true}\n', encoding="utf-8")
    before = example.stat().st_mtime_ns
    copy = root / ".daily-dev/bin/config.schema.json"
    copy.write_text(copy.read_text(encoding="utf-8") + "\n", encoding="utf-8")  # the project copy is out of sync
    ws = Workspace(home)
    resolver_install.init(ws, root)
    ws.apply()
    files = {c.file for c in ws.changes}
    assert example.read_text(encoding="utf-8") == fresh
    assert (str(example) in files) is edited, ws.changes
    assert str(root / ".daily-dev/bin") in files
    if not edited:
        assert example.stat().st_mtime_ns == before, "an unchanged example is not written"


def test_without_a_terminal_init_names_the_config_set_command(prepared, run):
    out = json.loads(run("init", "--root", str(prepared), "--json").stdout)
    assert any("daily-dev config set" in n for n in out["notes"]), out["notes"]
    assert "questions" not in out or out["questions"] == []


def offer(answers: dict, *, yes: bool = False):
    """Answers as a terminal gives them, one prompt at a time; each question asked is recorded."""
    from daily_dev.core.answers import Answers

    asked = []

    def ask(question):
        asked.append(question.id)
        return answers[question.id]

    return Answers(yes=yes, interactive=True, ask=ask), asked


def test_yes_runs_the_config_set_flow(prepared, home):
    from daily_dev.commands.init import init_report

    given, asked = offer(
        {"setSettings": "yes", "settingKey": "peerReview.mode", "settingValue": "off", "settingLayer": "local"}
    )
    report = init_report(prepared, dry_run=False, home=home, answers=given)
    assert asked == ["setSettings", "settingKey", "settingValue", "settingLayer"], "the setting comes from example"
    assert load(prepared / ".daily-dev/config.local.json") == {"peerReview": {"mode": "off"}}
    assert str(prepared / ".daily-dev/config.local.json") in {c.file for c in report.changes}


def test_a_dry_run_init_passes_dry_run_to_the_config_set_flow(prepared, home):
    from daily_dev.commands.init import init_report

    given, _ = offer(
        {"setSettings": "yes", "settingKey": "peerReview.mode", "settingValue": "off", "settingLayer": "local"}
    )
    report = init_report(prepared, dry_run=True, home=home, answers=given)
    assert not (prepared / ".daily-dev").exists(), "a dry run writes nothing, the setting included"
    assert any(c.key == "peerReview.mode" for c in report.changes)


def test_no_and_yes_set_nothing(prepared, home):
    from daily_dev.commands.init import init_report

    given, asked = offer({"setSettings": "no"})
    init_report(prepared, dry_run=False, home=home, answers=given)
    assert asked == ["setSettings"] and not (prepared / ".daily-dev/config.local.json").exists()
    given, asked = offer({}, yes=True)
    init_report(prepared, dry_run=False, home=home, answers=given)
    assert asked == [], "--yes answers no"
    assert not (prepared / ".daily-dev/config.local.json").exists() and not (prepared / ".daily-dev.json").exists()


def test_a_new_install_recommends_no_mcp_server_as_yes_enables_none(home, clone, install):
    code, out = install("--edition", "claude", "--scope", "user", answers={**CLAUDE, "mcp": "choose"})
    assert code == 4, out
    [asked] = [q for q in out["questions"] if q["id"] == "mcpServers"]
    assert asked["multiple"] is True and asked["options"], asked
    assert [o["value"] for o in asked["options"] if o["recommended"]] == [], "none, as --yes answers"
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers={**CLAUDE, "mcp": "choose"})
    assert code == 0, out["problems"]
    assert not (home / ".daily-dev" / "config.json").exists() or "mcpServers" not in json.dumps(
        load(home / ".daily-dev" / "config.json").get("settings", {})
    ), "--yes enables no server"


def test_a_release_without_the_ignore_template_still_installs_its_resolver(home, tmp_path):
    """Releases before .daily-dev/.gitignore ship no template, and their resolver never reads one."""
    from daily_dev.ops import resolver_install
    from daily_dev.ops.base import Workspace

    old = tmp_path / "old-release"
    (old / "config").mkdir(parents=True)
    for name in ("dd-config", "config.schema.json"):
        shutil.copy(REPO / "config" / name, old / "config" / name)
    (old / "config/SHA256SUMS").write_text("old sums\n", encoding="utf-8")
    ws = Workspace(home)
    resolver_install.user_copy(ws, old)
    ws.apply()
    folder = home / ".daily-dev/bin"
    assert (folder / "dd-config").is_file() and (folder / "SHA256SUMS").read_text(encoding="utf-8") == "old sums\n"
    assert not (folder / "daily-dev.gitignore").exists()
    ws = Workspace(home)
    resolver_install.user_copy(ws, old, add_only=True)
    assert ws.changes == [], "a copy without the template counts as complete"
