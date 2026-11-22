"""The read tools for facts. The five the in-app chat has run through `ChatTools`, so a client gets the chat's text; the rest answer from the same
services as the web routes."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from career_buddy.application.chat_tools import TOOLS, NoArguments
from career_buddy.application.documents import template_catalog
from career_buddy.composition import App
from career_buddy.mcp_server.registry import ToolDef

CHAT_READS = ("find_facts", "get_position", "list_skills", "get_relationships", "list_merges")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _from_chat(name: str) -> ToolDef:
    description, arguments = TOOLS[name]
    return ToolDef(name, description, arguments, lambda app, args: app.chat_tools.run(name, args.model_dump(mode="json")))


async def _overview(app: App, _: object) -> str:
    return await app.chat_tools.context()  # text for the model, not JSON: there is no web route for it


async def _graph(app: App, _: object) -> str:
    return _json(await app.queries.graph())


async def _profile(app: App, _: object) -> str:
    return _json(asdict(await app.queries.profile()))


async def _duplicates(app: App, _: object) -> str:
    return _json(await app.queries.duplicates())


async def _templates(app: App, _: object) -> str:
    return _json(template_catalog(app.documents.formats))


FACT_TOOLS = [
    *(_from_chat(name) for name in CHAT_READS),
    ToolDef("get_overview", "Who the person is, how many facts of each kind there are, and each position with its id. A good first call.", NoArguments, _overview),
    ToolDef("get_graph", "Every fact as a node and every link between facts as an edge.", NoArguments, _graph),
    ToolDef("get_profile", "The person's profile as the resume is built from it: name, positions with their achievements, education and skills.", NoArguments, _profile),
    ToolDef("list_duplicates", "List pairs of facts that look like duplicates, with the fact a merge would keep.", NoArguments, _duplicates),
    ToolDef("list_templates", "List the resume and cover letter templates, the inputs each needs and the file formats they come in.", NoArguments, _templates),
]
