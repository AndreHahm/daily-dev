"""The settings resolver: the user copy in ``~/.daily-dev/bin`` (I15) and a repository's settings (init, I17)."""

import stat
from pathlib import Path

from daily_dev.core import gitops
from daily_dev.core.files import atomic_write
from daily_dev.core.resolver import Resolver
from daily_dev.core.result import Action, Refused
from daily_dev.ops.base import EXECUTABLE, StepFailed, Workspace

TEMPLATE = "daily-dev.gitignore"  # releases before .daily-dev/.gitignore lack it, and their resolver never reads it
FILES = ("dd-config", "config.schema.json", TEMPLATE, "SHA256SUMS")


def _files(ws: Workspace, folder: Path) -> list[str]:
    """The resolver files of ``folder``: every one of ``FILES``, the template only when the folder has it."""
    return [name for name in FILES if name != TEMPLATE or ws.exists(folder / name)]


# What init checks git ignores: the project copy and the personal layer.
IGNORED = (
    ".daily-dev/bin/dd-config",
    ".daily-dev/bin/config.schema.json",
    ".daily-dev/bin/daily-dev.gitignore",
    ".daily-dev/bin/SHA256SUMS",
    ".daily-dev/config.local.json",
)


def user_copy(ws: Workspace, clone: Path, *, add_only: bool = False) -> None:
    """The user copy from ``config/`` of ``clone`` (a source tree or the clone); ``add_only`` writes it only when a
    file of it is missing, and then every file, so the copy always matches its own SHA256SUMS."""
    folder = ws.home / ".daily-dev" / "bin"
    names = _files(ws, clone / "config")
    if add_only and all(ws.exists(folder / name) for name in names):
        return
    for name in names:
        src, dest = clone / "config" / name, folder / name
        text = src.read_text(encoding="utf-8")
        mode = EXECUTABLE if name == "dd-config" else None
        current = ws.read_text(dest)
        wrong_mode = mode is not None and dest.is_file() and not dest.stat().st_mode & stat.S_IXUSR
        if current != text or wrong_mode:
            ws.write_text(dest, text, root=None, mode=mode)
            ws.change(dest, "", Action.added if current is None else Action.changed)


def _example(resolver: Resolver) -> str:
    out = resolver.run(["example"])
    if out.code != 0:
        msg = f"dd-config example failed: {out.stderr.strip() or out.stdout.strip()}"
        raise StepFailed(msg)
    return out.stdout if out.stdout.endswith("\n") else out.stdout + "\n"


def init(ws: Workspace, root: Path, *, add_only: bool = False) -> None:
    """Prepare one repository's settings: the project copy and ``.daily-dev/config.example.json``.

    ``add_only`` puts each in place only when it is missing and leaves an existing one alone, changed or not.
    """
    tracked = gitops.tracked_resolver(root)
    if tracked:
        msg = f"git tracks a resolver in .daily-dev ({', '.join(tracked)}); daily-dev never runs or replaces one"
        raise Refused(msg)
    resolver = Resolver(root, home=ws.home)
    user, project = resolver.user_copy, root / ".daily-dev" / "bin"
    if not ws.exists(user):
        msg = f"the user copy {user} is missing; run daily-dev install first"
        raise StepFailed(msg)
    names = _files(ws, user.parent)
    present = all((project / n).is_file() for n in names)
    in_sync = (add_only and present) or all(
        (project / n).is_file() and ws.read_text(user.parent / n) == (project / n).read_text(encoding="utf-8")
        for n in names
    )
    if not in_sync:
        ws.change(project, "", Action.changed if project.exists() else Action.added)

        def sync() -> None:
            out = resolver.sync()
            if out.code != 0:
                msg = f"dd-config bin sync failed: {out.stderr.strip() or out.stdout.strip()}"
                raise StepFailed(msg)

        ws.act(sync)
    example = root / ".daily-dev" / "config.example.json"
    current = ws.read_text(example)
    if in_sync:
        if add_only and current is not None:
            return
        text = _example(resolver)
        if current != text:
            ws.write_text(example, text, root=root)
            ws.change(example, "", Action.added if current is None else Action.changed)
    elif not (add_only and current is not None):
        # The project copy appears only when the sync runs, so the example is written after it.
        # Only then is it known whether the content differs, so an unchanged example is written and reported never.
        # A dry run, and doctor's drift check, drops the action and so still lists the example as a possible change.
        ws.change(example, "", Action.added if current is None else Action.changed)
        planned = ws.changes[-1]

        def write_example() -> None:
            text = _example(resolver)
            if example.is_file() and example.read_text(encoding="utf-8") == text:
                ws.changes[:] = [c for c in ws.changes if c is not planned]
                return
            atomic_write(example, text, root=root)

        ws.act(write_example)


def ignore_problems(root: Path) -> list[str]:
    return [
        f"git does not ignore {path}, so it would show up in commits"
        for path in IGNORED
        if not gitops.is_ignored(root, path)
    ]
