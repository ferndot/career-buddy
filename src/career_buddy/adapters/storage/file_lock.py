"""An exclusive lock between processes on one file, from the standard library: `msvcrt` on Windows, `fcntl` elsewhere.
The OS drops the lock when its process dies, so a crash never leaves it held."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

if sys.platform == "win32":
    import msvcrt

    def _acquire(fd: int) -> None:
        while True:
            try:
                msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
                return
            except OSError:  # LK_LOCK gives up after about ten seconds of waiting; wait again
                continue

    def _release(fd: int) -> None:
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _acquire(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_EX)

    def _release(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextmanager
def exclusive(path: Path) -> Iterator[None]:
    """Holds the lock on `path` (created if missing) for the block. Other processes and other handles wait."""
    with path.open("a+b") as handle:
        handle.seek(0)  # msvcrt locks from the current position
        _acquire(handle.fileno())
        try:
            yield
        finally:
            handle.seek(0)
            _release(handle.fileno())
