"""A status file per source job, so any process can show what another process's job is doing."""

from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from career_buddy.adapters.jobs.source_lease import SourceLeases, source_key

REPLACE_TRIES = 20


@dataclass(frozen=True)
class JobStatus:
    step: str
    progress: int | None  # 0-100, or None while the step has no measurable progress
    state: str  # running, done, failed, or interrupted (read side only)


def effective_state(written: str, lease_held: bool) -> str:
    """A job that says it is running but holds no lease died without saying so."""
    return "interrupted" if written == "running" and not lease_held else written


class StatusFiles:
    def __init__(self, jobs_dir: Path, leases: SourceLeases) -> None:
        self._dir = jobs_dir
        self._leases = leases

    def _path(self, source: str) -> Path:
        return self._dir / f"{source_key(source)}.status.json"

    def write(self, source: str, step: str, progress: int | None, state: str) -> None:
        """Replaces the file whole: a temp file in the same folder, then `os.replace`, so a reader never sees half a file."""
        self._dir.mkdir(parents=True, exist_ok=True)
        temp = self._dir / f"{uuid.uuid4().hex}.tmp"
        temp.write_text(json.dumps({"step": step, "progress": progress, "state": state}), encoding="utf-8")
        for attempt in range(REPLACE_TRIES):
            try:
                os.replace(temp, self._path(source))
                return
            except PermissionError:  # Windows refuses while a reader has the target open; it lets go in a moment
                if attempt == REPLACE_TRIES - 1:
                    temp.unlink(missing_ok=True)
                    raise
                time.sleep(0.01)

    def delete(self, source: str) -> None:
        self._path(source).unlink(missing_ok=True)

    def read(self, source: str) -> JobStatus | None:
        held = self._leases.held(source)  # asked before the read: a job that ends meanwhile has already written its final state
        try:
            written = json.loads(self._path(source).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        return JobStatus(written["step"], written["progress"], effective_state(written["state"], held))
