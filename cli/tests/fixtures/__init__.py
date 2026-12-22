"""Builders for scratch homes, repositories, a stand-in Daily-Dev clone, and stub executables."""

import json
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
CONFIG = REPO / "config"

STUB = """#!/bin/sh
printf '%s\\n' "$0 $*" >> "{log}"
exit 0
"""

USER_HOOK = "/home/someone/bin/my-own-hook.sh"
USER_RULE = "Bash(make test)"


def git(cwd: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)
    return result.stdout.strip()


def make_repo(path: Path) -> Path:
    """A git repository with one commit, at ``path``."""
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "test@example.invalid")
    git(path, "config", "user.name", "Test")
    (path / "README.md").write_text("test\n", encoding="utf-8")
    git(path, "add", "README.md")
    git(path, "commit", "-q", "-m", "init")
    return Path(git(path, "rev-parse", "--show-toplevel"))


def install_stubs(folder: Path, log: Path, names: tuple[str, ...] = ("claude", "codex", "gh")) -> None:
    """Executables that only record how they were called, one line per call in ``log``."""
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        stub = folder / name
        stub.write_text(STUB.format(log=log), encoding="utf-8")
        stub.chmod(0o755)


def make_clone(home: Path, skills: tuple[str, ...] = ("dd-alpha", "dd-beta")) -> Path:
    """A stand-in ``~/.daily-dev/repo`` with both editions' skills and the real resolver."""
    clone = home / ".daily-dev" / "repo"
    for edition in ("claude", "codex"):
        for name in skills:
            folder = clone / edition / "skills" / name
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: test\n---\n", encoding="utf-8")
    shutil.copytree(CONFIG, clone / "config")
    make_repo(clone)
    return clone


def install_user_resolver(home: Path) -> Path:
    """The user copy of the resolver in ``~/.daily-dev/bin``, from the real ``config/``."""
    folder = home / ".daily-dev" / "bin"
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("dd-config", "config.schema.json", "daily-dev.gitignore", "SHA256SUMS"):
        shutil.copy2(CONFIG / name, folder / name)
    return folder / "dd-config"


def user_settings(path: Path) -> dict:
    """Claude settings that already hold the user's own hook and rule, which no command may touch."""
    data = {
        "permissions": {"allow": [USER_RULE]},
        "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": USER_HOOK}]}]},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


EDITION_FILES = ("hooks", "presets", "ADDITIONS.md", "MIGRATION.md", "mcp.json")


def make_full_clone(home: Path, skills: tuple[str, ...] = ("dd-help", "dd-config", "dd-consult-oracle")) -> Path:
    """A stand-in ``~/.daily-dev/repo`` with the real hooks, presets, additions, migrations, and some skills."""
    clone = home / ".daily-dev" / "repo"
    for edition in ("claude", "codex"):
        for name in EDITION_FILES:
            src = REPO / edition / name
            if src.is_dir():
                shutil.copytree(src, clone / edition / name)
            elif src.is_file():
                (clone / edition).mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, clone / edition / name)
        for name in skills:
            shutil.copytree(REPO / edition / "skills" / name, clone / edition / "skills" / name)
    shutil.copytree(CONFIG, clone / "config")
    make_repo(clone)
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "-m", "clone")
    return clone


def publish(clone: Path, bare: Path, tag: str | None = "v0.1.0") -> Path:
    """A bare upstream repository the clone's ``origin`` points at, with the clone's HEAD released as ``tag``.

    A new install lands on the latest release, so a clone without one has nothing to install.
    """
    subprocess.run(["git", "clone", "-q", "--bare", str(clone), str(bare)], check=True)
    if tag:
        git(bare, "tag", tag, "HEAD")
    git(clone, "remote", "add", "origin", str(bare))
    git(clone, "fetch", "-q", "origin")
    return bare


def release(clone: Path, tag: str) -> str:
    """Push the clone's HEAD to its origin's ``main`` and release it there as ``tag``; returns the commit."""
    git(clone, "push", "-q", "origin", "HEAD:refs/heads/main")
    git(clone, "tag", tag)
    git(clone, "push", "-q", "origin", f"refs/tags/{tag}")
    return git(clone, "rev-parse", "HEAD")
