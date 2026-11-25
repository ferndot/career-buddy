"""The writing-settings tools: read, replace the general rules of a document kind, and set the strictness.
The arguments are the web routes' own bodies, so both doors refuse the same kinds, levels and rule counts, and the views are the routes' too.
A change says what it does first (`dry_run`), then does it and answers `Changed:` with the same words."""

from __future__ import annotations

import json
from typing import Any

from mcp import types
from pydantic import BaseModel, Field

from career_buddy.application.chat_tools import NoArguments
from career_buddy.composition import App
from career_buddy.domain.writing_rules import DEFAULT_RULES
from career_buddy.mcp_server.fact_writes import REPEATABLE
from career_buddy.mcp_server.registry import ToolDef
from career_buddy.web.writing_routes import Kind, RulesBody, StrictnessBody, rules_view, strictness_view

REPLACES = types.ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True)  # the rules it replaces are gone


class SetRules(RulesBody):
    kind: Kind = Field(description="The document kind the rules are for.")


def rules_change_words(kind: str, rules: list[str]) -> str:
    """What replacing the rules of `kind` does; an empty list brings the defaults back."""
    head, shown = (f"Replace the {kind} rules with", rules) if rules else (f"Reset the {kind} rules to the defaults", DEFAULT_RULES[kind])  # type: ignore[index]
    return "\n".join([f"{head}:", *(f"- {rule}" for rule in shown)])


def _changed(said: str, dry_run: bool) -> str:
    return said if dry_run else f"Changed: {said}"


async def _get(app: App, args: NoArguments) -> str:
    return json.dumps({"rules": {kind: rules_view(app.rules, kind) for kind in DEFAULT_RULES},  # type: ignore[arg-type]
                       "strictness": strictness_view(app.rules)}, ensure_ascii=False)


async def _set_rules(app: App, args: Any) -> str:
    if not args.dry_run:
        app.rules.save(args.kind, args.rules)
    return _changed(rules_change_words(args.kind, args.rules), args.dry_run)


async def _set_strictness(app: App, args: Any) -> str:
    if not args.dry_run:
        app.rules.set_strictness(args.strictness)
    return _changed(f"Set the strictness to {args.strictness}", args.dry_run)


WRITING_TOOLS = [
    ToolDef("get_writing_settings", "Read the general writing rules of each document kind (resume, letter), whether they are your own or the defaults, and the strictness level.",
            NoArguments, _get),
    ToolDef("set_writing_rules", "Replace the general writing rules of one document kind with your own. An empty list brings the defaults back.", SetRules, _set_rules, REPLACES),
    ToolDef("set_strictness", "Set how closely written text must follow your facts: strict, balanced or loose.", StrictnessBody, _set_strictness, REPEATABLE),
]
