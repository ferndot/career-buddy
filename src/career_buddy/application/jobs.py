"""Processing state of sources. Services report progress here; the web layer only reads it."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import ExitStack
from typing import Any

from career_buddy.application.activity import current_source
from career_buddy.application.ports import (
    JobState,
    JobStatus,
    JobStatusFiles,
    JobStore,
    LLMUnavailable,
    SourceBusy,
    SourceLeases,
    UnreadableDocument,
)

log = logging.getLogger(__name__)
ACTIVE = ("queued", "processing")
READY = JobState("ready", 100, "Done")
FILE_STATE = {"queued": "running", "processing": "running", "ready": "done", "failed": "failed"}


def user_message(error: Exception) -> str:
    """Only errors whose text is safe by design are shown; anything else gets a generic line (no traceback, URL or key)."""
    if isinstance(error, LLMUnavailable | UnreadableDocument):
        return str(error)
    return "Extraction failed unexpectedly. Try again."


class SourceJobs:
    def __init__(self, store: JobStore, leases: SourceLeases, status: JobStatusFiles,
                 on_start: Callable[[str], None] = lambda source: None) -> None:
        self._store = store
        self._leases = leases  # a source is busy across processes while its lease is held
        self._status = status
        self._on_start = on_start  # a new run of a source begins (the log of the earlier run can go)
        self._tasks: set[asyncio.Task[None]] = set()  # strong references, or a running task can be collected

    def state(self, source: str) -> JobState | None:
        return self._store.get(source)

    def states(self) -> dict[str, JobState]:
        return self._store.all()

    def file_status(self, source: str) -> JobStatus | None:
        """What the job of this source, in any process, wrote last. Waits up to a second while a job holds the lease, so call it off the event loop."""
        return self._status.read(source)

    async def drain(self) -> None:
        """Returns when every background job of this process has ended, so a process that is closing does not drop one."""
        await asyncio.gather(*self._tasks, return_exceptions=True)

    def forget(self, source: str) -> None:
        self._store.delete(source)
        self._status.delete(source)

    def is_active(self, source: str) -> bool:
        state = self._store.get(source)
        return state is not None and state.status in ACTIVE

    def _put(self, source: str, state: JobState) -> None:
        self._store.put(source, state)
        self._status.write(source, state.step, state.progress, FILE_STATE[state.status])

    def report(self, source: str, step: str, progress: int | None = None) -> None:
        self._put(source, JobState("processing", progress, step))
        log.info("%s%s", step, "" if progress is None else f" ({progress}%)")

    async def _guarded(self, source: str, work: Callable[[], Awaitable[Any]]) -> Any:
        token = current_source.set(source)  # log lines of this work (and the tasks it starts) belong to the source
        try:
            log.info("Processing started")
            result = await work()
        except Exception as error:
            log.warning("Processing %s failed: %s", source, type(error).__name__)
            self._put(source, JobState("failed", 0, "Failed", user_message(error)))
            raise
        else:
            log.info("Processing finished")
            self._put(source, READY)
            return result
        finally:
            current_source.reset(token)

    async def run(self, source: str, work: Callable[[], Awaitable[Any]], background: bool) -> Any:
        """Mark the source queued, then run `work` (which reports progress). Background: return None at once.
        Foreground: return the result, and on error drop the entry and re-raise so the caller can answer it."""
        if self.is_active(source):
            raise SourceBusy(source)
        lease = ExitStack()
        lease.enter_context(self._leases.hold(source))  # raises SourceBusy when a job in another process has the source
        try:
            self._on_start(source)
            self._put(source, JobState("queued", 0, "Queued"))
        except BaseException:
            lease.close()
            raise
        if not background:
            try:
                return await self._guarded(source, work)
            except Exception:
                self.forget(source)  # the caller answers the error itself, so no failed entry is kept
                raise
            finally:
                lease.close()

        async def task() -> None:
            try:
                await self._guarded(source, work)
            except Exception:
                pass  # already recorded as failed
            finally:
                lease.close()

        handle = asyncio.create_task(task())
        self._tasks.add(handle)
        handle.add_done_callback(self._tasks.discard)
        return None
