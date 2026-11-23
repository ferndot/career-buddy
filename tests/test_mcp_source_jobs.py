"""US-0012: a client reindexes a source through the MCP server while the model works, and sees a source the web app is processing.
Each test mirrors one scenario of the story. A scripted model answers over real HTTP, so the stdio server can reach it too."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from llm_support import connect_mock
from mcp_support import McpClient, career_in_process, career_mcp
from scripted_model import ScriptedModel
from test_api import JANE_TEXT
from test_mcp_source_tools import SOURCE, failed, mcp, source_of, web  # noqa: F401  (the `web` and `mcp` fixtures)


@pytest.fixture
def model() -> Iterator[ScriptedModel]:
    scripted = ScriptedModel()
    yield scripted
    scripted.close()


@pytest.fixture
def indexed(web: TestClient, model: ScriptedModel) -> TestClient:
    """The web app holds Jane's resume as a source, and a scripted model is connected as a custom connection."""
    assert web.post("/api/import/text", json={"text": JANE_TEXT, "source": SOURCE}).status_code == 200
    connect_mock(web, model.url)
    return web


@pytest.fixture
def mcp_with_model(indexed: TestClient, tmp_path: Path) -> Iterator[McpClient]:
    """Started after the connection is saved, so its extractor is the model."""
    with career_in_process(tmp_path) as client:
        yield client


@pytest.fixture
def stdio_with_model(indexed: TestClient, tmp_path: Path) -> Iterator[McpClient]:
    with career_mcp(tmp_path) as client:
        yield client


@pytest.fixture
def web_reindexing(indexed: TestClient, model: ScriptedModel) -> Iterator[None]:
    """The web app has started a reindex that the model has not answered yet."""
    model.gate.clear()
    assert indexed.post(f"/api/sources/{SOURCE}/reindex").status_code == 202
    yield
    model.gate.set()



def test_get_source_shows_the_job_of_the_web_app(web_reindexing: None, stdio_with_model: McpClient) -> None:
    assert source_of(stdio_with_model, SOURCE)["status"] == "processing"



# Scenario: Reindex waits and reports progress

def test_reindex_sends_progress_notifications(model: ScriptedModel, mcp_with_model: McpClient) -> None:
    model.release_after(1.5)
    _, progress = mcp_with_model.call_with_progress("reindex_source", source=SOURCE)
    assert len(progress) >= 1


def test_the_stdio_server_sends_progress_notifications(model: ScriptedModel, stdio_with_model: McpClient) -> None:
    model.release_after(1.5)
    _, progress = stdio_with_model.call_with_progress("reindex_source", source=SOURCE)
    assert len(progress) >= 1


def test_the_stdio_server_returns_after_the_source_is_ready(model: ScriptedModel, stdio_with_model: McpClient) -> None:
    model.release_after(1.5)
    stdio_with_model.call("reindex_source", source=SOURCE)
    assert source_of(stdio_with_model, SOURCE)["status"] == "ready"


def test_reindex_returns_after_the_source_is_ready(model: ScriptedModel, mcp_with_model: McpClient) -> None:
    model.release_after(1.5)
    mcp_with_model.call("reindex_source", source=SOURCE)
    assert source_of(mcp_with_model, SOURCE)["status"] == "ready"


def test_reindex_says_the_change(model: ScriptedModel, mcp_with_model: McpClient) -> None:
    assert mcp_with_model.text("reindex_source", source=SOURCE).startswith("Changed: Read the stored original of source 'resume-text' again")


def test_the_web_app_shows_what_the_reindex_found(indexed: TestClient, mcp_with_model: McpClient) -> None:
    mcp_with_model.call("reindex_source", source=SOURCE)
    assert any(f["title"] == "Analyst" for f in indexed.get("/api/facts").json())


def test_a_dry_run_reindex_says_what_it_will_do(mcp_with_model: McpClient) -> None:
    assert mcp_with_model.text("reindex_source", source=SOURCE, dry_run=True).startswith("Read the stored original of source 'resume-text' again")


def test_a_dry_run_reindex_adds_no_facts(indexed: TestClient, mcp_with_model: McpClient) -> None:
    before = indexed.get("/api/facts").json()
    mcp_with_model.call("reindex_source", source=SOURCE, dry_run=True)
    assert indexed.get("/api/facts").json() == before


def test_reindexing_an_unknown_source_is_a_failed_result(mcp: McpClient) -> None:
    assert failed(mcp.call("reindex_source", source="nope"))


def test_a_dry_run_reindex_of_an_unknown_source_is_a_failed_result(mcp: McpClient) -> None:
    assert failed(mcp.call("reindex_source", source="nope", dry_run=True))


# Scenario: A source busy in the other process is refused

def test_a_reindex_of_a_source_the_web_app_is_processing_is_refused(web_reindexing: None, stdio_with_model: McpClient) -> None:
    assert failed(stdio_with_model.call("reindex_source", source=SOURCE))


def test_the_refusal_says_the_source_is_busy(web_reindexing: None, stdio_with_model: McpClient) -> None:
    assert "busy" in stdio_with_model.text("reindex_source", source=SOURCE)


def test_a_source_the_web_app_is_processing_is_not_removed(web_reindexing: None, stdio_with_model: McpClient) -> None:
    assert failed(stdio_with_model.call("remove_source", source=SOURCE))


def test_a_dry_run_removal_of_a_source_the_web_app_is_processing_is_refused(web_reindexing: None, stdio_with_model: McpClient) -> None:
    assert failed(stdio_with_model.call("remove_source", source=SOURCE, dry_run=True))
