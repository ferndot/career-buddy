"""The career MCP server over stdio. Nothing may write to stdout here: it carries the protocol, so logs go to stderr."""

from __future__ import annotations

import asyncio
import itertools
import logging
import os
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path

from mcp import types
from mcp.server import Server, ServerRequestContext
from mcp.server.stdio import stdio_server

from career_buddy.adapters.outputs.page_count import PdfPageCounter
from career_buddy.application.jobs import SourceJobs
from career_buddy.composition import App, build_app, new_jobs
from career_buddy.mcp_server.document_tools import DOCUMENT_TOOLS
from career_buddy.mcp_server.fact_tools import FACT_TOOLS
from career_buddy.mcp_server.fact_writes import FACT_WRITES
from career_buddy.mcp_server.registry import Registry
from career_buddy.mcp_server.saved_tools import SAVED_TOOLS
from career_buddy.mcp_server.source_tools import SOURCE_TOOLS
from career_buddy.mcp_server.writing_tools import WRITING_TOOLS
from career_buddy.paths import default_data_dir

TOOLS = Registry([*FACT_TOOLS, *FACT_WRITES, *SOURCE_TOOLS, *DOCUMENT_TOOLS, *SAVED_TOOLS, *WRITING_TOOLS])


def progress_reporter(ctx: ServerRequestContext) -> Callable[[str], Awaitable[None]]:
    """Sends one message per call as a progress notification. The session sends nothing when the client gave no progress token.
    The number only has to rise with each notification, so it counts them; a job's own percent goes in the message."""
    count = itertools.count(1)

    async def report(message: str) -> None:
        await ctx.session.report_progress(next(count), None, message)

    return report


def career_server(app: Callable[[], Awaitable[App]]) -> Server:
    """The server over `await app()`, asked at each call so a rebuilt App is used at once."""

    async def list_tools(ctx: ServerRequestContext, params: types.PaginatedRequestParams | None) -> types.ListToolsResult:
        return types.ListToolsResult(tools=TOOLS.list())

    async def call_tool(ctx: ServerRequestContext, params: types.CallToolRequestParams) -> types.CallToolResult:
        return await TOOLS.call(await app(), params.name, params.arguments, progress_reporter(ctx))

    return Server("career-buddy", on_list_tools=list_tools, on_call_tool=call_tool)


def build(data_dir: Path, jobs: SourceJobs) -> Awaitable[App]:
    return build_app(data_dir, jobs, page_counter=PdfPageCounter())  # as the web app does: a draft is checked for its length


async def serve(data_dir: Path) -> None:
    async with stdio_server() as (read, write):  # while serving, fd 1 points at stderr, so a stray print cannot reach the protocol
        jobs = new_jobs(data_dir)
        career = await build(data_dir, jobs)
        built_on = career.llm.signature()

        async def current() -> App:
            """The web app changes the active connection in the settings file, and this process only learns it there."""
            nonlocal career, built_on
            if (now := career.llm.signature()) != built_on:
                built_on, career = now, await build(data_dir, jobs)
            return career

        server = career_server(current)
        await server.run(read, write, server.create_initialization_options())
        await jobs.drain()  # a call the client gave up on leaves its job running; it ends before the process does


def main() -> None:
    """Runs on `CAREER_BUDDY_DATA`, or the default data folder, until the client closes stdin."""
    logging.basicConfig(stream=sys.stderr, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("career_buddy").setLevel(os.environ.get("CAREER_BUDDY_LOG_LEVEL", "INFO").upper())
    asyncio.run(serve(Path(os.environ.get("CAREER_BUDDY_DATA") or default_data_dir())))
