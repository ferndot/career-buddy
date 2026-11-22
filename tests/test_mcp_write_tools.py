"""US-0011: a client changes facts through the stdio MCP server, started as `career-buddy mcp` on the data directory of a running web app.
Each test mirrors one scenario of the story. A dry run says the change; a real call makes it."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mcp import types

from career_buddy.web.app import create_app

from mcp_support import McpClient, career_mcp
from test_mcp_read_tools import ORG_RESUME, add_skill, mcp, position_id, titles, web  # noqa: F401  (the `web` and `mcp` fixtures)

ADDS = ["add_fact", "add_relationship", "dismiss_duplicate"]
CHANGES = ["edit_fact", "delete_fact", "merge_facts", "unmerge_fact", "remove_relationship"]
SAID = "Position 'Senior Engineer': title 'Senior Engineer' -> 'Staff Engineer'"
SKILLS_PER_PROCESS = 50


@pytest.fixture(scope="module")
def listed(tmp_path_factory: pytest.TempPathFactory) -> dict[str, types.Tool]:
    """What `tools/list` says, by name. Listing needs no facts, so one server serves every test of the module."""
    with career_mcp(tmp_path_factory.mktemp("listing")) as client:
        return {t.name: t for t in client.tools()}


def annotations(listed: dict[str, types.Tool], name: str) -> types.ToolAnnotations:
    found = listed[name].annotations
    assert found is not None
    return found


def promote(mcp: McpClient, web: TestClient) -> types.CallToolResult:
    """The edit of the story: the first position gets a new title."""
    return mcp.call("edit_fact", fact_id=position_id(web), title="Staff Engineer", dry_run=False)


def facts(web: TestClient) -> list[dict[str, object]]:
    return web.get("/api/facts").json()


def fact_titles(web: TestClient) -> list[object]:
    return [f["title"] for f in facts(web)]


def skill_titles(web: TestClient) -> set[object]:
    return {f["title"] for f in facts(web) if f["kind"] == "Skill"}


def failed(answer: types.CallToolResult) -> bool:
    return answer.is_error and answer.content[0].text.startswith("Failed:")  # type: ignore[union-attr]


# Scenario: Write tools carry annotations and dry_run

@pytest.mark.parametrize("name", ADDS)
def test_an_add_tool_is_not_read_only(listed: dict[str, types.Tool], name: str) -> None:
    assert annotations(listed, name).read_only_hint is False


@pytest.mark.parametrize("name", ADDS)
def test_an_add_tool_is_not_destructive(listed: dict[str, types.Tool], name: str) -> None:
    assert annotations(listed, name).destructive_hint is False


@pytest.mark.parametrize("name", CHANGES)
def test_a_change_tool_is_not_read_only(listed: dict[str, types.Tool], name: str) -> None:
    assert annotations(listed, name).read_only_hint is False


@pytest.mark.parametrize("name", CHANGES)
def test_a_change_tool_is_destructive(listed: dict[str, types.Tool], name: str) -> None:
    assert annotations(listed, name).destructive_hint is True


def test_dismissing_a_duplicate_can_be_repeated(listed: dict[str, types.Tool]) -> None:
    assert annotations(listed, "dismiss_duplicate").idempotent_hint is True


@pytest.mark.parametrize("name", ADDS + CHANGES)
def test_a_write_tool_takes_a_boolean_dry_run(listed: dict[str, types.Tool], name: str) -> None:
    assert listed[name].input_schema["properties"]["dry_run"]["type"] == "boolean"


@pytest.mark.parametrize("name", ADDS + CHANGES)
def test_dry_run_is_optional(listed: dict[str, types.Tool], name: str) -> None:
    assert "dry_run" not in listed[name].input_schema.get("required", [])


def test_edit_fact_tells_the_model_each_kinds_fields(listed: dict[str, types.Tool]) -> None:
    assert "Fields:" in (listed["edit_fact"].description or "")


# Scenario: A dry run says the change and writes nothing

def test_a_dry_run_says_the_change(web: TestClient, mcp: McpClient) -> None:
    assert mcp.text("edit_fact", fact_id=position_id(web), title="Staff Engineer", dry_run=True) == SAID


def test_a_dry_run_is_not_an_error(web: TestClient, mcp: McpClient) -> None:
    assert not mcp.call("edit_fact", fact_id=position_id(web), title="Staff Engineer", dry_run=True).is_error


def test_a_dry_run_leaves_the_facts_unchanged(web: TestClient, mcp: McpClient) -> None:
    before = facts(web)
    mcp.call("edit_fact", fact_id=position_id(web), title="Staff Engineer", dry_run=True)
    assert facts(web) == before


# Scenario: A real call applies the change in the same words

def test_a_real_call_says_the_change_in_the_same_words(web: TestClient, mcp: McpClient) -> None:
    assert promote(mcp, web).content[0].text == f"Changed: {SAID}"  # type: ignore[union-attr]


def test_the_web_app_shows_the_change_without_a_restart(web: TestClient, mcp: McpClient) -> None:
    promote(mcp, web)
    assert "Staff Engineer" in fact_titles(web)


def test_dry_run_defaults_to_a_real_call(web: TestClient, mcp: McpClient) -> None:
    mcp.call("edit_fact", fact_id=position_id(web), title="Staff Engineer")
    assert "Staff Engineer" in fact_titles(web)


def test_the_web_app_adds_to_what_the_client_changed(web: TestClient, mcp: McpClient) -> None:
    promote(mcp, web)
    add_skill(web, "Terraform")
    assert {"Staff Engineer", "Terraform"} <= set(fact_titles(web))


def test_the_client_lists_a_skill_it_added_itself(mcp: McpClient) -> None:
    mcp.call("add_fact", kind="Skill", title="Terraform")
    assert "Terraform" in titles(mcp.text("list_skills"), "skills")


# Scenario Outline: A refused write is a Failed result

@pytest.fixture(params=["merge_facts", "delete_fact", "add_fact"])
def refused(request: pytest.FixtureRequest, web: TestClient) -> tuple[str, dict[str, object]]:
    skill = next(f["id"] for f in facts(web) if f["kind"] == "Skill")
    calls = {
        "merge_facts": ("merge_facts", {"canonical_id": position_id(web), "alias_ids": [skill], "dry_run": True}),
        "delete_fact": ("delete_fact", {"fact_id": "nope", "dry_run": False}),
        "add_fact": ("add_fact", {"kind": "Achievement", "title": "Shipped it", "dry_run": True}),
    }
    return calls[request.param]


def test_a_refused_write_is_a_failed_error_result(mcp: McpClient, refused: tuple[str, dict[str, object]]) -> None:
    tool_name, arguments = refused
    assert failed(mcp.call(tool_name, **arguments))


def test_a_refused_write_leaves_the_facts_unchanged(web: TestClient, mcp: McpClient, refused: tuple[str, dict[str, object]]) -> None:
    before = facts(web)
    mcp.call(refused[0], **refused[1])
    assert facts(web) == before


def test_a_refused_write_leaves_the_graph_unchanged(web: TestClient, mcp: McpClient, refused: tuple[str, dict[str, object]]) -> None:
    before = web.get("/api/graph").json()
    mcp.call(refused[0], **refused[1])
    assert web.get("/api/graph").json() == before


def test_a_dry_run_argument_that_is_not_a_boolean_is_refused(web: TestClient, mcp: McpClient) -> None:
    assert failed(mcp.call("delete_fact", fact_id=position_id(web), dry_run="maybe"))


# Scenario: Writes from both processes are kept and seen

def add_by_client(mcp: McpClient, names: list[str]) -> None:
    for name in names:
        assert not mcp.call("add_fact", kind="Skill", title=name).is_error


def add_by_web(web: TestClient, names: list[str]) -> None:
    for name in names:
        add_skill(web, name)


@pytest.fixture
def both_added(web: TestClient, mcp: McpClient) -> set[str]:
    """The client and the web app each add their own 50 skills at the same time. Returns the 100 titles."""
    by_client = [f"client-skill-{i:02d}" for i in range(SKILLS_PER_PROCESS)]
    by_web = [f"web-skill-{i:02d}" for i in range(SKILLS_PER_PROCESS)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        running = [pool.submit(add_by_client, mcp, by_client), pool.submit(add_by_web, web, by_web)]
    for done in running:
        done.result()
    return {*by_client, *by_web}


def test_the_web_app_lists_all_100_skills(web: TestClient, both_added: set[str]) -> None:
    assert both_added <= skill_titles(web)


def test_the_client_lists_all_100_skills(mcp: McpClient, both_added: set[str]) -> None:
    assert both_added <= set(titles(mcp.text("list_skills"), "skills"))


def test_a_restarted_web_app_lists_all_100_skills(tmp_path: Path, both_added: set[str]) -> None:
    with TestClient(create_app(tmp_path)) as restarted:
        assert both_added <= skill_titles(restarted)


def test_a_restarted_client_lists_all_100_skills(tmp_path: Path, both_added: set[str]) -> None:
    with career_mcp(tmp_path) as restarted:
        assert both_added <= set(titles(restarted.text("list_skills"), "skills"))


# dismiss_duplicate

@pytest.fixture
def pair(web: TestClient) -> dict[str, str]:
    """Two organizations the app suggests as duplicates, as a dismiss call's arguments."""
    for org, source in (("OpenAI", "c.txt"), ("OpenAPI", "d.txt")):
        web.post("/api/import/text", json={"text": ORG_RESUME.format(org=org), "source": source})
    found = next(p for p in web.get("/api/duplicates").json() if p["kind"] == "Organization")
    return {"a_id": found["a"]["id"], "b_id": found["b"]["id"]}


def organization_pairs(web: TestClient) -> list[dict[str, object]]:
    return [p for p in web.get("/api/duplicates").json() if p["kind"] == "Organization"]


def test_a_dry_run_dismissal_says_what_it_would_do(mcp: McpClient, pair: dict[str, str]) -> None:
    assert mcp.text("dismiss_duplicate", **pair, dry_run=True).startswith("Stop suggesting Organization 'Open")


def test_a_dry_run_dismissal_keeps_the_suggestion(web: TestClient, mcp: McpClient, pair: dict[str, str]) -> None:
    before = organization_pairs(web)
    mcp.call("dismiss_duplicate", **pair, dry_run=True)
    assert organization_pairs(web) == before


def test_a_real_dismissal_says_the_change(mcp: McpClient, pair: dict[str, str]) -> None:
    assert mcp.text("dismiss_duplicate", **pair).startswith("Changed: Stop suggesting")


def test_a_dismissed_pair_is_no_longer_suggested_by_the_web_app(web: TestClient, mcp: McpClient, pair: dict[str, str]) -> None:
    mcp.call("dismiss_duplicate", **pair)
    assert organization_pairs(web) == []


def test_a_fact_is_not_a_duplicate_of_itself(web: TestClient, mcp: McpClient) -> None:
    same = position_id(web)
    assert failed(mcp.call("dismiss_duplicate", a_id=same, b_id=same, dry_run=True))


def test_dismissing_an_unknown_fact_fails(web: TestClient, mcp: McpClient) -> None:
    assert failed(mcp.call("dismiss_duplicate", a_id=position_id(web), b_id="nope"))
