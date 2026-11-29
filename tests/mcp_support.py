"""A synchronous MCP client for tests. It starts the career server as its own process and talks to it over stdio, as an AI client does."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path

from anyio.from_thread import BlockingPortal, start_blocking_portal
from mcp import Client, StdioServerParameters, types
from mcp.client.stdio import stdio_client

from career_buddy.composition import App, build_app, new_jobs
from career_buddy.mcp_server.server import career_server

CLI = ["-c", "from career_buddy import main; main()", "mcp"]  # what the `career-buddy mcp` command runs
MODULE = ["-m", "career_buddy.mcp_server"]
STARTUP_TIMEOUT_SECONDS = 60  # the server imports the whole app before it answers


class McpClient:
    def __init__(self, portal: BlockingPortal, client: Client) -> None:
        self._portal, self._client = portal, client

    def tools(self) -> list[types.Tool]:
        return self._portal.call(self._client.list_tools).tools

    def call(self, name: str, **arguments: object) -> types.CallToolResult:
        return self._portal.call(partial(self._client.call_tool, name, arguments))

    def call_within(self, seconds: float, name: str, **arguments: object) -> types.CallToolResult:
        """One call that gives up after `seconds`, as a client does that loses patience: it raises MCPError."""
        return self._portal.call(partial(self._client.call_tool, name, arguments, read_timeout_seconds=seconds))

    def call_with_progress(self, name: str, **arguments: object) -> tuple[types.CallToolResult, list[str]]:
        """The answer, and the message of each progress notification the server sent while it worked."""
        messages: list[str] = []

        async def collect(progress: float, total: float | None, message: str | None) -> None:
            messages.append(message or "")

        return self._portal.call(partial(self._client.call_tool, name, arguments, progress_callback=collect)), messages

    def text(self, name: str, **arguments: object) -> str:
        """The text of the answer to one tool call."""
        return self.call(name, **arguments).content[0].text  # type: ignore[union-attr]


@contextmanager
def career_mcp(data_dir: Path, command: list[str] = CLI) -> Iterator[McpClient]:
    """The server on `data_dir`. Its environment is given whole: a keychain of the real user must never be reached from a test."""
    server = StdioServerParameters(command=sys.executable, args=command,
                                   env={"CAREER_BUDDY_DATA": str(data_dir), "CAREER_BUDDY_KEY_STORE": "file"})
    with start_blocking_portal() as portal:
        # the original stderr: mutmut closes the stream `sys.stderr` was while it runs the tests, and the default is bound at import
        transport = stdio_client(server, errlog=sys.__stderr__)
        with portal.wrap_async_context_manager(Client(transport, read_timeout_seconds=STARTUP_TIMEOUT_SECONDS)) as client:
            yield McpClient(portal, client)


@contextmanager
def career_in_process(data_dir: Path, **app_options: object) -> Iterator[McpClient]:
    """The server in this process, over an App built with `app_options` (a job fetcher on a faked transport, say)."""
    with start_blocking_portal() as portal:
        app = portal.call(partial(build_app, data_dir, new_jobs(data_dir), **app_options))
        async def current() -> App:
            return app

        with portal.wrap_async_context_manager(Client(career_server(current))) as client:
            yield McpClient(portal, client)
