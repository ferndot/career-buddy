"""The client's messages as the model reads them, the AG-UI events of the model's replies, and the answers to writes the client left open."""

from __future__ import annotations

import json
import uuid
from typing import Annotated, Any, TypedDict

from ag_ui.core import (
    AssistantMessage,
    BaseEvent,
    RunAgentInput,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
    ToolCallArgsEvent,
    ToolCallEndEvent,
    ToolCallResultEvent,
    ToolCallStartEvent,
    ToolMessage as AgUiToolMessage,
    UserMessage,
)
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage
from langgraph.graph.message import add_messages

from career_buddy.chat.ports import ToolSource
from career_buddy.chat.rules import DECLINED, approved, needs_approval


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]


def to_langchain(messages: list[Any]) -> list[AnyMessage]:
    """The client's transcript as the model reads it: user and assistant turns, the assistant's tool calls and their results. Anything else is dropped."""
    out: list[AnyMessage] = []
    for m in messages:
        if isinstance(m, UserMessage) and isinstance(m.content, str):
            out.append(HumanMessage(m.content))
        elif isinstance(m, AssistantMessage):
            calls = [{"id": c.id, "name": c.function.name, "args": json.loads(c.function.arguments or "{}")} for c in m.tool_calls or []]
            out.append(AIMessage(m.content or "", tool_calls=calls))
        elif isinstance(m, AgUiToolMessage):
            out.append(ToolMessage(m.content, tool_call_id=m.tool_call_id))
    return out


def result_event(tool_call_id: str, content: str) -> ToolCallResultEvent:
    return ToolCallResultEvent(message_id=str(uuid.uuid4()), tool_call_id=tool_call_id, content=content, role="tool")


async def settle(input: RunAgentInput, tools: ToolSource) -> tuple[list[AnyMessage], list[BaseEvent]]:
    """The transcript for the model, with every write call the client left open answered: run if the last assistant message's call has a resume entry that
    is resolved with approved true, declined otherwise. Returns the messages and the TOOL_CALL_RESULT events of the writes that were answered here."""
    answered = {m.tool_call_id for m in input.messages if isinstance(m, AgUiToolMessage)}
    yes = approved(input)
    last = max((i for i, m in enumerate(input.messages) if isinstance(m, AssistantMessage)), default=-1)
    out: list[AnyMessage] = []
    events: list[BaseEvent] = []
    for i, m in enumerate(input.messages):
        out += to_langchain([m])
        for c in (m.tool_calls or []) if isinstance(m, AssistantMessage) else []:
            if not needs_approval(tools, c.function.name) or c.id in answered:
                continue
            args = json.loads(c.function.arguments or "{}")
            result = await tools.apply(c.function.name, args) if i == last and c.id in yes else DECLINED
            out.append(ToolMessage(result, tool_call_id=c.id))
            events.append(result_event(c.id, result))
    return out, events


def text_events(text: str) -> list[BaseEvent]:
    mid = str(uuid.uuid4())
    return [TextMessageStartEvent(message_id=mid, role="assistant"), TextMessageContentEvent(message_id=mid, delta=text), TextMessageEndEvent(message_id=mid)]


def events_of(message: AIMessage) -> list[BaseEvent]:
    """One model reply as AG-UI events: its text whole (no token streaming), then each tool call it makes."""
    events = text_events(str(message.content)) if message.content else []
    for c in message.tool_calls:
        events += [ToolCallStartEvent(tool_call_id=c["id"], tool_call_name=c["name"]), ToolCallArgsEvent(tool_call_id=c["id"], delta=json.dumps(c["args"])), ToolCallEndEvent(tool_call_id=c["id"])]
    return events
