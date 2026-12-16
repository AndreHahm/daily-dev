"""Install records: ``~/.daily-dev/config.json`` and ``~/.daily-dev/projects/<id>.json``.

The models only validate. Edits patch the raw dict read from the file, so a rewrite keeps the user's key order
and unknown keys, and creates only the objects an edit names. Each patch re-reads the file, so it never writes
back an earlier read, and it never touches ``settings``, which the settings resolver owns.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from daily_dev.core.files import read_json, write_json
from daily_dev.core.result import Action, Change
from daily_dev.core.values import same


class Model(BaseModel):
    model_config = ConfigDict(extra="allow")


class Feature(Model):
    enabled: bool | None = None


class SecretProtection(Feature):
    presets: list[str] | None = None
    managedDeny: list[str] | None = None


class ManagedRules(Model):
    allow: list[str] | None = None
    ask: list[str] | None = None
    deny: list[str] | None = None


class PermissionPresets(Model):
    presets: list[str] | None = None
    managed: ManagedRules | None = None


class McpServers(Model):
    managed: list[str] | None = None


class EditionRecord(Model):
    excludeSkills: list[str] | None = None
    autoMode: str | None = None  # Claude: "auto" or "add", the answer to the auto mode question
    linkSkills: bool | None = None
    lastUpdateHead: str | None = None
    configVersion: int | None = None
    root: str | None = None
    skillsTracked: bool | None = None
    instructions: str | None = None
    instructionsTarget: str | None = None  # Codex User scope: "user", "project", or "both"
    instructionsFiles: list[str] | None = None  # User scope: a repository's file the additions also went to
    settingsAdded: list[str] | None = None  # shared settings install added, which uninstall may remove
    secretProtection: SecretProtection | None = None
    taskContinuation: Feature | None = None
    permissionPresets: PermissionPresets | None = None
    mcpServers: McpServers | None = None
    pendingMerges: dict[str, Any] | None = None  # skill to its merge folder and the head it merges to


class Oracle(Model):
    chatgptUrl: str | None = None
    chromeProfile: str | None = None


class Cli(Model):
    buildTree: str | None = None  # git rev-parse HEAD:cli of the clone the installed CLI was built from


class SharedConfig(Model):
    """``~/.daily-dev/config.json``: the shared values and the User-scope install records."""

    repoMode: Literal["clone", "fork", "source"] | None = None
    oracle: Oracle | None = None
    cli: Cli | None = None
    settings: dict[str, Any] | None = None
    claude: EditionRecord | None = None
    codex: EditionRecord | None = None


class ProjectRecord(Model):
    """``~/.daily-dev/projects/<id>.json``: the Repository-scope install records of one repository."""

    claude: EditionRecord | None = None
    codex: EditionRecord | None = None


RecordModel = type[SharedConfig] | type[ProjectRecord]


class _Remove:
    def __repr__(self) -> str:
        return "REMOVE"


REMOVE: Any = _Remove()
"""An edit value that removes the key."""

Edit = tuple[Sequence[str], Any]


def model_for(path: Path) -> RecordModel:
    return SharedConfig if path.name == "config.json" and path.parent.name == ".daily-dev" else ProjectRecord


def load(path: Path) -> SharedConfig | ProjectRecord:
    """Validate the record at ``path``; a missing file is an empty record."""
    return model_for(path).model_validate(read_json(path) or {})


def edition_record(path: Path, edition: str) -> EditionRecord | None:
    record = load(path)
    value = getattr(record, edition, None)
    return value if isinstance(value, EditionRecord) else None


def _apply(raw: dict[str, Any], keys: Sequence[str], value: Any) -> Action | None:
    """Set or remove one key path in ``raw``; None when nothing changed."""
    *parents, leaf = keys
    node = raw
    for key in parents:
        child = node.get(key)
        if not isinstance(child, dict):
            if value is REMOVE:
                return None
            child = {}
            node[key] = child
        node = child
    if value is REMOVE:
        if leaf not in node:
            return None
        del node[leaf]
        return Action.removed
    if leaf in node:
        if same(node[leaf], value):
            return None
        node[leaf] = value
        return Action.changed
    node[leaf] = value
    return Action.added


def apply_edits(path: Path, raw: dict[str, Any], edits: Sequence[Edit]) -> list[Change]:
    """Apply ``edits`` to ``raw``, the content of the record at ``path``, in place, and return the changes."""
    for keys, _ in edits:
        if not keys or keys[0] == "settings":
            msg = "the settings object belongs to the settings resolver"
            raise ValueError(msg)
    model = model_for(path)
    model.model_validate(raw)
    changes = []
    for keys, value in edits:
        action = _apply(raw, keys, value)
        if action is not None:
            changes.append(Change(str(path), ".".join(keys), action, None if value is REMOVE else value))
    if changes:
        model.model_validate(raw)
    return changes


def patch(path: Path, edits: Sequence[Edit], *, delete_when_empty: bool = False, dry_run: bool = False) -> list[Change]:
    """Apply ``edits`` to the record at ``path`` and return the changes; the caller holds the write lock."""
    raw = read_json(path) or {}
    changes = apply_edits(path, raw, edits)
    if not changes:
        return []
    if not dry_run:
        if delete_when_empty and not raw:
            path.unlink(missing_ok=True)
            return [*changes, Change(str(path), "", Action.removed)]
        write_json(path, raw, root=None)
    return changes
