"""The saved-document tools: list, read, download, save, write again and delete.
Each answers with the JSON of the web route of the same name. A file answers as an embedded resource; a txt as text.
A change says what it does first (`dry_run`), then does it and answers `Changed:` with the same words."""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, Field, TypeAdapter

from career_buddy.application.chat_tools import NoArguments
from career_buddy.application.generation import NO_MODEL
from career_buddy.application.ports import LLMUnavailable
from career_buddy.application.saved_documents import NoSource, document_name
from career_buddy.composition import App
from career_buddy.domain.model import InvalidFact
from career_buddy.domain.templates import get_template
from career_buddy.domain.written import Section, WrittenDocument
from career_buddy.mcp_server.document_tools import WRITES_WITH_MODEL, delivered
from career_buddy.mcp_server.fact_writes import ADDS, CHANGES
from career_buddy.mcp_server.registry import Answer, ToolDef
from career_buddy.web.requests import SaveRequest
from career_buddy.web.saved_document_routes import RegenerateRequest, content_of, listed


class SavedId(BaseModel):
    id: str


class Download(SavedId):
    format: Literal["docx", "pdf", "txt"] | None = None


class Save(SaveRequest):
    # Loose here, checked as the web route checks it: the schema of a section would put a field named like a secret in every tool listing.
    sections: list[dict[str, Any]] = Field([], max_length=12, description="The sections of a draft from generate_document, to save the text it wrote.")  # type: ignore[assignment]

    @property
    def written(self) -> WrittenDocument | None:
        return WrittenDocument(sections=tuple(TypeAdapter(list[Section]).validate_python(self.sections))) if self.sections else None


class Regenerate(RegenerateRequest, SavedId):
    pass


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _changed(said: str, dry_run: bool, *after: str) -> str:
    return said if dry_run else "\n".join([f"Changed: {said}", *after])


async def _list(app: App, args: NoArguments) -> str:
    return _json([listed(meta) for meta in app.saved.list()])


async def _get(app: App, args: SavedId) -> str:
    return _json(await content_of(app.saved, args.id))


async def _download(app: App, args: Download) -> Answer:
    return delivered(await app.saved.download(args.id, args.format))


async def _save(app: App, args: Any) -> str:
    try:
        template = get_template(args.template)
    except KeyError as error:
        raise InvalidFact(f"Unknown template: {args.template}") from error
    label = args.label.strip() or document_name(args.job_title, args.company, template.label)[0]
    said = f"Save a document named '{label}' from template '{args.template}'"
    if args.dry_run:
        return said
    meta = await app.saved.save(args.template, args.style, args.options, args.label, args.written, args.instructions, args.resume_pages,
                                args.template_instructions, args.job_title, args.company, args.job_url)
    return _changed(said, False, _json(listed(meta)))


async def _regenerate(app: App, args: Any) -> str:
    kept = app.saved.content(args.id)
    if kept.source is None:
        raise NoSource(args.id)
    if app.llm.inference() is None:
        raise LLMUnavailable(NO_MODEL)
    said = f"Write the text of saved document '{kept.meta.label}' again from your facts, with the model. Text you wrote yourself is kept."
    if args.dry_run:
        return said
    draft = await app.saved.regenerate(args.id, args.instructions, args.resume_pages)
    return _changed(said, False, _json(draft.json()))


async def _delete(app: App, args: Any) -> str:
    said = f"Delete saved document '{app.saved.content(args.id).meta.label}'. This cannot be undone."
    if not args.dry_run:
        app.saved.delete(args.id)
    return _changed(said, args.dry_run)


SAVED_TOOLS = [
    ToolDef("list_saved_documents", "List the saved documents, newest first: id, label, template, file name, when it was saved and its ATS issues.", NoArguments, _list),
    ToolDef("get_saved_document", "Read a saved document: its layout, your own wording, the model's text, what it was built from and the text of each slot as it reads now.", SavedId, _get),
    ToolDef("download_saved_document", "Download a saved document as docx (the default) or pdf, which come back as a file, or as txt, which comes back as text.", Download, _download),
    ToolDef("save_document", "Save a resume or letter, built from your facts, with the documents you keep. Its text is found again at each download.", Save, _save, ADDS),
    ToolDef("regenerate_saved_document", "Have the model write the text of a saved document again from your facts. Text you wrote yourself in it is kept.",
            Regenerate, _regenerate, WRITES_WITH_MODEL),
    ToolDef("delete_saved_document", "Delete a saved document for good.", SavedId, _delete, CHANGES),
]
