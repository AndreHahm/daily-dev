"""Everything that differs between the editions, as data.

Code outside this module and the per-edition operation modules never branches on an edition's name.
"""

from dataclasses import dataclass, field
from enum import StrEnum


class Scope(StrEnum):
    user = "user"
    repository = "repository"


# Where a Repository-scope hook command finds its script; it exits quietly where the script is missing.
REPOSITORY_HOOK_TAIL = '; [ ! -x "$f" ] || exec "$f"'


@dataclass(frozen=True)
class Hook:
    """One hook registration; ``feature`` is the edition record key that turns it on."""

    feature: str
    event: str
    script: str
    matcher: str | None
    timeout: int = 10


@dataclass(frozen=True)
class SettingsFile:
    """A settings file, relative to the home folder (User scope) or the repository root (Repository scope)."""

    user: str
    repository: str
    format: str  # "json" or "toml"


@dataclass(frozen=True)
class Edition:
    name: str
    title: str
    skills: str
    settings: dict[str, SettingsFile] = field(hash=False)
    repository_hooks: str
    repository_hook_command: str
    user_instructions: str
    repository_instructions: str
    hooks: tuple[Hook, ...]
    presets: str | None = None
    migrations: tuple[object, ...] = field(default=())

    @property
    def source(self) -> str:
        """The edition's folder in the Daily-Dev clone."""
        return self.name

    @property
    def user_hooks(self) -> str:
        """The hook script folder of a User-scope install, relative to the home folder."""
        return f".daily-dev/hooks/{self.name}"

    def features(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(hook.feature for hook in self.hooks))


CLAUDE = Edition(
    name="claude",
    title="Claude Code",
    skills=".claude/skills",
    settings={
        "s": SettingsFile(".claude/settings.json", ".claude/settings.json", "json"),
        "sl": SettingsFile(".claude/settings.json", ".claude/settings.local.json", "json"),
    },
    repository_hooks=".claude/hooks",
    repository_hook_command='f="$CLAUDE_PROJECT_DIR"/.claude/hooks',
    user_instructions=".claude/CLAUDE.md",
    repository_instructions="CLAUDE.local.md",
    hooks=(
        Hook("secretProtection", "PreToolUse", "dd-secret-guard.sh", "Bash"),
        Hook("secretProtection", "PostToolUse", "dd-secret-scrub.sh", "Bash|mcp__.*"),
        Hook("taskContinuation", "Stop", "dd-task-continuation.sh", None),
        Hook("taskContinuation", "SessionStart", "dd-compact-reminder.sh", "compact"),
    ),
    presets="claude/presets",
)

CODEX = Edition(
    name="codex",
    title="Codex",
    skills=".agents/skills",
    settings={
        "toml": SettingsFile(".codex/config.toml", ".codex/config.toml", "toml"),
        "h": SettingsFile(".codex/hooks.json", ".codex/hooks.json", "json"),
    },
    repository_hooks=".codex/hooks",
    repository_hook_command='f="$(git rev-parse --show-toplevel 2>/dev/null)"/.codex/hooks',
    user_instructions=".codex/AGENTS.md",
    repository_instructions="AGENTS.md",
    hooks=(
        Hook("secretProtection", "PreToolUse", "dd-secret-guard.sh", "^Bash$"),
        Hook("secretProtection", "PreToolUse", "dd-secret-scrub.sh", "^Bash$"),
        Hook("taskContinuation", "SessionStart", "dd-compact-reminder.sh", "compact"),
    ),
)

EDITIONS: dict[str, Edition] = {edition.name: edition for edition in (CLAUDE, CODEX)}


def selected(choice: str) -> list[Edition]:
    """The editions an ``--edition`` value names: one, or both for ``all``."""
    return list(EDITIONS.values()) if choice == "all" else [EDITIONS[choice]]
