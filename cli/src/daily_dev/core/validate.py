"""Checks for values that reach git, the file system, or a command line."""

import re
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import urlsplit

from daily_dev.core import gitops
from daily_dev.core.result import UsageProblem

SKILL_NAME = re.compile(r"^dd-[a-z0-9-]+$")
SCP_REMOTE = re.compile(r"^[A-Za-z0-9._-]+@[A-Za-z0-9.-]+:[^\s]+$")


class InvalidInput(UsageProblem):
    pass


def skill_name(name: str, available: Iterable[str]) -> str:
    """A skill name must look like a Daily-Dev skill and name a folder in the clone."""
    if not SKILL_NAME.fullmatch(name):
        msg = f"{name!r} is not a Daily-Dev skill name (dd- followed by lowercase letters, digits, and hyphens)"
        raise InvalidInput(msg)
    if name not in set(available):
        msg = f"no skill named {name} in the Daily-Dev repository"
        raise InvalidInput(msg)
    return name


def remote_url(url: str) -> str:
    """A git remote must be an https or ssh URL, or the scp-like ``user@host:path`` form."""
    if any(c.isspace() for c in url) or url.startswith("-"):
        msg = f"{url!r} is not a remote URL"
        raise InvalidInput(msg)
    if url.startswith(("https://", "ssh://")):
        host = urlsplit(url).hostname
        if host and not host.startswith("-"):
            return url
    elif SCP_REMOTE.fullmatch(url) and not url.split("@", 1)[1].startswith("-"):
        return url
    msg = f"{url!r} is not an https://, ssh://, or user@host:path remote URL"
    raise InvalidInput(msg)


def branch_name(name: str, cwd: Path) -> str:
    """A branch name must pass ``git check-ref-format --branch``."""
    if name.startswith("-") or gitops.try_git(["check-ref-format", "--branch", name], cwd) is None:
        msg = f"{name!r} is not a valid branch name"
        raise InvalidInput(msg)
    return name


COMMIT_ID = re.compile(r"[0-9a-f]{40}")
RELEASE_TAG = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def ref(value: str, cwd: Path) -> str:
    """A ref to update to: a full commit id, a ``vX.Y.Z`` tag, or a name ``git check-ref-format`` accepts.

    No ``:``, ``+``, or leading ``-``, so the value can never become a refspec that writes a ref or an option.
    """
    if COMMIT_ID.fullmatch(value) or RELEASE_TAG.fullmatch(value):
        return value
    bad = not value or value.startswith("-") or ":" in value or "+" in value
    if bad or gitops.try_git(["check-ref-format", "--allow-onelevel", value], cwd) is None:
        msg = f"{value!r} is not a commit id, a vX.Y.Z tag, or a ref name"
        raise InvalidInput(msg)
    return value
