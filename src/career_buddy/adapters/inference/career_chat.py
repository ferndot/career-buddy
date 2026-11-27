"""The career chat: the generic chat package with the career prompt and model plugged in. Its tools are the career MCP server's, over an in-memory session
that lives as long as one run. The prompt lives in prompts/."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

from ag_ui.core import BaseEvent, RunAgentInput
from langchain_core.language_models import BaseChatModel
from mcp.server import Server

from career_buddy.adapters.inference.errors import model_unavailable
from career_buddy.adapters.inference.mcp_tools import McpTools
from career_buddy.application.chat_context import screen_line
from career_buddy.chat import ChatAgent

PROMPT = (Path(__file__).parent / "prompts" / "career_chat_v2.txt").read_text(encoding="utf-8")


class CareerPrompt:
    """The career prompt, then what the chat knows before its first tool call: the screen line when there is one, and the server's overview."""

    def __init__(self, tools: McpTools, screen: str | None = None) -> None:
        self._tools, self._screen = tools, screen

    async def system(self) -> str:
        screen = f"\n{self._screen}" if self._screen else ""
        return f"{PROMPT.rstrip()}{screen}\n{await self._tools.run('get_overview', {})}"


class CareerChat:
    def __init__(self, model: BaseChatModel) -> None:
        self._agent = ChatAgent(lambda: model, lambda error: str(model_unavailable(error)))

    async def run(self, input: RunAgentInput, server: Server) -> AsyncIterator[BaseEvent]:
        props = input.forwarded_props
        screen = screen_line(props.get("route") if isinstance(props, dict) else None)
        async with McpTools.open(server) as tools:
            async for event in self._agent.run(input, tools, CareerPrompt(tools, screen)):
                yield event
