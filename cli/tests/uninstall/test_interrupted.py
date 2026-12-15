"""An interrupted install or uninstall: uninstall still removes everything that was written."""

import pytest

from daily_dev.core import files
from daily_dev.core.files import dump_json
from tests.fixtures import make_repo
from tests.uninstall.conftest import ALL, FULL, snapshot_tree

REAL = files.atomic_write
# What uninstall leaves on purpose while the Daily-Dev home stays: the shared home, the ignore entries, and the
# project's .daily-dev folder.
LEFTOVER_PREFIXES = (".daily-dev/", ".config/git/ignore", "work/.daily-dev/", "work/.git/info/exclude")


def fail_after(monkeypatch, fail_at: int) -> dict:
    real, count = files.atomic_write, {"n": 0}

    def flaky(*args, **kwargs):
        count["n"] += 1
        if count["n"] == fail_at:
            raise OSError("disk full")
        return real(*args, **kwargs)

    monkeypatch.setattr(files, "atomic_write", flaky)
    return count


def unexpected(before: dict, after: dict) -> list[str]:
    differ = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
    return sorted(k for k in differ if not k.startswith(LEFTOVER_PREFIXES))


@pytest.mark.parametrize("edition", ["claude", "codex"])
@pytest.mark.parametrize("scope", ["user", "repository"])
@pytest.mark.parametrize("fail_at", range(1, 40, 3))
def test_uninstall_removes_what_an_interrupted_install_wrote(
    home, clone, install, uninstall, monkeypatch, fail_at, scope, edition
):
    settings = home / ".claude/settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(dump_json({"permissions": {"deny": ["Read(./mine/**)"], "allow": ["Bash(make *)"]}}))
    root = make_repo(home / "work") if scope == "repository" else None
    skip = (home / ".daily-dev/repo", home / ".local/share/Trash")
    before = snapshot_tree(home, skip)
    args = ["--edition", edition, "--scope", scope, "--yes"] + (["--root", str(root)] if root else [])
    count = fail_after(monkeypatch, fail_at)
    code, out = install(*args, answers=FULL)
    assert code == (1 if count["n"] >= fail_at else 0), out["problems"]
    monkeypatch.setattr(files, "atomic_write", REAL)
    code, out = uninstall(*args, answers=ALL)
    assert code == 0, out["problems"]
    assert unexpected(before, snapshot_tree(home, skip)) == []


@pytest.mark.parametrize("edition", ["claude", "codex"])
@pytest.mark.parametrize("fail_at", range(1, 12, 2))
def test_an_interrupted_uninstall_resumes(home, clone, install, uninstall, monkeypatch, fail_at, edition):
    settings = home / ".claude/settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(dump_json({"model": "opus"}))
    skip = (home / ".daily-dev/repo", home / ".local/share/Trash")
    before = snapshot_tree(home, skip)
    args = ["--edition", edition, "--scope", "user", "--yes"]
    install(*args, answers=FULL)
    count = fail_after(monkeypatch, fail_at)
    code, out = uninstall(*args, answers=ALL)
    if count["n"] >= fail_at:
        assert code == 1 and "run uninstall again" in out["problems"][0]["message"]
    monkeypatch.setattr(files, "atomic_write", REAL)
    code, out = uninstall(*args, answers=ALL)
    assert code == 0, out["problems"]
    assert unexpected(before, snapshot_tree(home, skip)) == []
