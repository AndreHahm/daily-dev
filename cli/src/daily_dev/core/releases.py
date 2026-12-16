"""Releases: the stable ``vX.Y.Z`` tags of the upstream repository whose commit is on its default branch.

Tags are fetched from the upstream remote (``upstream`` for a fork, ``origin`` otherwise) into a namespace only
this module moves, never with ``--tags``, so the clone's own tags and other remotes' tags never count, and a tag
that upstream moved shows as moved. A tag off the default branch is no release, whoever pushed it.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from daily_dev.core import gitops

NAMESPACE = "refs/daily-dev/tags"
REFSPEC = f"+refs/tags/v*:{NAMESPACE}/v*"
STABLE = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


@dataclass(frozen=True, order=True)
class Release:
    key: tuple[int, int, int]
    tag: str = field(compare=False)
    commit: str = field(compare=False)

    @property
    def version(self) -> str:
        return self.tag.removeprefix("v")


def remote_for(mode: str) -> str:
    """A fork's upstream repository is its ``upstream`` remote; a clone's or a source checkout's is ``origin``."""
    return "upstream" if mode == "fork" else "origin"


def tags(clone: Path) -> dict[str, str]:
    """The fetched tags, each with the commit it points at."""
    out = gitops.try_git(
        ["for-each-ref", "--format=%(refname)%09%(objectname)%09%(*objectname)", "--", NAMESPACE], clone
    )
    found = {}
    for line in (out or "").splitlines():
        ref, obj, peeled = (line.split("\t") + ["", ""])[:3]
        found[ref.removeprefix(f"{NAMESPACE}/")] = peeled or obj
    return found


def fetch(clone: Path, remote: str) -> list[str]:
    """Fetch the remote's ``v*`` tags into the namespace; return a warning for each tag the remote moved.

    ``--prune`` drops a tag the remote deleted; it touches only the namespace the refspec writes.
    """
    before = tags(clone)
    gitops.git(["fetch", "--quiet", "--prune", "--no-tags", "--", remote, REFSPEC], clone)
    after = tags(clone)
    return [
        f"{remote} moved the tag {name} from {before[name][:12]} to {commit[:12]}"
        for name, commit in sorted(after.items())
        if name in before and before[name] != commit
    ]


def releases(clone: Path, remote: str, branch: str) -> list[Release]:
    """The releases, oldest first: stable tags whose commit is on ``<remote>/<branch>`` as last fetched."""
    base = f"refs/remotes/{remote}/{branch}"
    if not gitops.has_commit(clone, base):
        return []
    out = []
    for name, commit in tags(clone).items():
        match = STABLE.fullmatch(name)
        if match and gitops.is_ancestor(clone, commit, base):
            out.append(Release((int(match[1]), int(match[2]), int(match[3])), name, commit))
    return sorted(out)


def version_of(clone: Path, ref: str, remote: str, branch: str) -> str | None:
    """The release ``ref`` is at, or None for a commit no release tags."""
    commit = gitops.try_git(["rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"], clone)
    at = [r for r in releases(clone, remote, branch) if r.commit == commit]
    return max(at).version if at and commit else None
