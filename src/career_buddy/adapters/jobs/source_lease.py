"""One OS file lock per source, so a source is busy in every process on the data folder. The OS frees it when its holder dies."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from career_buddy.adapters.storage.file_lock import LockHeld, exclusive
from career_buddy.application.ports import SourceBusy


def source_key(source: str) -> str:
    """Source names are free text; a hash makes a safe file name."""
    return hashlib.sha256(source.encode()).hexdigest()


class SourceLeases:
    def __init__(self, jobs_dir: Path) -> None:
        self._dir = jobs_dir

    @contextmanager
    def hold(self, source: str) -> Iterator[None]:
        """Holds the source's lease for the block. Raises SourceBusy at once when another job has it."""
        self._dir.mkdir(parents=True, exist_ok=True)
        try:
            with exclusive(self._dir / f"{source_key(source)}.lock", wait=False):
                yield
        except LockHeld:
            raise SourceBusy(source) from None

    def held(self, source: str) -> bool:
        """Whether a job holds the lease now. Asking takes it for an instant, so a job starting at that moment can read busy."""
        try:
            with self.hold(source):
                return False
        except SourceBusy:
            return True
