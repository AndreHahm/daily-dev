"""Where the update comes from: the remote of the repo mode, its default branch, its releases, and the pin.

The default branch is the trust branch: a tag counts as a release only when its commit is on it. The pin is the
commit every install of one run moves to, a release or the commit ``--to`` names, never the moving branch.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from daily_dev.core import gitops, releases
from daily_dev.core.releases import remote_for
from daily_dev.core.result import Refused

TO = "refs/daily-dev/to"
SHA = re.compile(r"[0-9a-f]{40}")


@dataclass(frozen=True)
class Pinned:
    """The fetched commit every later step of one run uses, never the moving remote branch.

    ``tag`` is the release at ``head``, or None for a commit no release tags. ``tip`` is the default branch's head
    as fetched. ``to`` is the ref ``--to`` named, when it chose the pin. ``link`` is the commit link-mode installs
    move to, the clone's HEAD once it is fast-forwarded to ``tip``; None when the clone cannot follow.
    """

    remote: str
    branch: str
    head: str
    tag: str | None = None
    tip: str | None = None
    to: str | None = None
    link: str | None = None

    @property
    def branch_head(self) -> str:
        return self.tip or self.head


@dataclass(frozen=True)
class Fetched:
    """The remote, its default branch and that branch's head, and the trusted releases, oldest first."""

    remote: str
    branch: str
    tip: str
    releases: list[releases.Release]
    warnings: list[str]


def _remembered_default(clone: Path, remote: str) -> str | None:
    out = gitops.try_git(["symbolic-ref", "--short", f"refs/remotes/{remote}/HEAD"], clone)
    return out.removeprefix(f"{remote}/") if out and out.startswith(f"{remote}/") else None


def _unreachable(clone: Path, remote: str, error: gitops.GitError, command: str) -> Refused:
    return Refused(
        f"could not fetch from {remote} ({error}); check that {clone} can reach it, then run {command} again"
    )


def fetch(clone: Path, mode: str, command: str = "update") -> Fetched:
    """Fetch the remote's default branch and its ``v*`` tags; refuse, writing nothing else, when it is out of reach."""
    remote = remote_for(mode)
    if gitops.try_git(["remote", "get-url", "--", remote], clone) is None:
        msg = f"{clone} has no remote named {remote}, which repo mode {mode} updates from"
        raise Refused(msg)
    branch = gitops.default_branch(clone, remote) or _remembered_default(clone, remote)
    if branch is None:
        msg = f"cannot tell the default branch of {remote}; check that {clone} can reach it"
        raise Refused(msg)
    try:
        gitops.fetch(clone, remote, f"+refs/heads/{branch}:refs/remotes/{remote}/{branch}")
        warnings = releases.fetch(clone, remote)
    except gitops.GitError as error:
        raise _unreachable(clone, remote, error, command) from error
    tip = gitops.head(clone, f"refs/remotes/{remote}/{branch}")
    # Remember the default branch, so doctor, which never fetches, can tell the releases on it.
    gitops.try_git(["symbolic-ref", f"refs/remotes/{remote}/HEAD", f"refs/remotes/{remote}/{branch}"], clone)
    return Fetched(remote, branch, tip, releases.releases(clone, remote, branch), warnings)


def link_head(clone: Path, remote: str, branch: str, tip: str) -> tuple[str | None, str | None]:
    """The clone's HEAD once fast-forwarded to ``tip``, or None and why the clone cannot follow it.

    A clone ahead of ``tip``, as a maintainer's in source mode is, stays where it is.
    """
    current = gitops.try_git(["symbolic-ref", "--short", "-q", "HEAD"], clone)
    if current != branch:
        on = current or "a detached HEAD"
        return None, f"{clone} is on {on}, not {branch}, so the link-mode installs cannot follow it; switch to it"
    head = gitops.head(clone)
    if gitops.is_ancestor(clone, head, tip):
        return tip, None
    if gitops.is_ancestor(clone, tip, head):
        return head, None
    return None, f"{clone}'s {branch} has diverged from {remote}/{branch}, so the link-mode installs cannot follow it"


def link_ready(clone: Path, pinned: Pinned) -> str | None:
    """Why the clone can no longer reach the link head a run planned before, or None when it can."""
    if pinned.link is None:
        return link_head(clone, pinned.remote, pinned.branch, pinned.branch_head)[1] or "the clone cannot follow"
    current = gitops.try_git(["symbolic-ref", "--short", "-q", "HEAD"], clone)
    if current != pinned.branch or not gitops.is_ancestor(clone, "HEAD", pinned.link):
        return f"{clone} moved since the update was planned, so the link-mode installs cannot follow it"
    return None


def linked_only(fetched: Fetched) -> Pinned:
    """The pin of a run whose installs all link their skills: the default branch's head, never a release."""
    return Pinned(fetched.remote, fetched.branch, fetched.tip, None, fetched.tip)


def release(fetched: Fetched, chosen: releases.Release) -> Pinned:
    return Pinned(fetched.remote, fetched.branch, chosen.commit, chosen.tag, fetched.tip)


def to(clone: Path, fetched: Fetched, ref: str) -> tuple[Pinned, bool]:
    """Pin the commit ``ref`` names, fetched into ``refs/daily-dev/to``; return it and whether it is on the branch.

    ``ref`` passed ``validate.ref``. A ``vX.Y.Z`` comes from the fetched tags only, a full commit id from the
    clone or else the remote, and any other name from the remote.
    """
    remote = fetched.remote
    tags = releases.tags(clone)
    try:
        if releases.STABLE.fullmatch(ref):
            if ref not in tags:
                msg = f"{remote} has no tag {ref}"
                raise Refused(msg)
            gitops.git(["update-ref", "--", TO, tags[ref]], clone)
        elif SHA.fullmatch(ref) and gitops.has_commit(clone, ref):
            gitops.git(["update-ref", "--", TO, ref], clone)
        else:
            gitops.git(["fetch", "--quiet", "--no-tags", "--", remote, f"+{ref}:{TO}"], clone)
    except gitops.GitError as error:
        msg = f"cannot fetch {ref} from {remote} ({error}); name a commit, a release tag, or a branch it has"
        raise Refused(msg) from error
    commit = gitops.head(clone, TO)
    on_branch = gitops.is_ancestor(clone, commit, f"refs/remotes/{remote}/{fetched.branch}")
    tagged = [r for r in fetched.releases if r.commit == commit]
    tag = max(tagged).tag if tagged else None
    return Pinned(remote, fetched.branch, commit, tag, fetched.tip, ref), on_branch
