"""What the chat needs from the app that uses it. The app implements these; nothing here knows what the tools are for."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from langchain_core.language_models import BaseChatModel

ModelFactory = Callable[[], BaseChatModel]  # called once per run, so a changed connection is picked up
ErrorText = Callable[[Exception], str]  # the words for a run whose model did not answer


class ToolSource(Protocol):
    def specs(self) -> list[dict[str, Any]]:
        """The tools as an OpenAI-style tool list."""
        ...

    def writes(self) -> frozenset[str]:
        """The tools that change something. They run only through `apply`, after the person approved what `describe` said."""
        ...

    async def run(self, name: str, arguments: dict[str, Any]) -> str:
        """A read tool's answer; "Failed: ..." when the call is bad."""
        ...

    async def describe(self, name: str, arguments: dict[str, Any]) -> str:
        """What a write tool would do, in words, for the approval card; "Failed: ..." when it cannot be done."""
        ...

    async def apply(self, name: str, arguments: dict[str, Any]) -> str:
        """Runs a write tool the person approved."""
        ...


class PromptSource(Protocol):
    async def system(self) -> str:
        """The system message for one run."""
        ...
