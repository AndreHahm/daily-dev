"""Where the update comes from: the remote of the repo mode, its default branch, and the commit pinned for the run."""

from dataclasses import dataclass
from pathlib import Path

from daily_dev.core import gitops
from daily_dev.core.result import Refused


@dataclass(frozen=True)
class Pinned:
    """The fetched commit every later step of one run uses, never the moving remote branch."""

    remote: str
    branch: str
    head: str


def remote_for(mode: str) -> str:
    """A fork updates from the upstream repository; a clone or a source checkout from its origin."""
    return "upstream" if mode == "fork" else "origin"


def _remembered_default(clone: Path, remote: str) -> str | None:
    out = gitops.try_git(["symbolic-ref", "--short", f"refs/remotes/{remote}/HEAD"], clone)
    return out.removeprefix(f"{remote}/") if out and out.startswith(f"{remote}/") else None


def pin(clone: Path, mode: str) -> Pinned:
    """Fetch the remote's default branch and pin its commit."""
    remote = remote_for(mode)
    if gitops.try_git(["remote", "get-url", "--", remote], clone) is None:
        msg = f"{clone} has no remote named {remote}, which repo mode {mode} updates from"
        raise Refused(msg)
    branch = gitops.default_branch(clone, remote) or _remembered_default(clone, remote)
    if branch is None:
        msg = f"cannot tell the default branch of {remote}; check that {clone} can reach it"
        raise Refused(msg)
    gitops.fetch(clone, remote, f"+refs/heads/{branch}:refs/remotes/{remote}/{branch}")
    return Pinned(remote, branch, gitops.head(clone, f"refs/remotes/{remote}/{branch}"))
