"""The run state, ``~/.daily-dev/update-state.json``: the pin and plan of an update across runs.

A plan pass that stops for answers leaves it, so the next run plans against the same commit without fetching,
and refuses when what it would plan from changed. A completed run removes it.
"""

import json
import secrets
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from daily_dev.core import files
from daily_dev.core.result import Refused
from daily_dev.update.source import Pinned

VERSION = 2
READABLE = (1, 2)  # Version 1, from a daily-dev before releases, pinned the default branch's head; it has no tag


def path(home: Path) -> Path:
    return home / ".daily-dev" / "update-state.json"


@dataclass
class RunState:
    runId: str
    remote: str
    branch: str
    head: str
    planHash: str
    created: str
    completed: list[str] = field(default_factory=list)
    version: int = VERSION
    phase: str = "planned"  # "applying" once the apply pass started; a run then resumes instead of planning
    answers: dict[str, Any] = field(default_factory=dict)
    waiting: dict[str, list[str]] = field(default_factory=dict)  # per install, skills that wait for a choice
    matrix: dict[str, list[dict[str, Any]]] = field(default_factory=dict)  # per install, the entries it applies
    warnings: list[str] = field(default_factory=list)  # told by a run that handed over to a reinstalled CLI
    tag: str | None = None  # the release at head, None for a commit --to named that no release tags
    tip: str | None = None  # the default branch's head as fetched, which link-mode installs follow
    to: str | None = None  # the ref --to named, when it chose the pin
    link: str | None = None  # the commit link-mode installs move to

    @property
    def planned_before_releases(self) -> bool:
        """A Version 1 state, which pinned the default branch's head: it has no ``tip``."""
        return self.tip is None

    @property
    def pinned(self) -> Pinned:
        return Pinned(self.remote, self.branch, self.head, self.tag, self.tip, self.to, self.link)

    @classmethod
    def new(cls, pinned: Pinned, plan_hash: str) -> "RunState":
        now = datetime.now(UTC)
        run_id = f"{now:%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
        created = now.isoformat(timespec="seconds")
        out = cls(run_id, pinned.remote, pinned.branch, pinned.head, plan_hash, created)
        out.tag, out.tip, out.to, out.link = pinned.tag, pinned.tip, pinned.to, pinned.link
        return out


def load(home: Path) -> RunState | None:
    file = path(home)
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("version") not in READABLE:
            raise TypeError
        data["version"] = VERSION
        return RunState(**data)
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError) as error:
        msg = f"{file} is not a run state this daily-dev can read ({error or 'unknown version'}); run update --restart"
        raise Refused(msg) from error


def save(home: Path, state: RunState) -> None:
    files.write_json(path(home), asdict(state), root=None, home=home)


def clear(home: Path) -> None:
    path(home).unlink(missing_ok=True)  # daily-dev's own transient file, not the user's
