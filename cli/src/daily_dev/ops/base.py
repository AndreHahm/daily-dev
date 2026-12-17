"""The machinery every install step shares: a workspace that stages writes, and the context of one install.

A step reads files through the workspace and stages its writes there, so a later step sees what an earlier one
staged. A dry run reports the staged changes; a real run applies each step's writes in the order they were
staged before the next step plans. One code path serves both, and a step that claims ownership of an entry
stages the record write before the settings write it describes.
"""

import json
import os
import shutil
import stat
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tomlkit
from tomlkit.toml_document import TOMLDocument

from daily_dev.core import files, gitops, records
from daily_dev.core.answers import Answer
from daily_dev.core.editions import Scope
from daily_dev.core.result import Action, Change, Refused
from daily_dev.core.target import InstallTarget

EXECUTABLE = 0o755


def _abs(path: Path | str) -> Path:
    """The absolute, normalized path, without resolving symlinks."""
    return Path(os.path.normpath(Path(path).absolute()))


class StepFailed(RuntimeError):
    """A step could not finish; the changes applied before it stay, and a rerun resumes."""


@dataclass
class Workspace:
    home: Path
    dry_run: bool = False
    changes: list[Change] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    _text: dict[Path, str | None] = field(default_factory=dict)
    _queue: list[Callable[[], None]] = field(default_factory=list)

    # Reading

    def read_text(self, path: Path) -> str | None:
        path = _abs(path)
        if path in self._text:
            return self._text[path]
        try:
            return path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    def exists(self, path: Path) -> bool:
        path = _abs(path)
        return self._text[path] is not None if path in self._text else path.exists()

    def removed(self, path: Path) -> bool:
        """Whether a removal of ``path`` is staged, as a dry run keeps it without applying it."""
        path = _abs(path)
        return path in self._text and self._text[path] is None

    def read_json(self, path: Path) -> dict[str, Any] | None:
        text = self.read_text(path)
        if text is None:
            return None
        data = json.loads(text)
        if not isinstance(data, dict):
            msg = f"{path} does not hold a JSON object"
            raise ValueError(msg)  # noqa: TRY004 - a bad file, like a JSONDecodeError
        return data

    def read_toml(self, path: Path) -> TOMLDocument:
        text = self.read_text(path)
        return tomlkit.document() if text is None else tomlkit.parse(text)

    # Staging

    def write_text(self, path: Path, text: str, *, root: Path | None, mode: int | None = None) -> None:
        path = _abs(path)
        files.write_target(path, root, self.home)  # refuse a link at planning time, before any write
        self._text[path] = text
        home = self.home

        def write() -> None:
            files.atomic_write(path, text, root=root, home=home)
            if mode is not None:
                path.chmod(mode)

        self._queue.append(write)

    def write_json(self, path: Path, data: Any, *, root: Path | None) -> None:
        self.write_text(path, files.dump_json(data), root=root)

    def write_toml(self, path: Path, doc: TOMLDocument, *, root: Path | None) -> None:
        self.write_text(path, tomlkit.dumps(doc), root=root)

    def save_json(self, path: Path, data: dict[str, Any], *, root: Path | None, empty: Any = None) -> None:
        """Write ``data``, or move the file to the trash when removals left it empty (``{}`` or ``empty``)."""
        if data in ({}, empty) and not path.is_symlink():
            if self.exists(path):
                self.remove(path, root=root)
        else:
            self.write_json(path, data, root=root)  # through a link, the file it points to is the one emptied

    def save_toml(self, path: Path, doc: TOMLDocument, *, root: Path | None) -> None:
        """Write ``doc``, or move the file to the trash when removals left it without a key or comment.

        A removed last table leaves the blank line that came before its header; it goes too.
        """
        text = tomlkit.dumps(doc).rstrip("\n")
        if text.strip() or path.is_symlink():
            self.write_text(path, text + "\n" if text else "", root=root)
        elif self.exists(path):
            self.remove(path, root=root)

    def remove(self, path: Path, *, root: Path | None = None) -> None:
        """Move a file or folder to the trash, never deleting it.

        Under a repository root, a linked folder between the path and the root is refused, since the trash would
        move a file outside the repository; the path itself may be a link, which the trash moves as a link.
        """
        path = _abs(path)
        if root is not None:
            files.write_target(path.parent / ".probe", root, self.home)
        self._text[path] = None
        home = self.home

        def remove() -> None:
            files.trash(path, home=home)

        self._queue.append(remove)

    def act(self, run: Callable[[], None]) -> None:
        """Stage an action that is not a file write daily-dev makes itself, such as a command it runs."""
        self._queue.append(run)

    def change(self, file: Path | str, key: str, action: Action, value: Any = None) -> None:
        self.changes.append(Change(str(file), key, action, value))

    def record(self, path: Path, edits: Sequence[records.Edit]) -> list[Change]:
        """Stage edits to an install record; records live outside every repository."""
        raw = self.read_json(path) or {}
        found = records.apply_edits(path, raw, edits)
        if found:
            self.write_json(path, raw, root=None)
            self.changes.extend(found)
        return found

    # Applying

    def apply(self) -> None:
        """Run what is staged, in order. A dry run drops it, keeping the overlay so later steps see it."""
        queue, self._queue = self._queue, []
        if self.dry_run:
            return
        self._text.clear()
        for run in queue:
            run()


def commit_list(ws: Workspace, roots: set[Path]) -> list[str]:
    """Changed files inside a repository that git does not ignore: the user commits them."""
    out = set()
    for change in ws.changes:
        path = Path(change.file)
        for root in roots:
            if not path.is_relative_to(root) or path == root or path.relative_to(root).parts[0] == ".git":
                continue
            if not gitops.is_ignored(root, str(path.relative_to(root))):
                out.add(str(path))
    return sorted(out)


def copy_tree(ws: Workspace, source: Path, dest: Path, *, root: Path | None) -> bool:
    """Stage copying ``source`` over ``dest`` as ``cp -R`` does (files the copy lacks stay); return whether it changes.

    A symlink anywhere the copy would write, from ``dest`` down, is refused: the copy would write into its target.
    """
    differs = not dest.is_dir() or _differs(source, dest)
    if differs:
        _no_links(source, dest, root, ws.home)

        def copy() -> None:
            _no_links(source, dest, root, ws.home)
            shutil.copytree(source, dest, symlinks=True, dirs_exist_ok=True)

        ws.act(copy)
    return differs


def _no_links(source: Path, dest: Path, root: Path | None, home: Path) -> None:
    if root is not None:
        files.write_target(dest / ".probe", root, home)  # the folders from dest up to the root
    for folder, _, names in os.walk(source):
        rel = Path(folder).relative_to(source)
        for name in ["", *names]:
            target = dest / rel / name if name else dest / rel
            if target.is_symlink() and not (source / rel / name).is_symlink():
                msg = f"{target} is a symbolic link, so daily-dev does not copy the skill through it"
                raise Refused(msg)


def _differs(source: Path, dest: Path) -> bool:
    """Whether copying ``source`` over ``dest`` would change a file (extra files in ``dest`` do not count)."""
    for folder, _, names in os.walk(source):
        rel = Path(folder).relative_to(source)
        for name in names:
            a, b = Path(folder) / name, dest / rel / name
            if a.is_symlink() or b.is_symlink():
                if not (a.is_symlink() and b.is_symlink() and a.readlink() == b.readlink()):
                    return True
            elif not b.is_file() or a.read_bytes() != b.read_bytes() or _mode(a) != _mode(b):
                return True
    return False


def _mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode) & 0o111


@dataclass
class Context:
    """One edition's install: its target, the clone, the answers, and the workspace.

    Files to install come from the source root, a source tree of one commit or by default the clone's working
    tree; git calls always use the clone. ``ref`` is the commit that source is, which install records. With
    ``add_only``, a step adds only the parts that are missing and leaves a part that exists alone, changed or not;
    ``reconfigure`` lets an add-only run take answers that differ from the record.
    """

    ws: Workspace
    target: InstallTarget
    clone: Path
    answers: dict[str, Answer]
    repo_mode: str
    # The question ids' prefix: the edition, or for one of several installs in a run, the install's own.
    qid_prefix: str | None = None
    source_root: Path | None = None
    ref: str | None = None
    add_only: bool = False
    reconfigure: bool = False

    @property
    def prefix(self) -> str:
        return self.qid_prefix or self.edition.name

    @property
    def edition(self) -> Any:
        return self.target.edition

    @property
    def home(self) -> Path:
        return self.target.home

    @property
    def shared_config(self) -> Path:
        return self.home / ".daily-dev" / "config.json"

    @property
    def repository(self) -> bool:
        return self.target.scope is Scope.repository

    def answer(self, qid: str) -> Answer | None:
        """The answer to this install's question ``qid`` (``<prefix>.<qid>``)."""
        return self.answers.get(f"{self.prefix}.{qid}")

    def root_for(self, path: Path) -> Path | None:
        """The repository root a write to ``path`` stays inside, or None for a file outside the repository."""
        root = self.target.root
        if root is None:
            return None
        return root if _abs(path).is_relative_to(root) else None

    @property
    def source_base(self) -> Path:
        """The source root: a source tree of one commit, or the clone's working tree."""
        return self.source_root or self.clone

    def source(self, *parts: str) -> Path:
        """A path in this edition's folder of the source root."""
        return self.source_base / self.edition.source / Path(*parts)

    def edit(self, key: Sequence[str], value: Any) -> records.Edit:
        """A record edit of a key in this edition's object."""
        return ((self.edition.name, *key), value)

    def added_settings(self) -> list[str] | None:
        """The shared settings install recorded as added, or None for an install from before it recorded them."""
        obj = (self.ws.read_json(self.target.record) or {}).get(self.edition.name)
        value = obj.get("settingsAdded") if isinstance(obj, dict) else None
        return [v for v in value if isinstance(v, str)] if isinstance(value, list) else None

    def claim_settings(self, keys: Sequence[str]) -> None:
        """Record shared settings as added by Daily-Dev, before the write that adds them."""
        have = self.added_settings() or []
        if not set(keys) <= set(have):
            self.ws.record(self.target.record, [self.edit(("settingsAdded",), sorted({*have, *keys}))])

    def owns_setting(self, key: str) -> bool:
        """Whether uninstall may remove a shared setting: recorded as added, or any match for an older install."""
        added = self.added_settings()
        return added is None or key in added
