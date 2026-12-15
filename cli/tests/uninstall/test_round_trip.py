"""Install, then uninstall: everything Daily-Dev wrote goes, and only the documented leftovers stay."""

from pathlib import Path

import pytest

from daily_dev.core.files import dump_json
from daily_dev.core.target import record_id
from tests.fixtures import make_repo
from tests.uninstall.conftest import ALL, FULL, snapshot_tree, trash

USER_HOOK = "/usr/local/bin/my-own-guard.sh"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def user_files(home: Path) -> None:
    """The user's own settings, hooks, instructions, and a foreign skill link, which must all survive."""
    claude_hook = {"matcher": "Bash", "hooks": [{"type": "command", "command": USER_HOOK}]}
    write(
        home / ".claude/settings.json",
        dump_json(
            {"model": "opus", "permissions": {"allow": ["Bash(make *)"]}, "hooks": {"PreToolUse": [claude_hook]}}
        ),
    )
    write(home / ".claude/CLAUDE.md", "# My Rules\n\nBe kind.\n")
    codex_hook = {"matcher": "^Bash$", "hooks": [{"type": "command", "command": USER_HOOK}]}
    write(home / ".codex/hooks.json", dump_json({"hooks": {"PreToolUse": [codex_hook]}}))
    write(home / ".codex/config.toml", 'model = "gpt"\n')
    write(home / ".codex/AGENTS.md", "# Mine\n\nKeep this.\n")
    (home / ".claude/skills").mkdir(parents=True)
    (home / ".claude/skills/dd-consult-oracle").symlink_to("/somewhere/else")


def changed(before: dict[str, bytes], after: dict[str, bytes], home: Path, root: Path | None) -> list[str]:
    names = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    if root is not None:
        names = [n.replace(record_id(str(root)), "<ROOT-ID>") for n in names]
    return names


@pytest.mark.parametrize("edition", ["claude", "codex"])
@pytest.mark.parametrize("scope", ["user", "repository"])
def test_install_then_uninstall_leaves_only_the_documented_leftovers(
    home, clone, install, uninstall, snapshot, edition, scope
):
    user_files(home)
    root = make_repo(home / "work") if scope == "repository" else None
    if root is not None:
        write(root / "AGENTS.md", "# Team\n\nShip small.\n")
    skip = (home / ".daily-dev/repo", home / ".local/share/Trash")
    before = snapshot_tree(home, skip)
    args = ["--edition", edition, "--scope", scope, "--yes"] + (["--root", str(root)] if root else [])
    code, out = install(*args, answers=FULL)
    assert code == 0, out["problems"]

    code, out = uninstall(*args, answers=ALL)
    assert code == 0, out["problems"]
    after = snapshot_tree(home, skip)
    assert changed(before, after, home, root) == snapshot
    assert (home / ".claude/skills/dd-consult-oracle").readlink() == Path("/somewhere/else")
    assert any("Left in place on purpose" in n for n in out["notes"])

    code, again = uninstall(*args, answers=ALL)
    assert code == 0 and again["changes"] == [], "a second uninstall finds nothing to remove"


@pytest.mark.parametrize("edition", ["claude", "codex"])
@pytest.mark.parametrize("scope", ["user", "repository"])
def test_a_dry_run_plans_what_the_real_run_removes(home, clone, install, uninstall, edition, scope):
    user_files(home)
    root = make_repo(home / "work") if scope == "repository" else None
    args = ["--edition", edition, "--scope", scope, "--yes"] + (["--root", str(root)] if root else [])
    install(*args, answers=FULL)
    before = snapshot_tree(home, (home / ".daily-dev/repo",))
    code, dry = uninstall(*args, "--dry-run", answers=ALL)
    assert code == 0 and dry["dryRun"] is True, dry["problems"]
    assert snapshot_tree(home, (home / ".daily-dev/repo",)) == before
    code, real = uninstall(*args, answers=ALL)
    assert code == 0
    assert [(c["file"], c["key"], c["action"]) for c in dry["changes"]] == [
        (c["file"], c["key"], c["action"]) for c in real["changes"]
    ]
    assert trash(home).is_dir(), "removed files went to the trash"
