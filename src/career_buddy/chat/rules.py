"""The approval rules: a write is never run in the run that proposes it, and an unanswered write is declined."""

from __future__ import annotations

from ag_ui.core import RunAgentInput

from career_buddy.chat.ports import ToolSource

DECLINED = "Declined by the user."
FAILED = "Failed:"


def needs_approval(tools: ToolSource, name: str) -> bool:
    return name in tools.writes()


def can_ask(said: str) -> bool:
    """Whether a `describe` answer is a change to put to the person; a failure goes back to the model instead."""
    return not said.startswith(FAILED)


def approved(input: RunAgentInput) -> set[str]:
    """The tool call ids the client's `resume` entries resolved with approved true."""
    return {r.interrupt_id for r in input.resume or [] if r.status == "resolved" and isinstance(r.payload, dict) and r.payload.get("approved") is True}
