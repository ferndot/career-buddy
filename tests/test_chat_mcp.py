"""US-0017: the in-app chat gets its tools from the MCP server. Each test mirrors one scenario of the story, through POST /api/chat; the web app's
public routes give the answers the tools must equal. The three older chat test files are the last scenario: they pass as they were."""

import json
import re

from fastapi.testclient import TestClient

from career_buddy.mcp_server.writing_tools import rules_change_words
from mcp_support import career_in_process
from test_chat_api import career, chat, results  # noqa: F401  (career is a fixture)
from test_chat_writes import APPROVED, answer
from test_saved_documents_live import save

RULES = ["Use past tense"]
SET_RULES = {"kind": "resume", "rules": RULES}


def sent_tools(model) -> list[dict]:
    return model.requests[0]["tools"]


def test_the_model_is_offered_every_mcp_tool(career: TestClient, tmp_path_factory) -> None:
    model = career.script("Hi.")  # type: ignore[attr-defined]
    chat(career)
    with career_in_process(tmp_path_factory.mktemp("listing")) as mcp:
        listed = [t.name for t in mcp.tools() if t.name != "import_file"]  # the chat imports through the file picker
    assert [t["function"]["name"] for t in sent_tools(model)] == listed and len(listed) > 14


def test_no_tool_schema_sent_to_the_model_has_dry_run(career: TestClient) -> None:
    model = career.script("Hi.")  # type: ignore[attr-defined]
    chat(career)
    schemas = [t["function"]["parameters"] for t in sent_tools(model)]
    assert not any("dry_run" in s.get("properties", {}) or "dry_run" in s.get("required", []) for s in schemas)


def test_a_document_read_tool_answers_without_approval(career: TestClient) -> None:
    career.script(("list_templates", {}), "Done.")  # type: ignore[attr-defined]
    events = chat(career)
    assert json.loads(results(events)[0]) == career.get("/api/templates").json()
    assert events[-1]["type"] == "RUN_FINISHED" and not events[-1].get("outcome")


def test_a_write_shows_the_dry_run_text_on_the_approval_card(career: TestClient) -> None:
    before = career.get("/api/writing/rules").json()
    career.script(("set_writing_rules", SET_RULES), "unused")  # type: ignore[attr-defined]
    events = chat(career)
    [interrupt] = events[-1]["outcome"]["interrupts"]
    assert interrupt["message"] == rules_change_words("resume", RULES)
    assert career.get("/api/writing/rules").json() == before


def test_an_approved_write_applies_with_the_same_words(career: TestClient) -> None:
    events = answer(career, "set_writing_rules", SET_RULES, APPROVED)
    assert results(events) == ["Changed: " + rules_change_words("resume", RULES)]
    assert career.get("/api/writing/rules").json()["resume"]["rules"] == RULES


def test_a_declined_write_changes_nothing(career: TestClient) -> None:
    saved = save(career)
    declined = [{"interruptId": "c1", "status": "resolved", "payload": {"approved": False}}]
    assert results(answer(career, "delete_saved_document", {"id": saved["id"]}, declined)) == ["Declined by the user."]
    assert [d["id"] for d in career.get("/api/saved-documents").json()] == [saved["id"]]


def test_a_file_result_reaches_the_model_as_a_note(career: TestClient) -> None:
    career.script(("render_document", {"template": "resume-classic", "format": "docx"}), "Done.")  # type: ignore[attr-defined]
    [note] = results(chat(career))
    assert re.search(r"\.docx", note) and re.search(r"\d+ bytes", note)
    assert "UEsD" not in note and len(note) < 300  # a zip in base64 starts with UEsD


def test_a_bad_argument_to_a_write_is_a_failed_result_not_a_card(career: TestClient) -> None:
    career.script(("set_strictness", {"strictness": "reckless"}), "Sorry.")  # type: ignore[attr-defined]
    events = chat(career)
    assert results(events)[0].startswith("Failed:") and not events[-1].get("outcome")


def test_the_system_message_starts_from_the_overview_and_names_the_tool_groups(career: TestClient) -> None:
    model = career.script("Hi.")  # type: ignore[attr-defined]
    chat(career)
    system = model.requests[0]["messages"][0]["content"]
    assert "Person: Jane Doe" in system and "documents" in system.lower() and "writing" in system.lower()

