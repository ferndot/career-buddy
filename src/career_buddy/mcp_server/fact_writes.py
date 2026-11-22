"""The write tools for facts. Seven run through `ChatTools.describe` and `apply`, so a client reads the words the in-app chat shows for approval.
`dismiss_duplicate` has no chat tool, so it asks EditService itself."""

from __future__ import annotations

from typing import Any

from mcp import types
from pydantic import BaseModel

from career_buddy.adapters.inference.career_fields import field_guide
from career_buddy.application.chat_tools import TOOLS
from career_buddy.application.ports import FactNotFound
from career_buddy.composition import App
from career_buddy.domain.model import InvalidFact
from career_buddy.mcp_server.registry import ToolDef

ADDS = types.ToolAnnotations(read_only_hint=False, destructive_hint=False)  # set outright: a client takes a missing hint as destructive
CHANGES = types.ToolAnnotations(read_only_hint=False, destructive_hint=True)
REPEATABLE = types.ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True)


class DismissDuplicate(BaseModel):
    a_id: str
    b_id: str


async def _title(app: App, fact_id: str) -> str:
    found = next((f for f in await app.queries.facts(None) if f["id"] == fact_id), None)
    if found is None:
        raise FactNotFound(f"no fact has the id {fact_id}")
    return f"{found['kind']} '{found['title']}'"  # type: ignore[index]


async def _describe_dismiss(app: App, args: DismissDuplicate) -> str:
    if args.a_id == args.b_id:
        raise InvalidFact("A fact is not a duplicate of itself")
    return f"Stop suggesting {await _title(app, args.a_id)} and {await _title(app, args.b_id)} as duplicates"


async def _dismiss(app: App, args: Any) -> str:
    said = await _describe_dismiss(app, args)
    if not args.dry_run:
        await app.edits.dismiss(args.a_id, args.b_id)
    return said if args.dry_run else f"Changed: {said}"


def _from_chat(name: str, annotations: types.ToolAnnotations) -> ToolDef:
    description, arguments = TOOLS[name]
    if name == "edit_fact":
        description += f" Fields: {field_guide()}."

    async def handler(app: App, args: Any) -> str:
        say = app.chat_tools.describe if args.dry_run else app.chat_tools.apply
        return await say(name, args.model_dump(mode="json", exclude={"dry_run"}))

    return ToolDef(name, description, arguments, handler, annotations)


FACT_WRITES = [
    _from_chat("add_fact", ADDS),
    _from_chat("add_relationship", ADDS),
    ToolDef("dismiss_duplicate", "Record that two facts are not the same, so they are no longer suggested as duplicates.", DismissDuplicate, _dismiss, REPEATABLE),
    _from_chat("edit_fact", CHANGES),
    _from_chat("delete_fact", CHANGES),
    _from_chat("merge_facts", CHANGES),
    _from_chat("unmerge_fact", CHANGES),
    _from_chat("remove_relationship", CHANGES),
]
