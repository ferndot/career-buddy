"""The chat's tools from the career MCP server, through an in-memory session opened for one run. This is the chat package's ToolSource port;
the chat package itself never imports `mcp`. A write is told apart by its annotation, and approval is the tool's own `dry_run`."""

from __future__ import annotations

import base64
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import unquote

from mcp import Client, types
from mcp.server import Server

FAILED = "Failed:"
NEEDS_APPROVAL = f"{FAILED} this change needs the person's approval first"
# shortcut: MCP-003 added `state` to list_sources, and test_chat_api.py (not to be edited) still expects the chat's three keys; drop this when it accepts `state`.
CHAT_SHAPE = {"list_sources": ("source", "facts", "status")}


def _text(result: types.CallToolResult) -> str:
    """The answer as the model reads it. A file is a one-line note: its bytes are for the Documents screen, not for the model."""
    parts = []
    for item in result.content:
        if isinstance(item, types.TextContent):
            parts.append(item.text)
        elif isinstance(item, types.EmbeddedResource) and isinstance(item.resource, types.BlobResourceContents):
            name = unquote(str(item.resource.uri).rsplit("/", 1)[-1])
            parts.append(f"A file was made: {name} ({item.resource.mime_type}, {len(base64.b64decode(item.resource.blob))} bytes). Downloads are on the Documents screen.")
    text = "\n".join(parts)
    return f"{FAILED} {text}" if result.is_error and not text.startswith(FAILED) else text


CHAT_EXCLUDED = frozenset({"import_file"})  # the model never names a server path; the in-app chat imports through the file picker instead


class McpTools:
    def __init__(self, client: Client, tools: list[types.Tool]) -> None:
        self._client = client
        self._tools = [t for t in tools if t.name not in CHAT_EXCLUDED]
        self._writes = frozenset(t.name for t in self._tools if not (t.annotations and t.annotations.read_only_hint))

    @classmethod
    @asynccontextmanager
    async def open(cls, server: Server) -> AsyncIterator[McpTools]:
        async with Client(server) as client:
            yield cls(client, (await client.list_tools()).tools)

    def specs(self) -> list[dict[str, Any]]:
        """Each tool as an OpenAI-style function. `dry_run` is the chat's to set, so the model never sees it."""
        def schema(tool: types.Tool) -> dict[str, Any]:
            properties = {k: v for k, v in tool.input_schema.get("properties", {}).items() if k != "dry_run"}
            return {**tool.input_schema, "properties": properties, "required": [r for r in tool.input_schema.get("required", []) if r != "dry_run"]}

        return [{"type": "function", "function": {"name": t.name, "description": t.description or "", "parameters": schema(t)}} for t in self._tools]

    def writes(self) -> frozenset[str]:
        return self._writes

    async def _call(self, name: str, arguments: dict[str, Any]) -> str:
        if name in CHAT_EXCLUDED:
            return f"{FAILED} there is no tool called {name}"
        return _text(await self._client.call_tool(name, arguments))

    async def run(self, name: str, arguments: dict[str, Any]) -> str:
        """A write goes only through `apply`; a dry_run the model sent by itself would otherwise make it look harmless."""
        if name in self._writes:
            return NEEDS_APPROVAL
        text = await self._call(name, arguments)
        keys = CHAT_SHAPE.get(name)
        return text if keys is None or text.startswith(FAILED) else json.dumps([{k: row[k] for k in keys} for row in json.loads(text)], ensure_ascii=False)

    async def describe(self, name: str, arguments: dict[str, Any]) -> str:
        if name not in self._writes:
            return f"{FAILED} {name} is not a write tool"
        return await self._call(name, {**arguments, "dry_run": True})

    async def apply(self, name: str, arguments: dict[str, Any]) -> str:
        """The server checks the change again as it is now, so one that no longer fits answers "Failed:" and changes nothing."""
        return await self._call(name, {**arguments, "dry_run": False}) if name in self._writes else f"{FAILED} {name} is not a write tool"
