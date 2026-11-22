"""An exclusive lock between processes on one file, from the standard library: `msvcrt` on Windows, `fcntl` elsewhere.
The OS drops the lock when its process dies, so a crash never leaves it held."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

if sys.platform == "win32":
    import msvcrt

    def _acquire(fd: int, wait: bool) -> bool:
        while True:
            try:
                msvcrt.locking(fd, msvcrt.LK_LOCK if wait else msvcrt.LK_NBLCK, 1)
                return True
            except OSError:  # LK_LOCK gives up after about ten seconds of waiting; wait again
                if not wait:
                    return False

    def _release(fd: int) -> None:
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _acquire(fd: int, wait: bool) -> bool:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True

    def _release(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


class LockHeld(Exception):
    """Someone else holds the lock and the caller did not want to wait."""


@contextmanager
def exclusive(path: Path, wait: bool = True) -> Iterator[None]:
    """Holds the lock on `path` (created if missing) for the block. Other processes and other handles wait,
    or with `wait=False` the caller gets `LockHeld` at once."""
    with path.open("a+b") as handle:
        handle.seek(0)  # msvcrt locks from the current position
        if not _acquire(handle.fileno(), wait):
            raise LockHeld(path)
        try:
            yield
        finally:
            handle.seek(0)
            _release(handle.fileno())
