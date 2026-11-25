"""The document tools: preview, check and render a template, export the resume, suggest rewordings, write a draft and review a posting.
Each answers with the JSON of the web route of the same name. A file answers as an embedded resource; markdown and html answer as text."""

from __future__ import annotations

import json
from collections.abc import Awaitable
from dataclasses import asdict
from typing import Any, TypeVar

from mcp import types
from pydantic import BaseModel

from career_buddy.application.documents import Rendered, checked
from career_buddy.application.generation import NO_MODEL
from career_buddy.application.ports import LLMUnavailable
from career_buddy.composition import App
from career_buddy.domain.document import Style
from career_buddy.domain.model import InvalidFact
from career_buddy.mcp_server.registry import Answer, FileResult, ToolDef
from career_buddy.web.requests import DocumentRequest, GenerateRequest, PreviewRequest, SuggestRequest, TailorRequest

RESUME = "resume-classic"  # the template `GET /api/resume/{format}` uses
READS_MODEL = types.ToolAnnotations(read_only_hint=True, open_world_hint=True)
WRITES_WITH_MODEL = types.ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True)  # keeps nothing: it is the model's call that makes it open
T = TypeVar("T")


class Posting(BaseModel):
    job_text: str


class ResumeFormat(BaseModel):
    format: str = "markdown"


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


async def _documents(body: TailorRequest, call: Awaitable[T]) -> T:
    """Awaits `call`, and says an unknown template or format in words, as the web routes do."""
    try:
        return await call
    except KeyError as error:
        kind = "template" if error.args[0] == body.template else "format"
        raise InvalidFact(f"Unknown {kind}: {error.args[0]}") from error


def _delivered(out: Rendered) -> Answer:
    """Text for a text format, otherwise the file."""
    return out.data.decode("utf-8") if out.media_type.startswith("text/") else FileResult(out.data, out.media_type, out.filename)


async def _preview(app: App, args: PreviewRequest) -> str:
    return _json((await _documents(args, app.documents.preview(args.template, args.options, args.format))).json())


async def _check(app: App, args: DocumentRequest) -> str:
    return _json(checked(await _documents(args, app.documents.check(args.template, args.format, args.style, args.options))))


async def _render(app: App, args: DocumentRequest) -> Answer:
    return _delivered(await _documents(args, app.documents.render(args.template, args.format, args.style, args.options)))


async def _export_resume(app: App, args: ResumeFormat) -> Answer:
    body = DocumentRequest(template=RESUME, format=args.format)
    return _delivered(await _documents(body, app.documents.render(body.template, body.format)))


async def _suggest(app: App, args: SuggestRequest) -> str:
    return _json(asdict(await _documents(args, app.documents.suggest(args.template, args.options))))


async def _generate(app: App, args: Any) -> str:
    if args.dry_run:
        await _documents(args, app.documents.tailored(args.template, args.options))  # an unknown template, a missing input
        if app.llm.inference() is None:
            raise LLMUnavailable(NO_MODEL)
        return f"Write a draft with template '{args.template}' from your facts, with the model. Nothing is saved."
    draft = await _documents(args, app.generation.generate(args.template, args.options, args.instructions, args.pinned, args.resume_pages,
                                                           args.template_instructions, Style(args.font, args.paper)))
    return _json(draft.json())


async def _analyze_fit(app: App, args: Posting) -> str:
    return _json(await app.queries.fit(args.job_text))


DOCUMENT_TOOLS = [
    ToolDef("preview_document", "Preview a resume or letter from the facts, tailored to a job text: its lines, the match with the job, and the ATS check of the format.",
            PreviewRequest, _preview),
    ToolDef("check_document", "Run the ATS check on a document as it would be rendered in a format: whether it passes, and each issue.", DocumentRequest, _check),
    ToolDef("render_document", "Render a resume or letter in a format. A docx or pdf comes back as a file; markdown or html as text.", DocumentRequest, _render),
    ToolDef("export_resume", "Export the whole resume in a format. Markdown (the default) and html come back as text.", ResumeFormat, _export_resume),
    ToolDef("suggest_rewordings", "Ask the model for a better wording of each bullet the document shows, for a job text. Only wordings that keep to the facts come back.",
            SuggestRequest, _suggest, READS_MODEL),
    ToolDef("generate_document", "Have the model write a draft of a resume or letter from the facts, each text with the facts it cites. The draft is returned, not saved.",
            GenerateRequest, _generate, WRITES_WITH_MODEL),
    ToolDef("analyze_fit", "Have the model review a job posting: what it requires, and which of its terms none of your facts cover.", Posting, _analyze_fit, READS_MODEL),
]
