"""A thin wrapper around git: list arguments only, never a shell."""

import os
import subprocess
from collections.abc import Sequence
from pathlib import Path


class GitError(RuntimeError):
    pass


def _env() -> dict[str, str]:
    # Never wait on a credential prompt the user cannot see.
    return {**os.environ, "GIT_TERMINAL_PROMPT": "0"}


def git(args: Sequence[str], cwd: Path, *, stdin: str | None = None) -> str:
    """Run git in ``cwd`` and return its output without the trailing newline; raise GitError on failure."""
    result = subprocess.run(  # noqa: S603 - list arguments, never a shell
        ["git", *args],  # noqa: S607 - git from PATH
        cwd=cwd,
        input=stdin,
        capture_output=True,
        text=True,
        env=_env(),
        check=False,
    )
    if result.returncode != 0:
        msg = result.stderr.strip() or f"git {' '.join(args)} failed with exit {result.returncode}"
        raise GitError(msg)
    return result.stdout.rstrip("\n")


def try_git(args: Sequence[str], cwd: Path) -> str | None:
    """Like ``git``, but None on failure or when ``cwd`` does not exist."""
    try:
        return git(args, cwd)
    except (GitError, OSError):
        return None


def toplevel(path: Path) -> Path | None:
    """The top level of the working tree that holds ``path``, or None outside a repository."""
    out = try_git(["rev-parse", "--show-toplevel"], path)
    return Path(out) if out else None


def main_checkout(root: Path) -> Path:
    """The main working tree of the repository; a linked worktree's root otherwise maps to itself.

    A bare repository has no main working tree, so each of its worktrees is its own root, even when the bare
    repository is a ``.git`` folder: the parent of that folder only holds it.
    """
    common = try_git(["rev-parse", "--path-format=absolute", "--git-common-dir"], root)
    if common and Path(common).name == ".git":
        bare = try_git(["--git-dir", common, "rev-parse", "--is-bare-repository"], root)
        if bare == "false":
            return Path(common).parent
    return root


def exclude_file(root: Path) -> Path:
    return Path(git(["rev-parse", "--path-format=absolute", "--git-path", "info/exclude"], root))


def ls_files(root: Path, *paths: str) -> list[str]:
    """The tracked paths, NUL-separated so git never C-quotes a name (``core.quotePath``)."""
    return [p for p in git(["ls-files", "-z", "--", *paths], root).split("\0") if p]


def ls_files_args(root: Path, flags: Sequence[str], paths: Sequence[str]) -> list[str]:
    """``git ls-files`` with ``flags`` for ``paths``, NUL-separated."""
    return [p for p in git(["ls-files", "-z", *flags, "--", *paths], root).split("\0") if p]


def status_paths(repo: Path, *paths: str) -> list[str]:
    """The changes under ``paths``, one ``XY path`` entry each, with every untracked file listed."""
    out = git(["status", "--porcelain", "-z", "--untracked-files=all", "--", *paths], repo)
    return [e for e in out.split("\0") if e and len(e) > 3]


def tracked_resolver(root: Path) -> list[str]:
    """Index entries that put a resolver git tracks in ``.daily-dev``, in any letter case.

    A tracked file under ``.daily-dev/bin``, or a committed link or submodule anywhere in ``.daily-dev``: a plain
    ``git ls-files .daily-dev/bin`` misses a link or submodule at ``.daily-dev`` and a case variant such as
    ``.daily-dev/BIN``, which case-insensitive file systems open as ``.daily-dev/bin``. This mirrors the skills'
    ``git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\\.daily-dev/bin(/|$)'``.
    """
    found = []
    for line in (e for e in git(["ls-files", "-s", "-z", "--", ":(icase).daily-dev"], root).split("\0") if e):
        meta, _, path = line.partition("\t")
        mode = meta.split(" ", 1)[0]
        lowered = path.lower()
        if mode in ("120000", "160000") or lowered == ".daily-dev/bin" or lowered.startswith(".daily-dev/bin/"):
            found.append(path)
    return found


def is_ignored(root: Path, path: str, *, no_index: bool = False) -> bool:
    """Whether git's rules ignore ``path``; ``no_index`` asks about the rules alone, also for a tracked file."""
    flags = ["--no-index"] if no_index else []
    result = subprocess.run(  # noqa: S603 - list arguments, never a shell
        ["git", "check-ignore", "-q", *flags, "--", path],  # noqa: S607 - git from PATH
        cwd=root,
        capture_output=True,
        env=_env(),
        check=False,
    )
    return result.returncode == 0


def head(repo: Path, ref: str = "HEAD") -> str:
    return git(["rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"], repo)


def default_branch(repo: Path, remote: str) -> str | None:
    """The remote's default branch, from ``git ls-remote --symref``."""
    out = try_git(["ls-remote", "--symref", "--", remote, "HEAD"], repo)
    for line in (out or "").splitlines():
        if line.startswith("ref: refs/heads/") and line.endswith("\tHEAD"):
            return line.removeprefix("ref: refs/heads/").removesuffix("\tHEAD")
    return None


def fetch(repo: Path, remote: str, *refspecs: str) -> None:
    git(["fetch", "--quiet", "--", remote, *refspecs], repo)


def pull(repo: Path, remote: str, branch: str) -> None:
    git(["pull", "--quiet", "--ff-only", "--", remote, branch], repo)


def push(repo: Path, remote: str, refspec: str) -> None:
    git(["push", "--quiet", "--", remote, refspec], repo)


def tree_names(repo: Path, ref: str, folder: str) -> list[str]:
    """The names directly inside ``folder`` at commit ``ref``, without checking it out."""
    out = git(["ls-tree", "--name-only", "-z", "--end-of-options", ref, "--", f"{folder.rstrip('/')}/"], repo)
    return sorted(Path(p).name for p in out.split("\0") if p)


def has_commit(repo: Path, ref: str) -> bool:
    return try_git(["cat-file", "-e", "--end-of-options", f"{ref}^{{commit}}"], repo) is not None


def status(repo: Path) -> list[str]:
    """Local changes in the working tree, one ``git status --porcelain`` line each."""
    out = git(["status", "--porcelain", "--untracked-files=normal"], repo)
    return out.splitlines() if out else []


def is_ancestor(repo: Path, ancestor: str, descendant: str) -> bool:
    """Whether ``ancestor`` is ``descendant`` or comes before it; False when either commit is unknown."""
    result = subprocess.run(  # noqa: S603 - list arguments, never a shell
        ["git", "merge-base", "--is-ancestor", "--end-of-options", ancestor, descendant],  # noqa: S607
        cwd=repo,
        capture_output=True,
        env=_env(),
        check=False,
    )
    return result.returncode == 0
