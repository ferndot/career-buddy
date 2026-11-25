"""A status file per source job, so any process can show what another process's job is doing."""

from __future__ import annotations

import json
from pathlib import Path

from career_buddy.adapters.jobs.source_lease import SourceLeases, source_key
from career_buddy.adapters.storage.atomic_file import write_text_atomically
from career_buddy.application.ports import JobStatus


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
        write_text_atomically(self._path(source), json.dumps({"step": step, "progress": progress, "state": state}))

    def delete(self, source: str) -> None:
        self._path(source).unlink(missing_ok=True)

    def read(self, source: str) -> JobStatus | None:
        held = self._leases.held(source)  # asked before the read: a job that ends meanwhile has already written its final state
        try:
            written = json.loads(self._path(source).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        return JobStatus(written["step"], written["progress"], effective_state(written["state"], held))
