"""One writer at a time: an exclusive lock on ``~/.daily-dev/.lock``."""

import fcntl
import os
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from daily_dev.core.result import Refused


class LockBusy(Refused):
    code = "lock-busy"


@contextmanager
def write_lock(home: Path | None = None) -> Generator[None]:
    """Hold the lock for the block; raise LockBusy, naming the holder's pid, when another run holds it."""
    folder = (home or Path.home()) / ".daily-dev"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ".lock"
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            holder = os.pread(fd, 32, 0).decode(errors="replace").strip() or "unknown"
            msg = f"another daily-dev run (pid {holder}) is changing Daily-Dev; try again when it ends"
            raise LockBusy(msg) from None
        os.ftruncate(fd, 0)
        os.pwrite(fd, f"{os.getpid()}\n".encode(), 0)
        try:
            yield
        finally:
            os.ftruncate(fd, 0)
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)
