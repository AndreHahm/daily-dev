"""The clone's remotes: what each repo mode expects, and the git facts ``upstream`` and ``contribute`` read.

A clone or a source checkout has ``origin`` at the upstream repository; a fork has its own ``origin`` and the
upstream repository as ``upstream``. Nothing here fetches unless its name says so.
"""

import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from daily_dev.core import gitops
from daily_dev.core.result import Refused, Report
from daily_dev.update.source import remote_for

MODES = ("clone", "fork", "source")


def names(clone: Path) -> list[str]:
    out = gitops.try_git(["remote"], clone)
    return out.splitlines() if out else []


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


def require_clean(clone: Path, what: str) -> None:
    """Refuse ``what`` while the clone has local changes or commits that are on no remote."""
    dirty = gitops.status(clone)
    if dirty:
        listed = ", ".join(line[3:] for line in dirty[:5])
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


def refusing_git(operation: Callable[[], Report]) -> Callable[[], Report]:
    """A git failure the operation did not handle ends it as a refusal (exit 3) with git's message."""

    def run() -> Report:
        try:
            return operation()
        except gitops.GitError as error:
            msg = f"git failed: {error}"
            raise Refused(msg) from error

    return run
