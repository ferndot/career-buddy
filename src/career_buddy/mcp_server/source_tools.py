"""The tools for sources: read them, import text and files, read an original again, remove one, and fetch a job posting.
An import or a reindex waits for its job and sends the job's steps as progress, so its answer is the finished source."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from mcp import types
from pydantic import BaseModel, Field

from career_buddy.application.chat_tools import TOOLS, NoArguments, SourceName
from career_buddy.composition import App
from career_buddy.domain.model import InvalidFact
from career_buddy.mcp_server.fact_writes import CHANGES, from_chat
from career_buddy.mcp_server.job_wait import as_in_file, ensure_idle, outcome, record
from career_buddy.mcp_server.registry import ToolDef

EXTENSIONS = ("pdf", "docx", "txt", "md")
MAX_FILE_BYTES = 10 * 1024 * 1024
ADDS_WITH_MODEL = types.ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True)  # the model reads what is imported
READS_NETWORK = types.ToolAnnotations(read_only_hint=True, open_world_hint=True)


class ImportText(BaseModel):
    text: str
    source: str = Field("resume-text", min_length=1, description="The name the source is listed under.")


class ImportFile(BaseModel):
    path: str = Field(description=f"A file on this computer: {', '.join(EXTENSIONS)}; 10 MB at most.")
    source: str | None = Field(None, min_length=1, description="The name the source is listed under. Defaults to the file name.")


class JobLink(BaseModel):
    url: str


def _file(path_text: str) -> Path:
    """Looks at the file before anything reads it."""
    path = Path(path_text)
    if path.suffix.lower().lstrip(".") not in EXTENSIONS:
        raise InvalidFact(f"Only {', '.join(EXTENSIONS)} files can be imported")
    if not path.is_file():
        raise InvalidFact(f"There is no file at {path_text}")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise InvalidFact("The file is over 10 MB")
    return path


async def _list_sources(app: App, _: object) -> str:
    """The chat's list, and each source's `state` as `get_source` shows its status."""
    shown = json.loads(await app.chat_tools.run("list_sources", {}))
    return json.dumps([s | {"state": (await as_in_file(app, s))["status"]} for s in shown], ensure_ascii=False)


async def _get_source(app: App, args: Any) -> str:
    return json.dumps(await record(app, args.source))


async def _import_text(app: App, args: Any) -> str:
    if not args.text.strip():
        raise InvalidFact("There is no text to import")
    said = f"Import text as source '{args.source}'"
    if args.dry_run:
        await ensure_idle(app, args.source)
        return said
    await app.imports.import_text(args.text, args.source)
    return await outcome(app, args.source, said)


async def _import_file(app: App, args: Any) -> str:
    path = _file(args.path)
    source = args.source or path.name
    said = f"Import file '{path.name}' ({path.stat().st_size} bytes) as source '{source}'"
    if args.dry_run:
        await ensure_idle(app, source)
        return said
    await app.imports.import_file(path.suffix.lower().lstrip("."), await asyncio.to_thread(path.read_bytes), source)
    return await outcome(app, source, said)


async def _reindex_source(app: App, args: Any) -> str:
    said = f"Read the stored original of source '{args.source}' again and add what a fresh extraction finds. Facts already there and your edits stay."
    if args.dry_run:
        app.imports.check_reindex(args.source)
        await ensure_idle(app, args.source)
        return said
    await app.imports.reindex(args.source)
    return await outcome(app, args.source, said)


async def _remove_source(app: App, args: Any) -> str:
    await ensure_idle(app, args.source)  # the chat's removal only knows this process's jobs, and removing a source drops its status file
    return await _removal.handler(app, args)


async def _fetch_job_posting(app: App, args: Any) -> str:
    return await app.job_fetcher.fetch(args.url.strip())


_removal = from_chat("remove_source", CHANGES)

SOURCE_TOOLS = [
    ToolDef("list_sources", TOOLS["list_sources"][0], NoArguments, _list_sources),
    ToolDef("get_source", "Show one source: its fact count, its status (processing, ready or failed), the step its job is on, its progress and its error.",
            SourceName, _get_source),
    ToolDef("import_text", "Import pasted resume text as a source. Waits until the facts are read, then says how many it gave.",
            ImportText, _import_text, ADDS_WITH_MODEL),
    ToolDef("import_file", "Import a PDF, DOCX, TXT or MD file from this computer as a source. Waits until the facts are read.",
            ImportFile, _import_file, ADDS_WITH_MODEL),
    ToolDef("reindex_source", "Read a source's stored original again and add what a fresh extraction finds. Waits until it is done; earlier facts and edits stay.",
            SourceName, _reindex_source, ADDS_WITH_MODEL),
    replace(_removal, handler=_remove_source),
    ToolDef("fetch_job_posting", "Fetch a job posting from a public link and return its text. Imports nothing. Links to this computer or a private network are refused.",
            JobLink, _fetch_job_posting, READS_NETWORK),
]
