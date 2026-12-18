"""Safe writes, JSON that keeps its key order, temporary folders, and the trash."""

import contextlib
import errno
import filecmp
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from daily_dev.core.result import Refused


class TrashUnavailable(Refused):
    """Nothing could move the path to a trash; the caller asks before deleting it."""

    code = "trash-unavailable"


def _absolute(path: Path | str) -> str:
    """The absolute, normalized path, without resolving symlinks (which ``Path.resolve`` would)."""
    return os.path.normpath(Path(path).absolute())


def _inside(path: Path, folder: Path) -> bool:
    return path == folder or folder in path.parents


def write_target(path: Path, root: Path | None, home: Path) -> Path:
    """The file a write to ``path`` replaces, after the symlink rules.

    Under a repository root, a symlinked target or a symlink in any folder up to the root is refused, and the
    real path must stay inside the root. Outside a repository, a file under the home folder is written through
    its symlink, as the settings resolver does for layer files; anywhere else a symlinked target is refused.
    """
    path = Path(_absolute(path))
    if root is not None:
        root = Path(_absolute(root))
        if not _inside(path, root):
            msg = f"{path} is outside the repository {root}"
            raise Refused(msg)
        current = path
        while current != root:
            if current.is_symlink():
                msg = f"{current} is a symbolic link, so daily-dev does not write through it"
                raise Refused(msg)
            current = current.parent
        real_root = Path(os.path.realpath(root))
        if not _inside(Path(os.path.realpath(path)), real_root):
            msg = f"{path} resolves outside the repository {root}"
            raise Refused(msg)
        return path
    if path.is_symlink():
        if _inside(path, Path(_absolute(home))):
            return Path(os.path.realpath(path))
        msg = f"{path} is a symbolic link outside the home folder, so daily-dev does not write through it"
        raise Refused(msg)
    return path


def atomic_write(path: Path, text: str | bytes, *, root: Path | None, home: Path | None = None) -> None:
    """Write ``text`` (bytes as they are) to a temporary file beside the target, then rename it over the target,
    keeping its mode.

    ``root`` is required: the repository root for a file inside one, or None for a file outside any repository.
    """
    # Under a root this also checked every existing folder up to it; folders created now cannot be links.
    target = write_target(path, root, home or Path.home())
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f"{target.name}.", suffix=".dd-tmp", dir=target.parent)
    try:
        if isinstance(text, bytes):
            with os.fdopen(fd, "wb") as f:
                f.write(text)
        else:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
        if target.exists():
            shutil.copymode(target, tmp)
        else:
            umask = os.umask(0)
            os.umask(umask)
            Path(tmp).chmod(0o666 & ~umask)
        Path(tmp).replace(target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def read_json(path: Path) -> dict[str, Any] | None:
    """The JSON object in ``path``, in file order, or None when the file is missing."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    data = json.loads(text)
    if not isinstance(data, dict):
        msg = f"{path} does not hold a JSON object"
        raise ValueError(msg)  # noqa: TRY004 - a bad file, like the JSONDecodeError above
    return data


def dump_json(data: Any) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def write_json(path: Path, data: Any, *, root: Path | None, home: Path | None = None) -> None:
    atomic_write(path, dump_json(data), root=root, home=home)


def temp_dir(name: str) -> Path:
    """A new temporary folder named ``daily-dev-<name>.XXXXXX`` under ``$TMPDIR``."""
    return Path(tempfile.mkdtemp(prefix=f"daily-dev-{name}.", dir=os.environ.get("TMPDIR") or "/tmp"))  # noqa: S108


def _trash_command(path: Path) -> bool:
    for command in (["gio", "trash", "--"], ["trash", "--"]):
        if shutil.which(command[0]) is None:
            continue
        result = subprocess.run([*command, str(path)], capture_output=True, check=False)  # noqa: S603
        if result.returncode == 0 and not os.path.lexists(path):
            return True
    return False


def trash_folder(home: Path) -> Path:
    """The user's trash: ``~/.Trash`` on macOS, else the freedesktop trash under ``$XDG_DATA_HOME``."""
    if sys.platform == "darwin":
        return home / ".Trash"
    data = os.environ.get("XDG_DATA_HOME") or str(home / ".local" / "share")
    return Path(data) / "Trash"


def _reserve(files: Path, info: Path, name: str) -> tuple[Path, Path]:
    """A free name in the trash, reserved by creating its info file exclusively, as the freedesktop spec asks."""
    candidate, n = name, 2
    while True:
        info_file = info / f"{candidate}.trashinfo"
        if not os.path.lexists(files / candidate):
            try:
                os.close(os.open(info_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
            except FileExistsError:
                pass
            else:
                return files / candidate, info_file
        candidate, n = f"{name}.{n}", n + 1


def _unique(folder: Path, name: str) -> Path:
    candidate, n = folder / name, 2
    while os.path.lexists(candidate):
        candidate, n = folder / f"{name}.{n}", n + 1
    return candidate


def _same_tree(a: Path, b: Path) -> bool:
    if a.is_symlink() or b.is_symlink():
        return a.is_symlink() and b.is_symlink() and a.readlink() == b.readlink()
    if a.is_file():
        return b.is_file() and filecmp.cmp(a, b, shallow=False)
    compared = filecmp.dircmp(a, b, ignore=[])
    if compared.left_only or compared.right_only or compared.funny_files:
        return False
    return all(_same_tree(a / name, b / name) for name in compared.common)


class Stranded(TrashUnavailable):
    """A verified copy is in the trash, but the original could not be removed."""


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()


def _move(path: Path, dest: Path) -> None:
    """Rename, or across file systems copy, compare, and only then remove the original."""
    if not os.access(path.parent, os.W_OK | os.X_OK):
        msg = f"cannot remove {path}: its folder is not writable"
        raise OSError(errno.EACCES, msg)
    try:
        path.rename(dest)
    except OSError as error:
        if error.errno != errno.EXDEV:
            raise
    else:
        return
    try:
        if path.is_dir() and not path.is_symlink():
            shutil.copytree(path, dest, symlinks=True)
        else:
            shutil.copy2(path, dest, follow_symlinks=False)
        same = _same_tree(path, dest)
    except (OSError, shutil.Error):
        if os.path.lexists(dest):
            _remove(dest)
        raise
    if not same:
        _remove(dest)
        msg = f"the copy of {path} in the trash does not match it"
        raise OSError(msg)
    try:
        _remove(path)
    except OSError as error:
        msg = f"{path} is copied to {dest}, but removing the original failed: {error}"
        raise Stranded(msg) from error


def trash(path: Path, *, home: Path | None = None, use_commands: bool = True) -> Path | None:
    """Move ``path`` to the user's trash and return where it went (None when a trash command took it).

    The trash is never inside ``~/.daily-dev``, which the last uninstall removes. Raise TrashUnavailable when
    nothing could move the path; never fall back to deleting it.
    """
    home = home or Path.home()
    if not os.path.lexists(path):
        return None
    if use_commands and _trash_command(path):
        return None
    folder = trash_folder(home)
    if _inside(Path(_absolute(folder)), Path(_absolute(home / ".daily-dev"))):
        msg = f"the trash {folder} is inside ~/.daily-dev"
        raise TrashUnavailable(msg)
    try:
        if sys.platform == "darwin":
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            dest = _unique(folder, path.name)
            _move(path, dest)
            return dest
        files, info = folder / "files", folder / "info"
        files.mkdir(mode=0o700, parents=True, exist_ok=True)
        info.mkdir(mode=0o700, parents=True, exist_ok=True)
        dest, info_file = _reserve(files, info, path.name)
        stamp = datetime.now(UTC).astimezone().strftime("%Y-%m-%dT%H:%M:%S")
        info_file.write_text(
            f"[Trash Info]\nPath={quote(os.fsencode(_absolute(path)))}\nDeletionDate={stamp}\n", encoding="utf-8"
        )
        try:
            _move(path, dest)
        except Stranded:
            raise  # the copy is in the trash; keep its info file so trash tools list it
        except BaseException:
            with contextlib.suppress(OSError):
                info_file.unlink()
            raise
    except OSError as error:
        msg = f"could not move {path} to the trash: {error}"
        raise TrashUnavailable(msg) from error
    return dest
