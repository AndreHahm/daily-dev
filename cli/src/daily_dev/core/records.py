"""Install records: ``~/.daily-dev/config.json`` and ``~/.daily-dev/projects/<id>.json``.

The models only validate. Edits patch the raw dict read from the file, so a rewrite keeps the user's key order
and unknown keys, and creates only the objects an edit names. Each patch re-reads the file, so it never writes
back an earlier read, and it never touches ``settings``, which the settings resolver owns.
"""

import os
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from daily_dev.core.editions import EDITIONS
from daily_dev.core.files import read_json, write_json
from daily_dev.core.result import Action, Change
from daily_dev.core.validate import SKILL_NAME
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


def absolute(value: str) -> str:
    """``value`` when it is an absolute, normalized path; raise ValueError otherwise."""
    if not value.startswith("/") or "\0" in value:
        msg = f"{value!r} is not an absolute path"
        raise ValueError(msg)
    if ".." in value.split("/") or os.path.normpath(value) != value:
        msg = f"{value!r} is not a normalized path"
        raise ValueError(msg)
    return value


class Section(Model):
    """An instruction section install wrote: the file it is in and its heading."""

    file: str
    title: str

    @field_validator("file")
    @classmethod
    def _absolute(cls, value: str) -> str:
        return absolute(value)

    @field_validator("title")
    @classmethod
    def _one_line(cls, value: str) -> str:
        if not value.strip() or "\n" in value or "\r" in value:
            msg = f"{value!r} is not a section heading"
            raise ValueError(msg)
        return value


class Installed(Model):
    """What an install put in place, so it can be removed without the clone."""

    skills: list[str] = []
    sections: list[Section] = []

    @field_validator("skills")
    @classmethod
    def _skill_names(cls, value: list[str]) -> list[str]:
        bad = [name for name in value if not SKILL_NAME.fullmatch(name)]
        if bad:
            msg = f"{', '.join(map(repr, bad))} {'is' if len(bad) == 1 else 'are'} not a Daily-Dev skill name"
            raise ValueError(msg)
        return value


COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


class EditionRecord(Model):
    excludeSkills: list[str] | None = None
    autoMode: str | None = None  # Claude: "auto" or "add", the answer to the auto mode question
    linkSkills: bool | None = None
    ref: str | None = None  # the commit the install is at, set once it completed
    installed: Installed | None = None
    configVersion: int | None = None
    configHome: str | None = None  # the CLAUDE_CONFIG_DIR or CODEX_HOME folder the install used; absent: the default
    root: str | None = None
    skillsTracked: bool | None = None
    instructions: str | None = None
    instructionsTarget: str | None = None  # Codex User scope: "user", "project", or "both"
    instructionsFiles: list[str] | None = None  # User scope: a repository's file the additions also went to
    settingsAdded: list[str] | None = None  # shared settings install added, which uninstall may remove
    skillRules: list[str] | None = None  # Claude: the Skill(...) allow rules install added, the only ones it removes
    secretProtection: SecretProtection | None = None
    taskContinuation: Feature | None = None
    pythonShims: Feature | None = None
    permissionPresets: PermissionPresets | None = None
    mcpServers: McpServers | None = None
    pendingMerges: dict[str, Any] | None = None  # skill to its merge folder and the head it merges to

    @field_validator("configHome")
    @classmethod
    def _absolute(cls, value: str | None) -> str | None:
        if value is not None and not Path(value).is_absolute():
            msg = f"{value!r} is not an absolute path"
            raise ValueError(msg)
        return value

    @field_validator("ref")
    @classmethod
    def _commit(cls, value: str | None) -> str | None:
        if value is not None and not COMMIT.fullmatch(value):
            msg = f"{value!r} is not a full commit id"
            raise ValueError(msg)
        return value


def _instruction_files(edition: str, rec: EditionRecord | None) -> None:
    """The instruction files a record names must be ones install writes for its edition.

    ``instructions`` is one of the edition's Repository-scope choices, and each ``instructionsFiles`` entry an
    absolute path to a file of one of those names.
    """
    if rec is None:
        return
    choices = {value for value, _ in EDITIONS[edition].instruction_choices}
    if rec.instructions is not None and rec.instructions not in choices:
        msg = f"{edition}.instructions {rec.instructions!r} is not one of {', '.join(sorted(choices))}"
        raise ValueError(msg)
    names = {Path(c).name for c in choices}
    for path in rec.instructionsFiles or []:
        absolute(path)
        if Path(path).name not in names:
            msg = f"{edition}.instructionsFiles entry {path!r} is not a file named {' or '.join(sorted(names))}"
            raise ValueError(msg)


class Editions(Model):
    """The edition objects a record file holds, each checked against its edition."""

    claude: EditionRecord | None = None
    codex: EditionRecord | None = None

    @model_validator(mode="after")
    def _instructions(self) -> "Editions":
        for name in EDITIONS:
            _instruction_files(name, getattr(self, name))
        return self


class Oracle(Model):
    chatgptUrl: str | None = None
    chromeProfile: str | None = None


class Cli(Model):
    buildTree: str | None = None  # git rev-parse <commit>:cli of the commit the installed CLI was built from
    buildRef: str | None = None  # that commit


class SharedConfig(Editions):
    """``~/.daily-dev/config.json``: the shared values and the User-scope install records."""

    repoMode: Literal["clone", "fork", "source"] | None = None
    oracle: Oracle | None = None
    cli: Cli | None = None
    settings: dict[str, Any] | None = None


class ProjectRecord(Editions):
    """``~/.daily-dev/projects/<id>.json``: the Repository-scope install records of one repository."""


RecordModel = type[SharedConfig] | type[ProjectRecord]


class _Remove:
    def __repr__(self) -> str:
        return "REMOVE"


REMOVE: Any = _Remove()
"""An edit value that removes the key."""

Edit = tuple[Sequence[str], Any]


def _text(obj: object, key: str) -> str | None:
    value = obj.get(key) if isinstance(obj, dict) else None
    return value if isinstance(value, str) and value else None


def completed_ref(obj: object) -> str | None:
    """The commit a completed install is at: its ``ref``."""
    return _text(obj, "ref")


def legacy_ref(obj: object) -> str | None:
    """The commit as ``ref`` or as ``lastUpdateHead``, the key an earlier daily-dev wrote.

    Only update reads the old key, to find a record its migrations have not reached yet and to migrate it.
    """
    return completed_ref(obj) or _text(obj, "lastUpdateHead")


TOP_LEVEL_KEYS = ("lastUpdateHead", "excludeSkills", "configVersion")
"""The keys of an install recorded before the edition's keys moved into its object."""


def top_level_legacy(raw: object, edition: str) -> bool:
    """An install from before the edition's keys moved into its object, recorded only at the top level."""
    if not isinstance(raw, dict) or not EDITIONS[edition].legacy_top_level:
        return False
    return legacy_ref(raw.get(edition)) is None and legacy_ref(raw) is not None


def unmigrated(raw: object, edition: str) -> bool:
    """Whether the edition's record in ``raw`` names its commit only as ``lastUpdateHead``.

    Such a record is a complete install that an earlier daily-dev wrote: every command reports that it needs
    ``daily-dev update``, the only command that migrates it, and none reads the old key as the install's commit.
    """
    obj = raw.get(edition) if isinstance(raw, dict) else None
    if completed_ref(obj) is not None:
        return False
    return _text(obj, "lastUpdateHead") is not None or top_level_legacy(raw, edition)


CLAIM_KEYS = ("settingsAdded", "skillRules")
"""The record keys that claim shared settings as Daily-Dev's, the only ones a claim-only object keeps."""


def claim_only(obj: object) -> bool:
    """Whether an edition object is what an uninstall that kept the shared settings left: their claim only.

    It holds ``settingsAdded``, perhaps ``skillRules``, and in Repository scope ``root``, and nothing else, so it
    is no install: only uninstall finds it, to ask about those settings again. An install's record always holds
    ``excludeSkills`` from its first step on, so an interrupted install never looks like one.
    """
    return isinstance(obj, dict) and "settingsAdded" in obj and set(obj) <= {*CLAIM_KEYS, "root"}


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
