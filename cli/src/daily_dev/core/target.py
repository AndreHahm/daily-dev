"""Install targets: every path one install writes, for each edition and scope."""

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from daily_dev.core import gitops
from daily_dev.core.editions import EDITIONS, REPOSITORY_HOOK_TAIL, Edition, Scope
from daily_dev.core.files import read_json
from daily_dev.core.records import claim_only, completed_ref, unmigrated
from daily_dev.core.result import Refused


class NotARepository(Refused):
    code = "not-a-repository"


def daily_dev_home(home: Path) -> Path:
    return home / ".daily-dev"


def record_id(root: str) -> str:
    """The record name for a root: ASCII letters and digits kept, every other UTF-8 byte made ``-``.

    This is what ``printf %s "$root" | tr -c 'A-Za-z0-9' '-'`` gives with GNU tr, which works on bytes.
    """
    return "".join(chr(b) if chr(b).isascii() and chr(b).isalnum() else "-" for b in os.fsencode(root))


def _roots(path: Path) -> set[str]:
    try:
        raw = read_json(path) or {}
    except ValueError:
        return set()
    return {obj["root"] for obj in raw.values() if isinstance(obj, dict) and isinstance(obj.get("root"), str)}


@dataclass(frozen=True)
class RecordLookup:
    path: Path
    exists: bool
    collision: Path | None = None  # a record under the plain name that belongs to another root


def find_record(home: Path, root: Path) -> RecordLookup:
    """The record of ``root``, matched by its ``root`` field; the file name is only a hint."""
    projects = daily_dev_home(home) / "projects"
    hint = projects / f"{record_id(str(root))}.json"
    hint_roots = _roots(hint)
    # A record with no root yet is one a setup started and has not finished; like the shell, take it.
    if str(root) in hint_roots or (hint.exists() and not hint_roots):
        return RecordLookup(hint, exists=True)
    for path in sorted(projects.glob("*.json")):
        if path != hint and str(root) in _roots(path):
            return RecordLookup(path, exists=True)
    if hint_roots:
        digest = hashlib.sha256(os.fsencode(os.path.realpath(root))).hexdigest()[:8]
        return RecordLookup(hint.with_name(f"{hint.stem}-{digest}.json"), exists=False, collision=hint)
    return RecordLookup(hint, exists=False)


@dataclass(frozen=True)
class InstallTarget:
    edition: Edition
    scope: Scope
    home: Path
    record: Path
    root: Path | None = None
    instructions_name: str | None = None
    collision: Path | None = None

    @property
    def base(self) -> Path:
        """The folder the edition's paths are relative to."""
        return self.root if self.root is not None else self.home

    @property
    def skills(self) -> Path:
        return self.base / self.edition.skills

    def settings(self, kind: str) -> Path:
        file = self.edition.settings[kind]
        return self.base / (file.repository if self.scope is Scope.repository else file.user)

    @property
    def hooks(self) -> Path:
        if self.scope is Scope.repository:
            return self.base / self.edition.repository_hooks
        return self.home / self.edition.user_hooks

    @property
    def hook_prefix(self) -> str:
        return self.edition.repository_hook_command if self.scope is Scope.repository else str(self.hooks)

    @property
    def hook_tail(self) -> str:
        return REPOSITORY_HOOK_TAIL if self.scope is Scope.repository else ""

    def hook_command(self, script: str) -> str:
        return f"{self.hook_prefix}/{script}{self.hook_tail}"

    @property
    def instructions(self) -> Path:
        if self.scope is Scope.user:
            return self.home / self.edition.user_instructions
        name = self.instructions_name or self.edition.repository_instructions
        if name.startswith("~/"):
            return self.home / name[2:]
        return Path(name) if name.startswith("/") else self.base / name

    @property
    def label(self) -> str:
        """The install's name in messages, such as "Claude Code, User scope"."""
        where = "User scope" if self.root is None else f"Repository scope in {self.root}"
        return f"{self.edition.title}, {where}"

    @property
    def exclude(self) -> Path | None:
        """The repository's exclude file, shared by all its worktrees."""
        return gitops.exclude_file(self.root) if self.root is not None else None

    def to_json(self) -> dict[str, Any]:
        return {
            "edition": self.edition.name,
            "scope": str(self.scope),
            "root": str(self.root) if self.root else None,
            "record": str(self.record),
            "skills": str(self.skills),
            "settings": {kind: str(self.settings(kind)) for kind in self.edition.settings},
            "hooks": str(self.hooks),
            "hookCommand": self.hook_command("<script>"),
            "instructions": str(self.instructions),
        }


def _instructions(record: Path, edition: Edition) -> str | None:
    try:
        obj = (read_json(record) or {}).get(edition.name)
    except ValueError:
        return None
    value = obj.get("instructions") if isinstance(obj, dict) else None
    return value if isinstance(value, str) else None


def resolve(edition: Edition, scope: Scope, root: Path | None = None, *, home: Path | None = None) -> InstallTarget:
    """The target of one install; Repository scope resolves ``root`` (default: the working directory) with git."""
    home = home or Path.home()
    if scope is Scope.user:
        return InstallTarget(edition, scope, home, daily_dev_home(home) / "config.json")
    start = root or Path.cwd()
    top = gitops.toplevel(start)
    if top is None:
        msg = f"not a git repository: {start}; Repository scope needs one (git init first)"
        raise NotARepository(msg)
    lookup = find_record(home, top)
    return InstallTarget(
        edition, scope, home, lookup.path, top, _instructions(lookup.path, edition), collision=lookup.collision
    )


def installs(home: Path | None = None, *, partial: bool = False, claims: bool = False) -> list[InstallTarget]:
    """Every install from the records, without asking git: the User installs first, then each repository's.

    A User install counts once it is complete (it records its ``ref``), or when an earlier daily-dev wrote its
    record (see ``records.unmigrated``), which then needs ``daily-dev update``; with ``partial``, so does one an
    interrupted install left behind, which uninstall still removes. The claim an uninstall kept on shared settings
    it left in place (``records.claim_only``) is no install and counts only with ``claims``, for uninstall.
    """
    home = home or Path.home()
    found = []
    config = daily_dev_home(home) / "config.json"
    shared = _safe_read(config)
    for edition in EDITIONS.values():
        obj = shared.get(edition.name)
        claim = claim_only(obj)
        done = isinstance(obj, dict) and (completed_ref(obj) or (partial and obj and not claim) or (claims and claim))
        if done or unmigrated(shared, edition.name):  # an old record may have its keys at the top level only
            found.append(InstallTarget(edition, Scope.user, home, config))
    for path in sorted((daily_dev_home(home) / "projects").glob("*.json")):
        raw = _safe_read(path)
        for edition in EDITIONS.values():
            obj = raw.get(edition.name)
            if isinstance(obj, dict) and isinstance(obj.get("root"), str) and (claims or not claim_only(obj)):
                name = obj.get("instructions")
                found.append(
                    InstallTarget(
                        edition,
                        Scope.repository,
                        home,
                        path,
                        Path(obj["root"]),
                        name if isinstance(name, str) else None,
                    )
                )
    return found


def _safe_read(path: Path) -> dict[str, Any]:
    try:
        return read_json(path) or {}
    except ValueError:
        return {}


def active(edition: Edition, directory: Path | None = None, *, home: Path | None = None) -> InstallTarget | None:
    """The install that applies in ``directory``: its repository's (or its main checkout's), else the User one."""
    home = home or Path.home()
    every = [t for t in installs(home) if t.edition == edition]
    top = gitops.toplevel(directory or Path.cwd())
    if top is not None:
        candidates = {top, gitops.main_checkout(top)}
        for install in every:
            if install.scope is Scope.repository and install.root in candidates:
                return install
    return next((t for t in every if t.scope is Scope.user), None)


def scope_conflicts(edition: Edition, scope: Scope, skill_names: set[str], *, home: Path | None = None) -> list[str]:
    """Installs in the other scope; one edition has one scope, since a User skill shadows a project skill."""
    home = home or Path.home()
    if scope is Scope.repository:
        shared = _safe_read(daily_dev_home(home) / "config.json")
        if completed_ref(shared.get(edition.name)) or unmigrated(shared, edition.name):
            return [f"a User-scope {edition.title} install is recorded in ~/.daily-dev/config.json"]
        folder = home / edition.skills
        found = sorted(n for n in skill_names if (folder / n).is_dir())
        if found:
            return [f"{folder} holds Daily-Dev skills ({', '.join(found[:3])}{', ...' if len(found) > 3 else ''})"]
        return []
    return [
        f"a Repository-scope {edition.title} install for {obj.get('root', path.name)} ({path})"
        for path in sorted((daily_dev_home(home) / "projects").glob("*.json"))
        if isinstance(obj := _safe_read(path).get(edition.name), dict) and not claim_only(obj)
    ]
