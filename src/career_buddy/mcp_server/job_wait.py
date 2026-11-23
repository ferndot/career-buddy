"""A source's record as every process sees it, and the wait for its job. The job's status file is the source of both:
it is written by the process that runs the job, and read here by whichever process is asked."""

from __future__ import annotations

import asyncio
import json

from career_buddy.application.ports import FactNotFound, SourceBusy
from career_buddy.composition import App
from career_buddy.mcp_server.registry import progress

POLL_SECONDS = 0.1
STATUS = {"running": "processing", "done": "ready", "failed": "failed", "interrupted": "interrupted"}  # the words `GET /api/sources` uses


async def _ignore(message: str) -> None:
    """Stands in when no call is running that wants progress."""


async def as_in_file(app: App, found: dict[str, object]) -> dict[str, object]:
    """`found` with status, step and progress as the status file says them: a job of another process shows too."""
    status = await asyncio.to_thread(app.jobs.file_status, str(found["source"]))  # a held lease makes the read wait, which must not stall the event loop
    return found if status is None else found | {"status": STATUS[status.state], "progress": status.progress, "step": status.step}


async def record(app: App, source: str) -> dict[str, object]:
    """The source as `GET /api/sources` shows it, from the status file where there is one."""
    found = next((s for s in await app.queries.sources() if s["source"] == source), None)
    if found is None:
        raise FactNotFound(f"there is no source called '{source}'; list_sources shows them")
    return await as_in_file(app, found)


async def ensure_idle(app: App, source: str) -> None:
    """The refusal a real call would get when a job in any process is running on the source."""
    status = await asyncio.to_thread(app.jobs.file_status, source)
    if status is not None and status.state == "running":
        raise SourceBusy(source)


async def outcome(app: App, source: str, said: str) -> str:
    """Waits for the job of `source`, sending each new step as progress, then answers with what it did or why it failed."""
    report = progress.get() or _ignore
    shown = None
    while (status := await asyncio.to_thread(app.jobs.file_status, source)) is not None and status.state == "running":
        if (status.step, status.progress) != shown:
            shown = (status.step, status.progress)
            await report(status.step if status.progress is None else f"{status.step} ({status.progress}%)")
        await asyncio.sleep(POLL_SECONDS)
    found = await record(app, source)
    if found["status"] != "ready":
        return f"Failed: {found['error'] or 'the job ended before it was done'}"
    return f"Changed: {said}\n" + json.dumps({k: found[k] for k in ("source", "facts", "status")})
