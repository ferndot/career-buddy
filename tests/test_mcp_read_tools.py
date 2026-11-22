"""US-0010: a client reads the career through the stdio MCP server, started as `career-buddy mcp` on the data directory of a running web app.
Each test mirrors one scenario of the story. Facts come in through the web app's public routes."""

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from career_buddy.web.app import create_app

from mcp_support import MODULE, McpClient, career_mcp
from test_api import seed_jane
from test_chat_api import career, chat, results  # noqa: F401  (the `career` fixture: a web app with Jane's career and a mock model)

READ_TOOLS = ["find_facts", "get_position", "list_skills", "get_relationships", "list_merges",
              "get_overview", "get_graph", "get_profile", "list_duplicates", "list_templates"]
ROUTE_TOOLS = [("get_graph", "/api/graph"), ("get_profile", "/api/profile"), ("list_duplicates", "/api/duplicates"),
               ("list_templates", "/api/templates")]
KEY = "sk-test-123456789"  # holds the story's "sk-test-123"; at 12 characters or more the app keeps a real hint of it
ORG_RESUME = "Jane Doe\n\nExperience\nPlatform Lead at {org}, 2020 - 2021\n- Ran the platform team\n"
SECRET_WORDS =re.compile(r"\b(connections?|providers?|keys?)\b", re.IGNORECASE)


@pytest.fixture
def web(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(tmp_path)) as client:
        seed_jane(client)
        yield client


@pytest.fixture
def mcp(web: TestClient, tmp_path: Path) -> Iterator[McpClient]:
    with career_mcp(tmp_path) as client:
        yield client


def position_id(web: TestClient) -> str:
    return next(f["id"] for f in web.get("/api/facts").json() if f["kind"] == "Position")


def add_skill(web: TestClient, title: str) -> None:
    person = next(f["id"] for f in web.get("/api/facts").json() if f["kind"] == "Person")
    assert web.post("/api/facts", json={"kind": "Skill", "title": title, "parent_id": person}).status_code == 201


def titles(answer: str, key: str) -> list[str]:
    return [item["title"] for item in json.loads(answer)[key]]


# Scenario: The server lists read tools with annotations

def test_the_server_lists_the_read_tools(mcp: McpClient) -> None:
    assert set(READ_TOOLS) <= {tool.name for tool in mcp.tools()}


def test_every_read_tool_is_read_only(mcp: McpClient) -> None:
    assert all(tool.annotations is not None and tool.annotations.read_only_hint is True for tool in mcp.tools() if tool.name in READ_TOOLS)


def test_no_read_tool_takes_a_dry_run_argument(mcp: McpClient) -> None:
    assert all("dry_run" not in tool.input_schema["properties"] for tool in mcp.tools() if tool.name in READ_TOOLS)


def test_the_module_entry_lists_the_same_tools(web: TestClient, tmp_path: Path, mcp: McpClient) -> None:
    with career_mcp(tmp_path, MODULE) as by_module:
        assert [t.name for t in by_module.tools()] == [t.name for t in mcp.tools()]


# Scenario: Find facts through MCP

def test_find_facts_finds_the_achievement_that_names_the_word(mcp: McpClient) -> None:
    assert "Migrated 40 services to Kubernetes" in titles(mcp.text("find_facts", query="kubernetes"), "facts")


def test_find_facts_answers_with_the_text_the_in_app_chat_gets(career: TestClient, tmp_path: Path) -> None:
    career.script(("find_facts", {"query": "kubernetes"}), "done")  # type: ignore[attr-defined]
    in_chat = results(chat(career, "What did I do with Kubernetes?"))[0]
    with career_mcp(tmp_path) as mcp:
        assert mcp.text("find_facts", query="kubernetes") == in_chat


# Scenario: Graph, profile, duplicates, templates and overview

@pytest.mark.parametrize(("tool", "route"), ROUTE_TOOLS)
def test_a_read_tool_returns_the_json_of_its_web_route(web: TestClient, mcp: McpClient, tool: str, route: str) -> None:
    assert json.loads(mcp.text(tool)) == web.get(route).json()


def test_list_duplicates_returns_a_borderline_pair_of_organizations(web: TestClient, tmp_path: Path) -> None:
    for org, source in (("OpenAI", "c.txt"), ("OpenAPI", "d.txt")):
        web.post("/api/import/text", json={"text": ORG_RESUME.format(org=org), "source": source})
    with career_mcp(tmp_path) as mcp:
        pairs = json.loads(mcp.text("list_duplicates"))
    assert "Organization" in [p["kind"] for p in pairs] and pairs == web.get("/api/duplicates").json()


def test_the_overview_names_the_person(mcp: McpClient) -> None:
    assert "Jane Doe" in mcp.text("get_overview")


def test_the_overview_lists_each_position_with_its_id(web: TestClient, mcp: McpClient) -> None:
    overview = mcp.text("get_overview")
    positions = [f for f in web.get("/api/facts").json() if f["kind"] == "Position"]
    assert len(positions) == 2 and all(f"Position {p['id']} | {p['title']}" in overview for p in positions)


# Scenario: A bad call is a Failed result

def test_a_bad_call_is_an_error_result(mcp: McpClient) -> None:
    assert mcp.call("get_position", fact_id="nope").is_error


def test_a_bad_call_says_what_failed(mcp: McpClient) -> None:
    assert mcp.text("get_position", fact_id="nope").startswith("Failed:")


def test_an_argument_of_the_wrong_kind_is_a_failed_result(mcp: McpClient) -> None:
    answer = mcp.call("find_facts", kind="Spaceship")
    assert answer.is_error and answer.content[0].text.startswith("Failed:")  # type: ignore[union-attr]


def test_an_unknown_tool_is_a_failed_result(mcp: McpClient) -> None:
    answer = mcp.call("delete_everything")
    assert answer.is_error and answer.content[0].text == "Failed: there is no tool called delete_everything"  # type: ignore[union-attr]


# Scenario: A change made in the web app is seen without a restart

def test_a_skill_added_in_the_web_app_is_listed_without_a_restart(web: TestClient, mcp: McpClient) -> None:
    mcp.call("list_skills")
    add_skill(web, "Terraform")
    assert "Terraform" in titles(mcp.text("list_skills"), "skills")


# Scenario: No tool exposes connections or keys

@pytest.fixture
def saved_key(web: TestClient, mcp: McpClient) -> str:
    """Saves a model connection with a key after the server started, and returns the hint the app shows for it."""
    saved = web.post("/api/llm/connections", json={"preset": "custom", "label": "Cloud", "base_url": "http://llm.test/v1", "model": "m", "api_key": KEY})
    return saved.json()["key_hint"]


def test_no_tool_mentions_a_connection_a_provider_or_a_key(saved_key: str, mcp: McpClient) -> None:
    described = [f"{t.name} {t.description} {json.dumps(t.input_schema)}" for t in mcp.tools()]
    assert not any(SECRET_WORDS.search(text) for text in described)


def test_no_read_tool_result_contains_the_key(web: TestClient, saved_key: str, mcp: McpClient) -> None:
    answers = [mcp.text(name, fact_id=position_id(web)) for name in READ_TOOLS]  # a tool without a fact_id argument ignores it
    assert not any(KEY in answer or "sk-test-123" in answer for answer in answers)


def test_no_read_tool_result_contains_the_key_hint(web: TestClient, saved_key: str, mcp: McpClient) -> None:
    answers = [mcp.text(name, fact_id=position_id(web)) for name in READ_TOOLS]
    assert saved_key.startswith("sk-") and not any(saved_key in answer for answer in answers)
