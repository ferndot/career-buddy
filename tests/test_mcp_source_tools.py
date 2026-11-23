"""US-0012: a client imports sources and fetches job postings through the MCP server, on the data directory of a running web app.
Each test mirrors one scenario of the story. The web app's public routes show what the client changed.
The server runs in this process (starting `career-buddy mcp` takes seconds per test); the tests marked stdio start it as a process, as a client does."""

import json
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from docx import Document
from fastapi.testclient import TestClient
from mcp import types

from career_buddy.web.app import create_app

from mcp_support import McpClient, career_in_process, career_mcp
from test_api import JANE_TEXT
from test_job_link import PAGE, fetcher, html

SOURCE = "resume-text"
JANE_FACTS = 12
SAID_IMPORT = f"Import text as source '{SOURCE}'"
SAID_REMOVE = f"Remove source '{SOURCE}'. Its {JANE_FACTS} facts are hidden unless another source states them."
POSTING_URL = "https://jobs.test/p/1"
PRIVATE_URL = "http://127.0.0.1:8000/api/llm/connections"
MB = 1024 * 1024
ADDS = ["import_text", "import_file", "reindex_source"]
READS = ["list_sources", "get_source", "fetch_job_posting"]


@pytest.fixture
def web(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(tmp_path)) as client:
        yield client


@pytest.fixture
def mcp(web: TestClient, tmp_path: Path) -> Iterator[McpClient]:
    with career_in_process(tmp_path) as client:
        yield client


@pytest.fixture(scope="module")
def listed(tmp_path_factory: pytest.TempPathFactory) -> dict[str, types.Tool]:
    with career_in_process(tmp_path_factory.mktemp("listing")) as client:
        return {t.name: t for t in client.tools()}


@pytest.fixture
def jane_docx(tmp_path: Path) -> Path:
    path = tmp_path / "jane.docx"
    document = Document()
    document.add_paragraph(JANE_TEXT)
    document.save(path)
    return path


def failed(answer: types.CallToolResult) -> bool:
    return answer.is_error and answer.content[0].text.startswith("Failed:")  # type: ignore[union-attr]


def sources(web: TestClient) -> list[dict[str, object]]:
    return web.get("/api/sources").json()


def source_of(mcp: McpClient, name: str) -> dict[str, object]:
    return json.loads(mcp.text("get_source", source=name))


# Scenario: the tools carry annotations and dry_run

@pytest.mark.parametrize("name", ADDS)
def test_an_import_tool_adds_and_does_not_destroy(listed: dict[str, types.Tool], name: str) -> None:
    assert listed[name].annotations == types.ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True)


def test_removing_a_source_is_destructive(listed: dict[str, types.Tool]) -> None:
    assert listed["remove_source"].annotations == types.ToolAnnotations(read_only_hint=False, destructive_hint=True)


def test_fetching_a_posting_is_a_read_that_reaches_the_network(listed: dict[str, types.Tool]) -> None:
    assert listed["fetch_job_posting"].annotations == types.ToolAnnotations(read_only_hint=True, open_world_hint=True)


@pytest.mark.parametrize("name", ["list_sources", "get_source"])
def test_the_source_reads_are_read_only(listed: dict[str, types.Tool], name: str) -> None:
    assert listed[name].annotations == types.ToolAnnotations(read_only_hint=True)


@pytest.mark.parametrize("name", [*ADDS, "remove_source"])
def test_a_source_write_takes_dry_run(listed: dict[str, types.Tool], name: str) -> None:
    assert listed[name].input_schema["properties"]["dry_run"]["type"] == "boolean"


@pytest.mark.parametrize("name", READS)
def test_a_source_read_takes_no_dry_run(listed: dict[str, types.Tool], name: str) -> None:
    assert "dry_run" not in listed[name].input_schema["properties"]


# Scenario: Import pasted text

def test_the_stdio_server_imports_text_the_web_app_then_lists(web: TestClient, tmp_path: Path) -> None:
    with career_mcp(tmp_path) as stdio:
        stdio.call("import_text", text=JANE_TEXT, source=SOURCE)
    assert [(s["source"], s["facts"], s["status"]) for s in sources(web)] == [(SOURCE, JANE_FACTS, "ready")]


def test_a_dry_run_import_says_what_it_will_do(mcp: McpClient) -> None:
    assert mcp.text("import_text", text=JANE_TEXT, source=SOURCE, dry_run=True) == SAID_IMPORT


def test_a_dry_run_import_adds_no_source(web: TestClient, mcp: McpClient) -> None:
    mcp.call("import_text", text=JANE_TEXT, source=SOURCE, dry_run=True)
    assert sources(web) == []


def test_a_real_import_says_the_change(mcp: McpClient) -> None:
    assert mcp.text("import_text", text=JANE_TEXT, source=SOURCE, dry_run=False).startswith(f"Changed: {SAID_IMPORT}")


def test_the_web_app_lists_the_imported_source_as_ready(web: TestClient, mcp: McpClient) -> None:
    mcp.call("import_text", text=JANE_TEXT, source=SOURCE)
    assert [(s["source"], s["facts"], s["status"]) for s in sources(web)] == [(SOURCE, JANE_FACTS, "ready")]


def test_list_sources_has_the_shape_the_chat_tool_has_and_a_state(mcp: McpClient) -> None:
    mcp.call("import_text", text=JANE_TEXT, source=SOURCE)
    assert json.loads(mcp.text("list_sources")) == [{"source": SOURCE, "facts": JANE_FACTS, "status": "ready", "state": "ready"}]


def test_the_source_defaults_to_the_one_the_web_app_uses(web: TestClient, mcp: McpClient) -> None:
    mcp.call("import_text", text=JANE_TEXT)
    assert [s["source"] for s in sources(web)] == [SOURCE]


@pytest.mark.parametrize("text", ["", "  \n "])
def test_text_with_nothing_in_it_is_refused(web: TestClient, mcp: McpClient, text: str) -> None:
    assert failed(mcp.call("import_text", text=text, source=SOURCE))


def test_a_refused_text_import_adds_no_source(web: TestClient, mcp: McpClient) -> None:
    mcp.call("import_text", text="", source=SOURCE)
    assert sources(web) == []


# Scenario: Import a file by path

def test_an_imported_file_is_ready(mcp: McpClient, jane_docx: Path) -> None:
    mcp.call("import_file", path=str(jane_docx))
    assert source_of(mcp, "jane.docx")["status"] == "ready"


def test_an_imported_file_gave_facts(mcp: McpClient, jane_docx: Path) -> None:
    mcp.call("import_file", path=str(jane_docx))
    assert source_of(mcp, "jane.docx")["facts"] > 0  # type: ignore[operator]


def test_a_real_file_import_says_the_change(mcp: McpClient, jane_docx: Path) -> None:
    assert mcp.text("import_file", path=str(jane_docx)).startswith("Changed: Import file 'jane.docx'")


def test_a_file_can_be_imported_under_another_source_name(web: TestClient, mcp: McpClient, jane_docx: Path) -> None:
    mcp.call("import_file", path=str(jane_docx), source="my-cv")
    assert [s["source"] for s in sources(web)] == ["my-cv"]


def test_a_dry_run_file_import_says_what_it_will_do(mcp: McpClient, jane_docx: Path) -> None:
    assert mcp.text("import_file", path=str(jane_docx), dry_run=True).startswith("Import file 'jane.docx'")


def test_a_dry_run_file_import_adds_no_source(web: TestClient, mcp: McpClient, jane_docx: Path) -> None:
    mcp.call("import_file", path=str(jane_docx), dry_run=True)
    assert sources(web) == []


# Scenario: An unsupported file is refused

@pytest.fixture(params=["resume.exe", "resume", "resume.docx.exe"])
def unsupported(request: pytest.FixtureRequest, tmp_path: Path) -> Path:
    path = tmp_path / request.param
    path.write_bytes(b"MZ")
    return path


@pytest.fixture
def too_big(tmp_path: Path) -> Path:
    path = tmp_path / "big.txt"
    path.write_bytes(b"a" * (10 * MB + 1))
    return path


def test_an_unsupported_file_is_a_failed_result(mcp: McpClient, unsupported: Path) -> None:
    assert failed(mcp.call("import_file", path=str(unsupported)))


def test_an_unsupported_file_leaves_the_sources_unchanged(web: TestClient, mcp: McpClient, unsupported: Path) -> None:
    mcp.call("import_file", path=str(unsupported))
    assert sources(web) == []


def test_a_dry_run_refuses_an_unsupported_file_too(mcp: McpClient, unsupported: Path) -> None:
    assert failed(mcp.call("import_file", path=str(unsupported), dry_run=True))


def test_a_file_over_10_mb_is_a_failed_result(mcp: McpClient, too_big: Path) -> None:
    assert failed(mcp.call("import_file", path=str(too_big)))


def test_a_file_over_10_mb_leaves_the_sources_unchanged(web: TestClient, mcp: McpClient, too_big: Path) -> None:
    mcp.call("import_file", path=str(too_big))
    assert sources(web) == []


def test_a_file_of_exactly_10_mb_is_read(web: TestClient, mcp: McpClient, tmp_path: Path) -> None:
    path = tmp_path / "limit.txt"
    path.write_bytes(JANE_TEXT.encode().ljust(10 * MB, b" "))
    mcp.call("import_file", path=str(path))
    assert [s["source"] for s in sources(web)] == ["limit.txt"]


def test_a_path_that_does_not_exist_is_a_failed_result(mcp: McpClient, tmp_path: Path) -> None:
    assert failed(mcp.call("import_file", path=str(tmp_path / "missing.txt")))


def test_a_folder_is_a_failed_result(mcp: McpClient, tmp_path: Path) -> None:
    (tmp_path / "cv.txt").mkdir()
    assert failed(mcp.call("import_file", path=str(tmp_path / "cv.txt")))


def test_a_file_with_no_text_is_a_failed_result(web: TestClient, mcp: McpClient, tmp_path: Path) -> None:
    (tmp_path / "empty.txt").write_text("")
    assert failed(mcp.call("import_file", path=str(tmp_path / "empty.txt")))


# get_source

def test_get_source_gives_the_full_record(mcp: McpClient) -> None:
    mcp.call("import_text", text=JANE_TEXT, source=SOURCE)
    assert source_of(mcp, SOURCE) == {"source": SOURCE, "facts": JANE_FACTS, "status": "ready", "progress": 100, "step": "Done", "error": None}


def test_get_source_of_an_unknown_source_is_a_failed_result(mcp: McpClient) -> None:
    assert failed(mcp.call("get_source", source="nope"))


# Scenario: Remove a source

@pytest.fixture
def imported(web: TestClient, mcp: McpClient) -> None:
    mcp.call("import_text", text=JANE_TEXT, source=SOURCE)


def test_a_dry_run_removal_says_what_it_will_do(imported: None, mcp: McpClient) -> None:
    assert mcp.text("remove_source", source=SOURCE, dry_run=True) == SAID_REMOVE


def test_a_dry_run_removal_keeps_the_source(imported: None, web: TestClient, mcp: McpClient) -> None:
    mcp.call("remove_source", source=SOURCE, dry_run=True)
    assert [s["source"] for s in sources(web)] == [SOURCE]


def test_a_real_removal_says_the_change(imported: None, mcp: McpClient) -> None:
    assert mcp.text("remove_source", source=SOURCE, dry_run=False) == f"Changed: {SAID_REMOVE}"


def test_a_removed_source_is_no_longer_listed_by_the_web_app(imported: None, web: TestClient, mcp: McpClient) -> None:
    mcp.call("remove_source", source=SOURCE)
    assert sources(web) == []


def test_removing_an_unknown_source_is_a_failed_result(mcp: McpClient) -> None:
    assert failed(mcp.call("remove_source", source="nope"))


# Scenario: Fetch a job posting

@pytest.fixture
def posting_client(tmp_path: Path) -> Iterator[McpClient]:
    """The server in this process, with the posting site faked at the transport as tests/test_job_link.py does."""
    with career_in_process(tmp_path, job_fetcher=fetcher(lambda request: html(PAGE))) as client:
        yield client


def test_a_posting_gives_its_text(posting_client: McpClient) -> None:
    assert posting_client.text("fetch_job_posting", url=POSTING_URL) == "Engineer\nRequirements:\nPython"


def test_fetching_a_posting_imports_nothing(tmp_path: Path, posting_client: McpClient) -> None:
    posting_client.call("fetch_job_posting", url=POSTING_URL)
    assert json.loads(posting_client.text("list_sources")) == []


# Scenario: A link to this computer or a private network is refused

def test_a_link_to_this_computer_is_a_failed_result(mcp: McpClient) -> None:
    assert failed(mcp.call("fetch_job_posting", url=PRIVATE_URL))


def test_the_refusal_says_the_address_is_private(mcp: McpClient) -> None:
    assert "private or internal address" in mcp.text("fetch_job_posting", url=PRIVATE_URL)


def test_a_site_that_cannot_be_reached_says_so(tmp_path: Path) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with career_in_process(tmp_path, job_fetcher=fetcher(refuse)) as client:
        assert client.text("fetch_job_posting", url=POSTING_URL) == "Failed: The site could not be reached."
