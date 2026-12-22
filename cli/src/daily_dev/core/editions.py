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
    # The files and folders beside the script that it runs, installed and removed with it.
    files: tuple[str, ...] = ()


@dataclass(frozen=True)
class SettingsFile:
    """A settings file, relative to the config home (User scope) or the repository root (Repository scope)."""

    user: str
    repository: str
    format: str  # "json" or "toml"


@dataclass(frozen=True)
class Edition:
    name: str
    title: str
    skills: str  # relative to the repository root, and to the home folder in User scope unless ``user_skills`` is set
    # The harness's config home: the folder ``config_env`` names when set and not empty, else ``config_folder`` in
    # the home folder. User-scope settings, instructions, and ``user_skills`` live there.
    config_env: str
    config_folder: str
    settings: dict[str, SettingsFile] = field(hash=False)
    repository_hooks: str
    repository_hook_command: str
    user_instructions: str  # relative to the config home
    repository_instructions: str
    hooks: tuple[Hook, ...]
    user_skills: str | None = None  # the User-scope skills folder, relative to the config home
    # A Repository install reads the config home too (Codex: the project trust and the global AGENTS.md).
    repository_config_home: bool = False
    presets: str | None = None
    config_version: int = 0  # the newest migration of the edition, which a new install starts at
    # Its keys once sat at the top level of config.json, which an old install still has until it migrates.
    legacy_top_level: bool = False
    hooks_file: str = "s"  # the settings kind that holds the hook registrations
    hooks_skeleton: str = "{}"  # the JSON a new hooks file starts as
    exclude_always: tuple[str, ...] = ()  # exclude-file lines of every Repository install
    exclude_untracked: tuple[str, ...] = ()  # exclude-file lines when the skills and hooks stay out of git
    # Repository scope: where the additions can go, (record value, label), the recommended one first.
    instruction_choices: tuple[tuple[str, str], ...] = ()
    personal_instructions: str | None = None  # an instructions file git must ignore
    user_instruction_targets: bool = False  # User scope may also write the repository's instructions file
    peer: tuple[str, str] | None = None  # the peer-review CLI and how to install it
    companion: bool = False  # offers the agent-browser companion skill
    # The harness keys each hook's trust by its group and handler index, so removing one shifts later ones.
    positional_hook_trust: bool = False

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
    config_env="CLAUDE_CONFIG_DIR",
    config_folder=".claude",
    settings={
        "s": SettingsFile("settings.json", ".claude/settings.json", "json"),
        "sl": SettingsFile("settings.json", ".claude/settings.local.json", "json"),
    },
    repository_hooks=".claude/hooks",
    repository_hook_command='f="$CLAUDE_PROJECT_DIR"/.claude/hooks',
    user_instructions="CLAUDE.md",
    repository_instructions="CLAUDE.local.md",
    hooks=(
        Hook("secretProtection", "PreToolUse", "dd-secret-guard.sh", "Bash"),
        Hook("secretProtection", "PostToolUse", "dd-secret-scrub.sh", "Bash|mcp__.*"),
        Hook("taskContinuation", "Stop", "dd-task-continuation.sh", None),
        Hook("taskContinuation", "SessionStart", "dd-compact-reminder.sh", "compact"),
        Hook(
            "pythonShims", "SessionStart", "dd-python-shims.sh", None, files=("dd-python-policy.sh", "dd-python-shims")
        ),
    ),
    user_skills="skills",
    presets="claude/presets",
    exclude_always=("/.claude/settings.local.json",),
    exclude_untracked=("/.claude/skills/dd-*/", "/.claude/hooks/dd-*.sh", "/.claude/hooks/dd-*/"),
    instruction_choices=(
        ("CLAUDE.local.md", "CLAUDE.local.md, personal and kept out of git"),
        ("CLAUDE.md", "CLAUDE.md, tracked and shared with the team"),
    ),
    personal_instructions="CLAUDE.local.md",
    peer=("codex", "npm install -g @openai/codex"),
    companion=True,
    config_version=14,
    legacy_top_level=True,
)

CODEX = Edition(
    name="codex",
    title="Codex",
    skills=".agents/skills",  # Codex reads ~/.agents/skills from the home folder, whatever CODEX_HOME says
    config_env="CODEX_HOME",
    config_folder=".codex",
    settings={
        "toml": SettingsFile("config.toml", ".codex/config.toml", "toml"),
        "h": SettingsFile("hooks.json", ".codex/hooks.json", "json"),
    },
    repository_hooks=".codex/hooks",
    repository_hook_command='f="$(git rev-parse --show-toplevel 2>/dev/null)"/.codex/hooks',
    user_instructions="AGENTS.md",
    repository_instructions="AGENTS.md",
    hooks=(
        Hook("secretProtection", "PreToolUse", "dd-secret-guard.sh", "^Bash$"),
        Hook("secretProtection", "PreToolUse", "dd-secret-scrub.sh", "^Bash$"),
        Hook("taskContinuation", "SessionStart", "dd-compact-reminder.sh", "compact"),
        Hook("pythonShims", "PreToolUse", "dd-python-guard.sh", "^Bash$", files=("dd-python-policy.sh",)),
    ),
    hooks_file="h",
    hooks_skeleton='{"hooks": {}}',
    exclude_untracked=("/.agents/skills/dd-*/", "/.codex/hooks/dd-*.sh"),
    instruction_choices=(
        ("AGENTS.md", "The repository's AGENTS.md, tracked and shared with the team"),
        ("~/.codex/AGENTS.md", "The global ~/.codex/AGENTS.md, which reaches every project on this machine"),
    ),
    user_instruction_targets=True,
    repository_config_home=True,
    positional_hook_trust=True,
    peer=("claude", "curl -fsSL https://claude.ai/install.sh | bash"),
    config_version=10,
)

EDITIONS: dict[str, Edition] = {edition.name: edition for edition in (CLAUDE, CODEX)}


def selected(choice: str) -> list[Edition]:
    """The editions an ``--edition`` value names: one, or both for ``all``."""
    return list(EDITIONS.values()) if choice == "all" else [EDITIONS[choice]]
