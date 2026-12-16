"""The settings resolver, ``config/dd-config``, run as a subprocess and never imported.

Inside a repository daily-dev runs the project copy in ``.daily-dev/bin`` (refusing one git tracks) and
restores a missing one with the user copy's ``bin sync``. Outside a repository it reads the user layer with the
user copy: daily-dev does not run in a skill's sandbox, so the skill rule that the user copy only restores does
not bind it. Every call runs in the target's root (or the home folder), never the working directory.
"""

import json
import os
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from daily_dev.core import gitops
from daily_dev.core.result import Refused

FAIL_CLOSED = {"artifactRoot"}


class ResolverError(RuntimeError):
    """The resolver failed (exit 2), or a fail-closed key could not be resolved."""


class ResolverMissing(ResolverError):
    pass


@dataclass(frozen=True)
class ResolverRun:
    code: int
    stdout: str
    stderr: str

    @property
    def data(self) -> Any:
        try:
            return json.loads(self.stdout)
        except json.JSONDecodeError:
            return None


@dataclass(frozen=True)
class Values:
    """Resolved values; ``unknown`` is set when the copy does not know a key (exit 1) and defaults apply."""

    values: dict[str, Any]
    warnings: list[str]
    unknown: str | None = None


class Resolver:
    def __init__(
        self, root: Path | None, *, home: Path | None = None, executable: Path | None = None, cwd: Path | None = None
    ) -> None:
        """``executable`` and ``cwd`` pin the copy and folder to run in, for a dry run's preview of a copy not yet
        installed; otherwise the rules above choose them."""
        self.root = root
        self.home = home or Path.home()
        self.pinned = executable
        self.cwd = cwd

    @property
    def user_copy(self) -> Path:
        return self.home / ".daily-dev" / "bin" / "dd-config"

    def _executable(self) -> Path:
        if self.pinned is not None:
            return self.pinned
        if self.root is None:
            if not self.user_copy.is_file():
                msg = f"the settings resolver is not installed at {self.user_copy}"
                raise ResolverMissing(msg)
            return self.user_copy
        tracked = gitops.tracked_resolver(self.root)
        if tracked:
            msg = f"git tracks a resolver in .daily-dev ({', '.join(tracked)}); daily-dev never runs one git tracks"
            raise Refused(msg)
        project = self.root / ".daily-dev" / "bin" / "dd-config"
        if not project.is_file():
            if not self.user_copy.is_file():
                msg = f"neither {project} nor the user copy {self.user_copy} exists"
                raise ResolverMissing(msg)
            restored = self._call(self.user_copy, ["bin", "sync"])
            if restored.code != 0 or not project.is_file():
                msg = f"dd-config bin sync could not restore {project}: {restored.stderr.strip() or restored.stdout}"
                raise ResolverMissing(msg)
        return project

    def _call(self, executable: Path, args: Sequence[str]) -> ResolverRun:
        cwd = self.cwd or (self.root if self.root is not None else self.home)
        env = None
        if self.root is None and self.cwd is None:
            # Outside a repository the copy runs in the home folder, which can itself be a repository (dotfiles);
            # a GIT_DIR under the resolver file itself can never be a directory, so git finds no repository and
            # only the user layer is read or written.
            env = {**os.environ, "GIT_DIR": str(executable / "no-repository")}
        result = subprocess.run(  # noqa: S603 - a resolver path daily-dev checked, list arguments
            [str(executable), *args], cwd=cwd, env=env, capture_output=True, text=True, check=False
        )
        return ResolverRun(result.returncode, result.stdout, result.stderr)

    def sync(self) -> ResolverRun:
        """Restore the project copy from the user copy, which ``bin sync`` checks against its SHA256SUMS."""
        return self._call(self.user_copy, ["bin", "sync"])

    def run(self, args: Sequence[str]) -> ResolverRun:
        """Run the resolver and return its exit code and output unchanged, for ``config`` to pass through."""
        return self._call(self._executable(), args)

    def get(self, keys: Sequence[str], defaults: dict[str, Any]) -> Values:
        """Resolve ``keys``; exit 1 falls back to ``defaults``, exit 2 raises, and a fail-closed key never defaults."""
        closed = FAIL_CLOSED.intersection(keys)
        try:
            out = self.run(["get", *keys])
        except ResolverMissing:
            if closed:
                raise
            return Values(dict(defaults), [], unknown="the settings resolver is not installed")
        if out.code == 0 and isinstance(out.data, dict):
            settings = out.data.get("settings", {})
            values = {key: settings.get(key, {}).get("value", defaults.get(key)) for key in keys}
            return Values(values, list(out.data.get("warnings", [])))
        if closed:
            msg = f"cannot resolve {', '.join(sorted(closed))}: {out.stderr.strip() or out.stdout.strip()}"
            raise ResolverError(msg)
        if out.code == 1:
            hint = "the project copy needs ~/.daily-dev/bin/dd-config bin sync, or Daily-Dev needs updating"
            return Values(dict(defaults), [], unknown=f"{out.stderr.strip()} ({hint})")
        errors = out.data.get("errors") if isinstance(out.data, dict) else None
        msg = "; ".join(errors) if errors else (out.stderr.strip() or f"dd-config exited {out.code}")
        raise ResolverError(msg)
