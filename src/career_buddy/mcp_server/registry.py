"""The table of tools the server offers. A tool is a name, a description, an argument model and a handler; the server only looks tools up here.

An answer is text, or a file. A text that starts with "Failed:" is an error result, so a client sees a bad call the way the in-app chat does.
A file is one embedded resource with its data in base64.

A tool that is not read-only takes `dry_run`: the registry adds it to the argument model, and the handler then says the change or makes it."""

from __future__ import annotations

import base64
import logging
from collections.abc import Awaitable, Callable, Iterable
from contextvars import ContextVar
from dataclasses import dataclass, field
from urllib.parse import quote

from mcp import types
from pydantic import BaseModel, Field, ValidationError, create_model

from career_buddy.adapters.sources.job_link import JobLinkError
from career_buddy.application.generation import UngroundedDraft
from career_buddy.application.ports import (
    FactNotFound, LLMUnavailable, MissingInputs, NoOriginal, RendererUnavailable, SourceBusy, SourceNotFound, UnreadableDocument,
)
from career_buddy.application.saved_documents import NoSource, SavedDocumentNotFound
from career_buddy.composition import App
from career_buddy.domain.model import InvalidFact

log = logging.getLogger(__name__)

FAILED = "Failed:"
READ_ONLY = types.ToolAnnotations(read_only_hint=True)
SAFE_TEXT = (FactNotFound, InvalidFact, JobLinkError, LLMUnavailable, RendererUnavailable, UngroundedDraft, UnreadableDocument)  # each says what went wrong in words made for the person
NO_TEXT = {  # these carry only a name
    MissingInputs: "Missing required input: {}",
    SourceBusy: "source '{}' is busy: a job is still processing it. Try again when it ends.",
    SourceNotFound: "there is no source called '{}'; list_sources shows them",
    NoOriginal: "source '{}' has no stored original to read again",
    SavedDocumentNotFound: "there is no saved document with the id '{}'; list_saved_documents shows them",
    NoSource: "saved document '{}' was saved before it kept what it was built from, so it cannot be written again",
}
progress: ContextVar[Callable[[str], Awaitable[None]] | None] = ContextVar("progress", default=None)  # set while a call runs whose client asked for progress


@dataclass(frozen=True)
class FileResult:
    data: bytes
    media_type: str
    filename: str


Answer = str | FileResult


@dataclass(frozen=True)
class ToolDef:
    name: str
    description: str
    arguments: type[BaseModel]
    handler: Callable[[App, BaseModel], Awaitable[Answer]]
    annotations: types.ToolAnnotations = field(default_factory=lambda: READ_ONLY)

    @property
    def writes(self) -> bool:
        return self.annotations.read_only_hint is not True

    @property
    def model(self) -> type[BaseModel]:
        """The arguments the client sends: a write tool's own, plus `dry_run`."""
        if not self.writes:
            return self.arguments
        return create_model(self.arguments.__name__, __base__=self.arguments,
                            dry_run=(bool, Field(False, description="Say the change in words and change nothing.")))


class Registry:
    def __init__(self, tools: Iterable[ToolDef]) -> None:
        self._tools = {t.name: t for t in tools}
        self._models = {t.name: t.model for t in self._tools.values()}

    def list(self) -> list[types.Tool]:
        return [types.Tool(name=t.name, description=t.description, input_schema=self._models[t.name].model_json_schema(), annotations=t.annotations)
                for t in self._tools.values()]

    async def call(self, app: App, name: str, arguments: dict[str, object] | None,
                   report: Callable[[str], Awaitable[None]] | None = None) -> types.CallToolResult:
        """`report` sends one progress message to the client; a handler of a long job reads it from `progress`."""
        tool = self._tools.get(name)
        token = progress.set(report)
        try:
            answer = f"{FAILED} there is no tool called {name}" if tool is None else await self._run(app, tool, arguments or {})
        finally:
            progress.reset(token)
        if isinstance(answer, FileResult):
            blob = types.BlobResourceContents(uri=f"file:///{quote(answer.filename)}", mime_type=answer.media_type, blob=base64.b64encode(answer.data).decode())
            return types.CallToolResult(content=[types.EmbeddedResource(resource=blob)])
        return types.CallToolResult(content=[types.TextContent(text=answer)], is_error=answer.startswith(FAILED))

    async def _run(self, app: App, tool: ToolDef, arguments: dict[str, object]) -> Answer:
        """Catches up with the log, then runs the handler. Only errors with a safe text are shown; any other gets a generic line."""
        try:
            await app.refresh()  # other processes may have appended events since the last call
            return await tool.handler(app, self._models[tool.name].model_validate(arguments))
        except ValidationError as error:
            return f"{FAILED} " + "; ".join(e["msg"] for e in error.errors())
        except SAFE_TEXT as error:
            return f"{FAILED} {error}"
        except tuple(NO_TEXT) as error:
            return f"{FAILED} {NO_TEXT[type(error)].format(error)}"
        except Exception:
            log.exception("Tool %s failed", tool.name)
            return f"{FAILED} the tool hit an unexpected error. Try again."
