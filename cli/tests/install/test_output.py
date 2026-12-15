"""What install writes and prints: snapshots of the generated files, and no secret in any command's output."""

import json
import re

import pytest

from daily_dev.core.target import record_id
from tests.fixtures import install_user_resolver, make_repo
from tests.install.conftest import save

SECRET = "ghp_0123456789abcdefABCDEF0123456789abcd"
ANSWERS = {
    "repoMode": "clone",
    "claude.excludeSkills": ["dd-consult-oracle"],
    "codex.excludeSkills": ["dd-consult-oracle"],
    "claude.agentBrowser": "skip",
    "claude.secretProtection": "hooks-baseline",
    "claude.skillsTracked": "keep",
    "codex.skillsTracked": "keep",
    "claude.instructions": "CLAUDE.local.md",
    "codex.instructions": "AGENTS.md",
}


def normalized(text: str, home, root=None) -> str:
    if root is not None:
        text = text.replace(record_id(str(root)), "<ROOT-ID>").replace(str(root), "<ROOT>")
    text = text.replace(str(home), "<HOME>")
    return re.sub(r'"lastUpdateHead": "[0-9a-f]{40}"', '"lastUpdateHead": "<HEAD>"', text)


@pytest.mark.parametrize("scope", ["user", "repository"])
def test_generated_files(home, clone, install, snapshot, scope):
    root = make_repo(home / "work") if scope == "repository" else None
    save(home / ".daily-dev/config.json", {"settings": {"mcpServers": {"linear": {"enabled": True}}}})
    if root is not None:
        save(root / ".daily-dev.json", {"mcpServers": {"serena": {"enabled": True}}})
    args = ["--edition", "all", "--scope", scope, "--yes"] + (["--root", str(root)] if root else [])
    code, out = install(*args, answers=ANSWERS)
    assert code == 0, out["problems"]
    base = root or home
    paths = [
        base / ".claude/settings.json",
        base / (".claude/settings.local.json" if root else ".claude/settings.json"),
        base / ".codex/hooks.json",
        base / ".codex/config.toml",
        *([root / ".mcp.json"] if root else []),
        *(home / ".daily-dev/projects").glob("*.json"),
        home / ".daily-dev/config.json",
    ]
    files = {}
    for path in dict.fromkeys(paths):
        rel = normalized(str(path), home, root)
        files[rel] = normalized(path.read_text(encoding="utf-8"), home, root)
    assert files == snapshot


def test_no_secret_reaches_any_command_output(home, clone, run, tools, tmp_path):
    """Plant secrets where install reads, then check every command's JSON and dry-run output."""
    install_user_resolver(home)
    save(
        home / ".claude/settings.json",
        {"env": {"GITHUB_TOKEN": SECRET}, "permissions": {"allow": [f"Bash(echo {SECRET})"]}},
    )
    save(home / ".claude.json", {"mcpServers": {"mine": {"command": "x", "env": {"TOKEN": SECRET}}}})
    root = make_repo(home / "work")
    (root / ".git/info/exclude").write_text("/.daily-dev/\n", encoding="utf-8")
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps({**ANSWERS, "githubUser": SECRET}), encoding="utf-8")
    invocations = [
        ["install", "--edition", "all", "--scope", "user", "--yes", "--answers", str(answers)],
        ["init", "--root", str(root)],
        ["help", "install"],
        ["version"],
    ]
    for argv in invocations:
        for extra in (["--json"], ["--json", "--dry-run"], []):
            if argv[0] in ("help", "version") and "--dry-run" in extra:
                continue
            result = run(*argv, *extra)
            assert SECRET not in result.stdout and SECRET not in (result.stderr or ""), f"{argv} {extra}"
