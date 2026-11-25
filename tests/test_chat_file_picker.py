"""The chat's file picker as the server sees it: the browser uploads through POST /api/import/file, then the chat is told only the file's name."""

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from career_buddy.web.app import create_app
from llm_support import connect_mock
from test_chat_api import Model, chat, results

TEXT = b"Ada Lovelace\n\nExperience\nAnalyst at Analytical Society, 2010 - 2015\n- Wrote the first algorithm\n"


@pytest.fixture
def picked(tmp_path: Path):
    """A client whose user has already picked resume.txt in the chat, with a scripted model connected afterwards."""
    box: dict = {}
    transport = httpx.MockTransport(lambda request: box["model"].respond(request))
    with TestClient(create_app(tmp_path, llm_transport=transport)) as client:
        client.upload = client.post("/api/import/file", files={"file": ("resume.txt", TEXT, "text/plain")})  # type: ignore[attr-defined]
        connect_mock(client)
        box["model"] = Model(("list_sources", {}), "Added.")
        client.model = box["model"]  # type: ignore[attr-defined]
        yield client


def test_the_picked_txt_file_is_imported_as_facts(picked: TestClient) -> None:
    assert picked.upload.json() == {"facts": 4}  # type: ignore[attr-defined]
    titles = [f["title"] for f in picked.get("/api/facts", params={"kind": "Position"}).json()]
    assert titles == ["Analyst"]


def test_the_model_reads_the_source_the_message_names_with_its_own_tool(picked: TestClient) -> None:
    events = chat(picked, "I added the file resume.txt")
    sources = json.loads(results(events)[0])
    assert [(s["source"], s["status"]) for s in sources] == [("resume.txt", "ready")]


def test_the_chat_has_no_tool_that_takes_a_path(picked: TestClient) -> None:
    chat(picked, "I added the file resume.txt")
    sent = picked.model.requests[0]  # type: ignore[attr-defined]
    assert "import_file" not in [tool["function"]["name"] for tool in sent["tools"]]
