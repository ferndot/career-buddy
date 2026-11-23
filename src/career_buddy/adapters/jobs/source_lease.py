"""One OS file lock per source, so a source is busy in every process on the data folder. The OS frees it when its holder dies."""

from __future__ import annotations

import hashlib
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from career_buddy.adapters.storage.file_lock import LockHeld, exclusive
from career_buddy.application.ports import SourceBusy

PROBE_WAIT_SECONDS = 1.0
PROBE_POLL_SECONDS = 0.01


def source_key(source: str) -> str:
    """Source names are free text; a hash makes a safe file name."""
    return hashlib.sha256(source.encode()).hexdigest()


class SourceLeases:
    def __init__(self, jobs_dir: Path) -> None:
        self._dir = jobs_dir

    @contextmanager
    def hold(self, source: str) -> Iterator[None]:
        """Holds the source's lease for the block. Raises SourceBusy when another job still holds it after a short wait.
        The short wait lets a job start while a `held` probe has the lock for an instant; a real job holds it for minutes."""
        self._dir.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + PROBE_WAIT_SECONDS
        while True:
            try:
                with exclusive(self._dir / f"{source_key(source)}.lock", wait=False):
                    yield
                    return
            except LockHeld:
                if time.monotonic() >= deadline:
                    raise SourceBusy(source) from None
                time.sleep(PROBE_POLL_SECONDS)

    def held(self, source: str) -> bool:
        """Whether a job holds the lease now. The probe takes the lock for an instant, which `hold` waits out."""
        try:
            with self.hold(source):
                return False
        except SourceBusy:
            return True
