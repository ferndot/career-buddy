"""The table of tools the server offers. A tool is a name, a description, an argument model and a handler; the server only looks tools up here.

An answer is text. A text that starts with "Failed:" is an error result, so a client sees a bad call the way the in-app chat does."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass

from mcp import types
from pydantic import BaseModel, ValidationError

from career_buddy.application.ports import FactNotFound, SourceBusy
from career_buddy.composition import App
from career_buddy.domain.model import InvalidFact

log = logging.getLogger(__name__)

FAILED = "Failed:"
READ_ONLY = types.ToolAnnotations(read_only_hint=True)


@dataclass(frozen=True)
class ToolDef:
    name: str
    description: str
    arguments: type[BaseModel]
    handler: Callable[[App, BaseModel], Awaitable[str]]


class Registry:
    def __init__(self, tools: Iterable[ToolDef]) -> None:
        self._tools = {t.name: t for t in tools}

    def list(self) -> list[types.Tool]:
        return [types.Tool(name=t.name, description=t.description, input_schema=t.arguments.model_json_schema(), annotations=READ_ONLY)
                for t in self._tools.values()]

    async def call(self, app: App, name: str, arguments: dict[str, object] | None) -> types.CallToolResult:
        tool = self._tools.get(name)
        text = f"{FAILED} there is no tool called {name}" if tool is None else await self._run(app, tool, arguments or {})
        return types.CallToolResult(content=[types.TextContent(text=text)], is_error=text.startswith(FAILED))

    async def _run(self, app: App, tool: ToolDef, arguments: dict[str, object]) -> str:
        """Catches up with the log, then runs the handler. Only errors with a safe text are shown; any other gets a generic line."""
        try:
            await app.refresh()  # other processes may have appended events since the last call
            return await tool.handler(app, tool.arguments.model_validate(arguments))
        except ValidationError as error:
            return f"{FAILED} " + "; ".join(e["msg"] for e in error.errors())
        except (FactNotFound, InvalidFact, SourceBusy) as error:
            return f"{FAILED} {error}"
        except Exception:
            log.exception("Tool %s failed", tool.name)
            return f"{FAILED} the tool hit an unexpected error. Try again."
