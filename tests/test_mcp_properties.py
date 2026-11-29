"""US-0019: generative checks of the pure rules of the tool registry and the chat's approval rules (ADR-0010). They go through the public entry points:
the registry's list and call, and the chat's rule functions over the tool list the real server offers."""

import asyncio
import base64

import pytest
from ag_ui.core import ResumeEntry, RunAgentInput
from hypothesis import given, strategies as st
from mcp import types
from pydantic import BaseModel

from career_buddy.adapters.inference.mcp_tools import McpTools
from career_buddy.application.generation import UngroundedDraft
from career_buddy.application.ports import (
    FactNotFound, LLMUnavailable, MissingInputs, NoOriginal, RendererUnavailable, SourceBusy, SourceNotFound, UnreadableDocument,
)
from career_buddy.application.saved_documents import NoSource, SavedDocumentNotFound
from career_buddy.chat.rules import DECLINED, FAILED, approved, can_ask, needs_approval
from career_buddy.domain.model import InvalidFact
from career_buddy.mcp_server.registry import NO_TEXT, FileResult, Registry, ToolDef, progress
from career_buddy.mcp_server.server import TOOLS

LISTED = TOOLS.list()
HINT = st.sampled_from([None, True, False])
WORDS = st.text(min_size=1, max_size=40).filter(lambda s: s.strip() == s)  # no edge spaces: a name or a message is shown as it was given


class Idle:
    """An app with nothing in it: the registry only asks it to catch up with the log."""

    async def refresh(self) -> None:
        return None


class Args(BaseModel):
    note: str = ""


def one_tool(handler, annotations: types.ToolAnnotations | None = None) -> Registry:  # type: ignore[no-untyped-def]
    return Registry([ToolDef("probe", "A probe.", Args, handler, annotations or types.ToolAnnotations(read_only_hint=True))])


def call(registry: Registry, name: str = "probe", arguments: dict[str, object] | None = None, report=None) -> types.CallToolResult:  # type: ignore[no-untyped-def]
    return asyncio.run(registry.call(Idle(), name, arguments, report))  # type: ignore[arg-type]


def text(result: types.CallToolResult) -> str:
    return result.content[0].text  # type: ignore[union-attr]


def raising(error: Exception):  # type: ignore[no-untyped-def]
    async def handler(app, args):  # type: ignore[no-untyped-def]
        raise error

    return handler


# tool list: schema and annotations

@given(st.sampled_from(LISTED))
def test_every_tool_has_annotations_and_a_write_has_dry_run_while_a_read_lacks_it(tool: types.Tool) -> None:
    assert tool.annotations is not None
    is_read = tool.annotations.read_only_hint is True
    assert ("dry_run" in tool.input_schema.get("properties", {})) is not is_read
    assert not (is_read and tool.annotations.destructive_hint)


@given(HINT, HINT)
def test_dry_run_is_in_the_schema_of_a_tool_exactly_when_it_is_not_read_only(read_only: bool | None, destructive: bool | None) -> None:
    annotations = types.ToolAnnotations(read_only_hint=read_only, destructive_hint=destructive)
    (tool,) = one_tool(raising(RuntimeError()), annotations).list()
    assert ("dry_run" in tool.input_schema["properties"]) is (read_only is not True)
    assert "note" in tool.input_schema["properties"] and tool.annotations == annotations


def test_a_tool_without_annotations_is_a_read() -> None:
    (tool,) = Registry([ToolDef("probe", "A probe.", Args, raising(RuntimeError()))]).list()
    assert tool.annotations.read_only_hint is True and "dry_run" not in tool.input_schema["properties"]  # type: ignore[union-attr]


@given(st.booleans())
def test_a_write_handler_gets_the_dry_run_the_client_sent(flag: bool) -> None:
    async def handler(app, args):  # type: ignore[no-untyped-def]
        return str(args.dry_run)

    result = call(one_tool(handler, types.ToolAnnotations(read_only_hint=False)), arguments={"dry_run": flag})
    assert text(result) == str(flag)
    assert text(call(one_tool(handler, types.ToolAnnotations(read_only_hint=False)))) == "False"


# an answer

@given(WORDS)
def test_any_text_answer_is_an_error_exactly_when_it_starts_with_failed(answer: str) -> None:
    for said in (answer, f"Failed: {answer}"):
        async def say(app, args, said=said):  # type: ignore[no-untyped-def]
            return said

        result = call(one_tool(say))
        assert text(result) == said and result.is_error is said.startswith("Failed:")


@given(st.binary(), st.text(min_size=1, max_size=20))
def test_a_file_answer_is_one_embedded_resource_with_its_bytes(data: bytes, name: str) -> None:
    async def handler(app, args):  # type: ignore[no-untyped-def]
        return FileResult(data, "application/pdf", name)

    result = call(one_tool(handler))
    (item,) = result.content
    assert isinstance(item, types.EmbeddedResource) and not result.is_error
    assert isinstance(item.resource, types.BlobResourceContents) and base64.b64decode(item.resource.blob) == data
    assert item.resource.mime_type == "application/pdf" and str(item.resource.uri).startswith("file:///") and " " not in str(item.resource.uri)


# a failure

@given(WORDS, st.sampled_from([FactNotFound, InvalidFact, LLMUnavailable, RendererUnavailable, UnreadableDocument]))
def test_an_error_with_a_safe_text_is_shown_in_its_own_words(words: str, kind: type[Exception]) -> None:
    result = call(one_tool(raising(kind(words))))
    assert text(result) == f"Failed: {words}" and result.is_error


def test_the_ungrounded_draft_and_the_missing_inputs_are_failures_in_words() -> None:
    assert text(call(one_tool(raising(UngroundedDraft([]))))).startswith("Failed: The model's text did not match")


@given(WORDS, st.sampled_from([MissingInputs, SourceBusy, SourceNotFound, NoOriginal, SavedDocumentNotFound, NoSource]))
def test_an_error_that_carries_a_name_is_told_with_that_name(name: str, kind: type[Exception]) -> None:
    assert kind in NO_TEXT
    result = call(one_tool(raising(kind(name))))
    assert text(result) == f"Failed: {NO_TEXT[kind].format(name)}" and name in text(result) and result.is_error


def test_every_error_that_carries_a_name_has_its_words() -> None:
    assert set(NO_TEXT) == {MissingInputs, SourceBusy, SourceNotFound, NoOriginal, SavedDocumentNotFound, NoSource}


@given(WORDS)
def test_any_other_error_is_a_generic_failure_that_does_not_show_its_text(secret: str) -> None:
    result = call(one_tool(raising(RuntimeError(secret))))
    assert text(result) == "Failed: the tool hit an unexpected error. Try again." and result.is_error


@given(st.text(max_size=40).filter(lambda s: s != "probe"))
def test_a_name_that_is_no_tool_is_a_failure_naming_it(name: str) -> None:
    result = call(one_tool(raising(RuntimeError())), name=name)
    assert text(result) == f"Failed: there is no tool called {name}" and result.is_error


@given(st.one_of(st.integers(), st.lists(st.integers(), max_size=2), st.booleans()))
def test_an_argument_of_the_wrong_kind_is_a_failure_with_the_reason(value: object) -> None:
    async def handler(app, args):  # type: ignore[no-untyped-def]
        return "ran"

    result = call(one_tool(handler), arguments={"note": value})
    assert text(result).startswith("Failed: ") and result.is_error and "ran" not in text(result)


# progress

@given(WORDS)
def test_a_handler_reaches_the_clients_progress_report_only_while_its_call_runs(message: str) -> None:
    sent: list[str] = []

    async def report(line: str) -> None:
        sent.append(line)

    async def handler(app, args):  # type: ignore[no-untyped-def]
        await progress.get()(message)  # type: ignore[misc]
        return "done"

    assert text(call(one_tool(handler), report=report)) == "done" and sent == [message] and progress.get() is None
    assert call(one_tool(raising(RuntimeError())), report=report).is_error and progress.get() is None


# chat approval rules

class Writes:
    def __init__(self, names: frozenset[str]) -> None:
        self._names = names

    def writes(self) -> frozenset[str]:
        return self._names


@given(st.frozensets(WORDS, max_size=6), WORDS)
def test_approval_is_needed_exactly_for_a_tool_in_the_writes(names: frozenset[str], name: str) -> None:
    assert needs_approval(Writes(names), name) is (name in names)  # type: ignore[arg-type]


def chat_tools() -> McpTools:
    return McpTools(None, LISTED)  # type: ignore[arg-type]  # the rules read only the tool list, never the client


@given(st.sampled_from(LISTED))
def test_the_chat_asks_approval_exactly_when_a_tool_is_not_marked_read_only(tool: types.Tool) -> None:
    tools = chat_tools()
    if tool.name in {"import_file"}:  # the in-app chat never names a server path
        assert not needs_approval(tools, tool.name)
    else:
        assert needs_approval(tools, tool.name) is (tool.annotations.read_only_hint is not True)  # type: ignore[union-attr]


@given(st.sampled_from([t for t in LISTED if t.name != "import_file"]))
def test_stripping_dry_run_keeps_every_other_field_of_the_schema(tool: types.Tool) -> None:
    (spec,) = [s for s in chat_tools().specs() if s["function"]["name"] == tool.name]
    stripped, original = spec["function"]["parameters"], tool.input_schema
    assert "dry_run" not in stripped["properties"] and "dry_run" not in stripped.get("required", [])
    assert {k: v for k, v in original["properties"].items() if k != "dry_run"} == stripped["properties"]
    assert {k: v for k, v in original.items() if k not in ("properties", "required")} == {k: v for k, v in stripped.items() if k not in ("properties", "required")}
    assert [r for r in original.get("required", []) if r != "dry_run"] == stripped["required"]


@given(WORDS)
def test_a_describe_answer_is_put_to_the_person_unless_it_starts_with_failed(said: str) -> None:
    assert can_ask(said) is not said.startswith(FAILED)
    assert can_ask(f"{FAILED} {said}") is False
    assert can_ask(f"{said} {FAILED}") is not said.startswith(FAILED)


def test_the_words_of_a_decline_and_a_failure() -> None:
    assert DECLINED == "Declined by the user." and FAILED == "Failed:"


ENTRIES = st.lists(st.builds(ResumeEntry, interrupt_id=WORDS, status=st.sampled_from(["resolved", "cancelled"]),
                             payload=st.one_of(st.none(), st.fixed_dictionaries({"approved": st.one_of(st.booleans(), st.just("true"), st.just(1), st.none())}),
                                               st.just({}), st.text(max_size=5))),
                   max_size=8)


@given(ENTRIES)
def test_only_a_resolved_entry_with_approved_true_is_approved(entries: list[ResumeEntry]) -> None:
    run = RunAgentInput(thread_id="t", run_id="r", state={}, messages=[], tools=[], context=[], forwarded_props={}, resume=entries)
    expected = {e.interrupt_id for e in entries if e.status == "resolved" and isinstance(e.payload, dict) and e.payload.get("approved") is True}
    assert approved(run) == expected


def test_a_run_with_no_resume_approves_nothing() -> None:
    assert approved(RunAgentInput(thread_id="t", run_id="r", state={}, messages=[], tools=[], context=[], forwarded_props={})) == set()


@pytest.mark.parametrize("status", ["cancelled"])
def test_a_cancelled_entry_is_never_approved(status: str) -> None:
    entry = ResumeEntry(interrupt_id="a", status=status, payload={"approved": True})  # type: ignore[arg-type]
    assert approved(RunAgentInput(thread_id="t", run_id="r", state={}, messages=[], tools=[], context=[], forwarded_props={}, resume=[entry])) == set()
