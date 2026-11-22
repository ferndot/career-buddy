"""The career MCP server over stdio. Nothing may write to stdout here: it carries the protocol, so logs go to stderr."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from collections.abc import Callable
from pathlib import Path

from mcp import types
from mcp.server import Server, ServerRequestContext
from mcp.server.stdio import stdio_server

from career_buddy.composition import App, build_app, new_jobs
from career_buddy.mcp_server.fact_tools import FACT_TOOLS
from career_buddy.mcp_server.fact_writes import FACT_WRITES
from career_buddy.mcp_server.registry import Registry
from career_buddy.paths import default_data_dir

TOOLS = Registry([*FACT_TOOLS, *FACT_WRITES])


def career_server(app: Callable[[], App]) -> Server:
    """The server over `app()`, read at each call so a rebuilt App is used at once."""

    async def list_tools(ctx: ServerRequestContext, params: types.PaginatedRequestParams | None) -> types.ListToolsResult:
        return types.ListToolsResult(tools=TOOLS.list())

    async def call_tool(ctx: ServerRequestContext, params: types.CallToolRequestParams) -> types.CallToolResult:
        return await TOOLS.call(app(), params.name, params.arguments)

    return Server("career-buddy", on_list_tools=list_tools, on_call_tool=call_tool)


async def serve(data_dir: Path) -> None:
    async with stdio_server() as (read, write):  # while serving, fd 1 points at stderr, so a stray print cannot reach the protocol
        career = await build_app(data_dir, new_jobs(data_dir))
        server = career_server(lambda: career)
        await server.run(read, write, server.create_initialization_options())


def main() -> None:
    """Runs on `CAREER_BUDDY_DATA`, or the default data folder, until the client closes stdin."""
    logging.basicConfig(stream=sys.stderr, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("career_buddy").setLevel(os.environ.get("CAREER_BUDDY_LOG_LEVEL", "INFO").upper())
    asyncio.run(serve(Path(os.environ.get("CAREER_BUDDY_DATA") or default_data_dir())))
