"""The career chat: the generic chat package with the career tools, prompt and model plugged in. The prompt lives in prompts/."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from ag_ui.core import BaseEvent, RunAgentInput
from langchain_core.language_models import BaseChatModel

from career_buddy.adapters.inference.career_fields import field_guide
from career_buddy.adapters.inference.errors import model_unavailable
from career_buddy.application.chat_tools import WRITES, ChatTools, specs
from career_buddy.chat import ChatAgent

PROMPT = (Path(__file__).parent / "prompts" / "career_chat_v1.txt").read_text(encoding="utf-8").replace("{fields}", field_guide())


class CareerTools:
    """ChatTools as the chat's tool source, with edit_fact told each kind's fields from the career schema."""

    def __init__(self, tools: ChatTools) -> None:
        self._tools = tools

    def specs(self) -> list[dict[str, Any]]:
        return [{**s, "function": {**s["function"], "description": f"{s['function']['description']} Fields: {field_guide()}."}} if s["function"]["name"] == "edit_fact" else s for s in specs()]

    def writes(self) -> frozenset[str]:
        return frozenset(WRITES)

    async def run(self, name: str, arguments: dict[str, Any]) -> str:
        return await self._tools.run(name, arguments)

    async def describe(self, name: str, arguments: dict[str, Any]) -> str:
        return await self._tools.describe(name, arguments)

    async def apply(self, name: str, arguments: dict[str, Any]) -> str:
        return await self._tools.apply(name, arguments)


class CareerPrompt:
    """The career prompt, then what the chat knows before its first tool call."""

    def __init__(self, tools: ChatTools) -> None:
        self._tools = tools

    async def system(self) -> str:
        return f"{PROMPT.rstrip()}\n{await self._tools.context()}"


class CareerChat:
    def __init__(self, model: BaseChatModel) -> None:
        self._agent = ChatAgent(lambda: model, lambda error: str(model_unavailable(error)))

    def run(self, input: RunAgentInput, tools: ChatTools) -> AsyncIterator[BaseEvent]:
        return self._agent.run(input, CareerTools(tools), CareerPrompt(tools))
