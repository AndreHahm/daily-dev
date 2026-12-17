"""The clone's remotes: what each repo mode expects, and the git facts ``repo`` and ``contribute`` read.

A clone or a source checkout has ``origin`` at the upstream repository; a fork has its own ``origin`` and the
upstream repository as ``upstream``. Nothing here fetches unless its name says so.
"""

import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from daily_dev.core import files, gitops
from daily_dev.core.result import Action, Refused, Report
from daily_dev.ops import clone as clone_ops
from daily_dev.ops.base import Workspace
from daily_dev.update.source import remote_for

MODES = ("clone", "fork", "source")


def require_clone(home: Path) -> Path:
    """The clone, ``~/.daily-dev/repo``; refuses when it does not exist."""
    repo = clone_ops.path(home)
    if not clone_ops.check(home):
        msg = f"{repo} does not exist; run daily-dev install first"
        raise Refused(msg)
    return repo


def recorded_mode(home: Path) -> str:
    """``repoMode`` from ``~/.daily-dev/config.json``, ``clone`` when it is missing or unknown."""
    try:
        value = (files.read_json(home / ".daily-dev" / "config.json") or {}).get("repoMode")
    except ValueError as error:
        msg = f"~/.daily-dev/config.json does not parse: {error}"
        raise Refused(msg) from error
    return value if isinstance(value, str) and value in MODES else "clone"


def names(clone: Path) -> list[str]:
    out = gitops.try_git(["remote"], clone)
    return out.splitlines() if out else []


def fork_remotes(clone: Path) -> bool:
    """Whether the clone has a fork's remotes: ``origin`` to push to and ``upstream`` to update from."""
    return {"origin", "upstream"} <= set(names(clone))


def mode_mismatch(clone: Path, recorded: str | None) -> str | None:
    """Why the recorded repo mode disagrees with the clone's remotes, or None when it agrees or none is recorded.

    A fork has ``origin`` and ``upstream``; a clone or a source checkout has no ``upstream``, so the remotes cannot
    tell those two apart and either agrees with them.
    """
    if recorded is None:
        return None
    fork = fork_remotes(clone)
    if recorded in MODES and (recorded == "fork") == fork:
        return None
    have = (
        "a fork's remotes, origin and upstream" if fork else "no upstream remote, as a clone or a source checkout has"
    )
    fix = "fork" if fork else "clone (or source, if you push to the Daily-Dev repository itself)"
    return (
        f"repoMode is {recorded}, but {clone} has {have}; run daily-dev repo mode {fix} to record the mode "
        "the remotes have"
    )


def url(clone: Path, remote: str) -> str | None:
    """The URL as configured; ``get-url`` would apply a ``url.insteadOf`` rewrite, which a switch must keep."""
    return gitops.try_git(["config", "--get", f"remote.{remote}.url"], clone)


def urls(clone: Path) -> dict[str, str]:
    return {name: u for name in names(clone) if (u := url(clone, name)) is not None}


def upstream_remote(mode: str) -> str:
    """The remote that holds the upstream repository: ``upstream`` for a fork, ``origin`` otherwise."""
    return remote_for(mode)


def remembered_branch(clone: Path, remote: str) -> str | None:
    """The remote's default branch as the last fetch left it, without asking the network."""
    out = gitops.try_git(["symbolic-ref", "--short", f"refs/remotes/{remote}/HEAD"], clone)
    return out.removeprefix(f"{remote}/") if out and out.startswith(f"{remote}/") else None


def default_branch(clone: Path, remote: str) -> str | None:
    """The remote's default branch: asked of the remote, else as the last fetch remembered it."""
    return gitops.default_branch(clone, remote) or remembered_branch(clone, remote)


@dataclass(frozen=True)
class Distance:
    ahead: int
    behind: int


def distance(clone: Path, ref: str) -> Distance | None:
    """How far HEAD is ahead of and behind ``ref``, or None when ``ref`` is unknown."""
    if not gitops.has_commit(clone, ref):
        return None
    out = gitops.try_git(["rev-list", "--left-right", "--count", f"HEAD...{ref}"], clone)
    if not out:
        return None
    ahead, behind = (int(n) for n in out.split())
    return Distance(ahead, behind)


def unpushed(clone: Path) -> int:
    """Commits on HEAD that no remote-tracking branch holds."""
    out = gitops.try_git(["rev-list", "--count", "HEAD", "--not", "--remotes"], clone)
    return int(out) if out and out.isdigit() else 0


def current_branch(clone: Path) -> str | None:
    return gitops.try_git(["symbolic-ref", "--short", "-q", "HEAD"], clone)


def _changes(clone: Path) -> list[list[str]]:
    """Each local change's paths, unquoted: one, or for a rename or copy the new path and then the old one."""
    items = gitops.git(["status", "--porcelain", "-z", "--untracked-files=normal"], clone).split("\0")
    out: list[list[str]] = []
    i = 0
    while i < len(items):
        entry = items[i]
        i += 1
        if len(entry) < 4:
            continue
        paths = [entry[3:]]
        if "R" in entry[:2] or "C" in entry[:2]:
            paths.append(items[i] if i < len(items) else "")
            i += 1
        out.append(paths)
    return out


def _under(path: str, folders: Sequence[str]) -> bool:
    path = path.rstrip("/")
    return any(path == folder or path.startswith(f"{folder}/") for folder in folders)


def require_clean(clone: Path, what: str, keep: Sequence[str] = ()) -> None:
    """Refuse ``what`` while the clone has local changes or commits that are on no remote.

    A change under the folders in ``keep``, which the caller commits next, does not count; a rename or copy counts
    unless both of its paths are under them.
    """
    dirty = [paths for paths in _changes(clone) if not (keep and all(_under(p, keep) for p in paths))]
    if dirty:
        listed = ", ".join(" -> ".join(reversed(paths)) for paths in dirty[:5])
        msg = f"{clone} has local changes ({listed}); commit or stash them before {what}"
        raise Refused(msg)
    count = unpushed(clone)
    if count:
        msg = f"{clone} has {count} commit{'s' if count != 1 else ''} on no remote; push or drop them before {what}"
        raise Refused(msg)


def reachable(clone: Path, remote_url: str) -> bool:
    """Whether ``git ls-remote`` reaches ``remote_url`` (the network, but nothing is fetched)."""
    # Without --exit-code: a new, empty fork has no heads yet and is reachable all the same.
    return gitops.try_git(["ls-remote", "--heads", "--", remote_url], clone) is not None


def gh_user() -> str | None:
    """The GitHub user ``gh`` is signed in as, or None."""
    if shutil.which("gh") is None:
        return None
    result = subprocess.run(
        ["gh", "api", "user", "--jq", ".login"],  # noqa: S607 - gh from PATH
        capture_output=True,
        text=True,
        check=False,
    )
    login = result.stdout.strip()
    return login if result.returncode == 0 and login else None


def gh_repo(remote_url: str, field: str, jq: str) -> str | None:
    """One field of the GitHub repository at ``remote_url``, from ``gh repo view``."""
    if shutil.which("gh") is None:
        return None
    result = subprocess.run(  # noqa: S603 - list arguments
        ["gh", "repo", "view", remote_url, "--json", field, "--jq", jq],  # noqa: S607 - gh from PATH
        capture_output=True,
        text=True,
        check=False,
    )
    value = result.stdout.strip()
    return value if result.returncode == 0 and value else None


def gh_pr_create(repo: Path, upstream_repo: str, base: str, head: str, title: str, body: str) -> str:
    """Open the pull request with ``gh pr create``; returns its URL."""
    if shutil.which("gh") is None:
        msg = "gh is missing; install it from https://cli.github.com/ and sign in with gh auth login"
        raise Refused(msg)
    args = [
        "pr",
        "create",
        "--repo",
        upstream_repo,
        "--base",
        base,
        "--head",
        head,
        "--title",
        title,
        "--body-file",
        "-",
    ]
    result = subprocess.run(  # noqa: S603 - list arguments
        ["gh", *args],  # noqa: S607 - gh from PATH
        cwd=repo,
        input=body,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        msg = f"gh pr create failed: {result.stderr.strip() or result.stdout.strip()}"
        raise Refused(msg)
    return result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""


def rewrite(ws: Workspace, repo: Path, old: str, new: str, fork: str | None) -> dict[str, Any]:
    """Stage the remote changes of one switch; returns the remotes before and after."""
    before = urls(repo)
    after = dict(before)
    # Each git command with the one that undoes it, so a failure partway leaves the remotes as they were.
    commands: list[tuple[list[str], list[str]]] = []
    if new == "fork" and old != "fork":
        upstream_url = before.get("origin")
        if upstream_url is None:
            msg = f"{repo} has no origin remote to keep as upstream"
            raise Refused(msg)
        if "upstream" in before:
            msg = f"{repo} already has a remote named upstream; remove or rename it first"
            raise Refused(msg)
        commands += [
            (["remote", "rename", "origin", "upstream"], ["remote", "rename", "upstream", "origin"]),
            (["remote", "add", "origin", str(fork)], ["remote", "remove", "origin"]),
        ]
        after = {**{k: v for k, v in before.items() if k != "origin"}, "upstream": upstream_url, "origin": str(fork)}
    elif old == "fork" and new != "fork":
        upstream_url = before.get("upstream")
        if upstream_url is None:
            msg = f"{repo} has no upstream remote, so it cannot tell which repository the fork came from"
            raise Refused(msg)
        # Renaming keeps upstream's remote-tracking refs and the branches' tracking, so the clone stays usable.
        fork_url = before.get("origin")
        undo_remove = ["remote", "add", "origin", fork_url] if fork_url else ["remote", "-v"]
        commands += [
            (["remote", "remove", "origin"], undo_remove),
            (["remote", "rename", "upstream", "origin"], ["remote", "rename", "origin", "upstream"]),
        ]
        after = {k: v for k, v in before.items() if k != "upstream"}
        after["origin"] = upstream_url
    for args, _ in commands:
        ws.change(repo, "remote " + " ".join(args[1:]), Action.changed)

    def rewrite() -> None:
        done: list[list[str]] = []
        for args, undo in commands:
            try:
                gitops.git(args, repo)
            except gitops.GitError as error:
                for back in reversed(done):
                    gitops.try_git(back, repo)
                msg = f"git {' '.join(args)} failed: {error}; the remotes are as they were, and nothing else changed"
                raise Refused(msg) from error
            done.append(undo)

    if commands:
        ws.act(rewrite)
    return {"before": before, "after": after}


def refusing_git(operation: Callable[[], Report]) -> Callable[[], Report]:
    """A git failure the operation did not handle ends it as a refusal (exit 3) with git's message."""

    def run() -> Report:
        try:
            return operation()
        except gitops.GitError as error:
            msg = f"git failed: {error}"
            raise Refused(msg) from error

    return run
