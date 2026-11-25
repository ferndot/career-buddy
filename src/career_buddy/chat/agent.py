"""The chat as a small LangGraph graph, model -> tools -> model, streamed as AG-UI events. Stateless: each run is rebuilt from the messages the client
sends, so nothing is kept here. The model asks for tools; the ToolSource answers them. A write tool is never run in the run that proposes it: that run
ends with an AG-UI interrupt per write (shown as a tool call waiting for approval), and the next run runs only the writes whose `resume` entry is
resolved with approved true. Any other write call is answered "Declined by the user."."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from ag_ui.core import (
    BaseEvent,
    Interrupt,
    RunAgentInput,
    RunErrorEvent,
    RunFinishedEvent,
    RunFinishedInterruptOutcome,
    RunStartedEvent,
)
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

from career_buddy.chat.ports import ErrorText, ModelFactory, PromptSource, ToolSource
from career_buddy.chat.rules import can_ask, needs_approval
from career_buddy.chat.transcript import State, events_of, result_event, settle, text_events

STOPPED = "I stopped looking after too many steps. Ask again with a narrower question."


class ChatAgent:
    def __init__(self, model: ModelFactory, error_text: ErrorText) -> None:
        self._model, self._error_text = model, error_text

    async def run(self, input: RunAgentInput, tools: ToolSource, prompt: PromptSource) -> AsyncIterator[BaseEvent]:
        yield RunStartedEvent(thread_id=input.thread_id, run_id=input.run_id)
        chat = self._model().bind_tools(tools.specs())

        async def model(state: State) -> dict[str, Any]:
            return {"messages": [await chat.ainvoke(state["messages"])]}

        pending: list[Interrupt] = []  # the writes this run proposes; when there are any, the run ends after the tools node

        async def call_tools(state: State) -> dict[str, Any]:
            replies = []
            for c in state["messages"][-1].tool_calls:  # type: ignore[union-attr]
                said = await tools.describe(c["name"], c["args"]) if needs_approval(tools, c["name"]) else None
                if said is not None and can_ask(said):
                    pending.append(Interrupt(id=c["id"], reason="tool_call", message=said, tool_call_id=c["id"]))  # no reply: the person's answer is the reply
                else:
                    replies.append(ToolMessage(said or await tools.run(c["name"], c["args"]), tool_call_id=c["id"]))
            return {"messages": replies}

        graph = StateGraph(State)
        graph.add_node("model", model)
        graph.add_node("tools", call_tools)
        graph.add_edge(START, "model")
        graph.add_conditional_edges("model", lambda s: "tools" if s["messages"][-1].tool_calls else END, {"tools": "tools", END: END})  # type: ignore[union-attr]
        graph.add_conditional_edges("tools", lambda s: END if pending else "model", {"model": "model", END: END})
        history, answers = await settle(input, tools)
        for event in answers:
            yield event
        start: State = {"messages": [SystemMessage(await prompt.system()), *history]}
        try:
            async for update in graph.compile().astream(start, {"recursion_limit": 12}, stream_mode="updates"):
                for out in update.values():
                    for message in out["messages"]:
                        for event in events_of(message) if isinstance(message, AIMessage) else [result_event(message.tool_call_id, str(message.content))]:
                            yield event
        except GraphRecursionError:
            for event in text_events(STOPPED):
                yield event
        except Exception as error:  # a client's own errors are many; all of them are "the model did not answer"
            yield RunErrorEvent(message=self._error_text(error))
            return
        outcome = RunFinishedInterruptOutcome(interrupts=pending) if pending else None
        yield RunFinishedEvent(thread_id=input.thread_id, run_id=input.run_id, outcome=outcome)
