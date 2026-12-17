"""Source trees: the files of one commit, extracted from the clone under ``~/.daily-dev/trees/<sha>/``.

Install steps read what they put in place from a source tree, so every part of an install comes from the same
commit, whatever the clone has checked out. Git calls keep using the clone. A tree is written to a temporary
sibling and renamed into place, so a tree that exists is complete; it is reused as it is, and pruned once no
install record names its commit.
"""

import io
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from daily_dev.core import files, gitops, records, target
from daily_dev.core.result import Refused

COMMIT = records.COMMIT
TEMPORARY = re.compile(r"\.(?:[0-9a-f]{40}|[0-9a-f]{64})\..+")


def folder(home: Path) -> Path:
    return target.daily_dev_home(home) / "trees"


def extract(clone: Path, ref: str, home: Path) -> Path:
    """The source tree of commit ``ref``, extracted from ``clone`` unless it exists already.

    Raises GitError when the clone lacks the commit.
    """
    sha = gitops.head(clone, ref)
    trees = folder(home)
    dest = trees / sha
    if dest.is_symlink():
        msg = f"{dest} is a symbolic link, so daily-dev does not use it as a source tree"
        raise Refused(msg)
    if dest.is_dir():
        return dest
    trees.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=f".{sha}.", dir=trees))
    try:
        result = subprocess.run(  # noqa: S603 - list arguments, never a shell
            ["git", "archive", "--format=tar", "--end-of-options", sha],  # noqa: S607 - git from PATH
            cwd=clone,
            capture_output=True,
            env=gitops._env(),
            check=False,
        )
        if result.returncode != 0:
            msg = result.stderr.decode(errors="replace").strip() or f"git archive {sha} failed"
            raise gitops.GitError(msg)
        with tarfile.open(fileobj=io.BytesIO(result.stdout)) as archive:
            archive.extractall(temp, filter="data")
        try:
            temp.rename(dest)
        except OSError:
            if not dest.is_dir():  # another run renamed the same tree into place first
                raise
    finally:
        if temp.exists():
            shutil.rmtree(temp, ignore_errors=True)
    return dest


def referenced(home: Path) -> set[str]:
    """The commits the install records name, interrupted installs included.

    A record an earlier daily-dev wrote names its commit as ``lastUpdateHead``, in its object or at the top level;
    its tree stays until update migrates the record, so an update of one install never prunes another's.
    """
    out = set()
    for t in target.installs(home, partial=True):
        try:
            raw = files.read_json(t.record) or {}
        except ValueError:
            continue
        ref = records.legacy_ref(raw.get(t.edition.name))
        if ref is None and records.top_level_legacy(raw, t.edition.name):
            ref = records.legacy_ref(raw)
        if ref is not None:
            out.add(ref)
    return out


def prune(home: Path, keep: set[str] | None = None) -> list[Path]:
    """Remove the source trees no install record references, besides ``keep``; return the trees removed.

    Only folders named like a commit go, and the temporary siblings an interrupted extraction left behind; the
    caller holds the write lock, so no run that writes is extracting one now.
    """
    trees = folder(home)
    if not trees.is_dir():
        return []
    wanted = referenced(home) | (keep or set())
    removed = []
    for path in sorted(trees.iterdir()):
        leftover = TEMPORARY.fullmatch(path.name) is not None
        if leftover or (COMMIT.fullmatch(path.name) and path.name not in wanted):
            if path.is_symlink():
                path.unlink()
            else:
                shutil.rmtree(path)
            removed.append(path)
    return removed
