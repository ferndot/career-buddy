"""US-0013: a client previews, checks, renders and writes documents through the MCP server, on the data directory of a running web app.
Each test mirrors one scenario of the story. The web app's public routes give the answers the tools must equal.
A model is a mocked transport that the web app and the server both call (a model server in this process would answer every call the same).
The server runs in this process; the test marked stdio starts it as a process, as a client does."""

import base64
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from docx import Document
from fastapi.testclient import TestClient
from mcp import types

from career_buddy.adapters.outputs.page_count import PdfPageCounter
from career_buddy.web.app import create_app

from llm_support import connect_mock
from mcp_support import McpClient, career_in_process, career_mcp
from test_api import seed_jane
from test_generate_api import Model as Writer, good
from test_job_review_api import Model as Reviewer
from test_tailoring_api import JOB, KUBE, reply, source_of

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
RESUME = {"template": "resume-classic"}
KUBERNETES_JOB = {**RESUME, "job_text": "Platform engineer. You run Kubernetes in production."}
DOCX_BODY = {**RESUME, "format": "docx"}
LETTER = {"template": "cover-letter"}  # a letter is written for a posting, or a company and a role
GO_POSTING = "Backend engineer. You write Go and run it in production."
MODEL_TOOLS = [("analyze_fit", {"job_text": GO_POSTING}, "/api/fit"),
               ("generate_document", RESUME, "/api/documents/generate"),
               ("suggest_rewordings", {**RESUME, "job_text": JOB}, "/api/documents/suggest")]
READS = ["preview_document", "check_document", "render_document", "export_resume"]
MODEL_READS = ["suggest_rewordings", "analyze_fit"]


@dataclass
class Pair:
    web: TestClient
    mcp: McpClient
    model: object | None = None


@contextmanager
def session(tmp_path: Path, model: object | None = None, handler=None) -> Iterator[Pair]:
    """The web app and the server on one data directory, Jane's resume imported, both calling `handler` (or the `respond` of `model`) as the model."""
    handler = handler or (model.respond if model else None)
    transport = httpx.MockTransport(handler) if handler else None
    with TestClient(create_app(tmp_path, llm_transport=transport)) as web:
        seed_jane(web)  # before the model connects, so the offline reader finishes the import in the call
        if transport:
            connect_mock(web)
        with career_in_process(tmp_path, llm_transport=transport, page_counter=PdfPageCounter()) as mcp:  # the stdio server counts pages too
            yield Pair(web, mcp, model)


@pytest.fixture(autouse=True)
def no_env_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CAREER_BUDDY_LLM_BASE_URL", raising=False)


@pytest.fixture
def plain(tmp_path: Path) -> Iterator[Pair]:
    with session(tmp_path) as pair:
        yield pair


@pytest.fixture
def writing(tmp_path: Path) -> Iterator[Pair]:
    with session(tmp_path, Writer(write=good)) as pair:
        yield pair


@pytest.fixture
def rewording(tmp_path: Path) -> Iterator[Pair]:
    with session(tmp_path, handler=lambda request: reply("Moved 40 services to Kubernetes" if source_of(request) == KUBE else source_of(request))) as pair:
        yield pair


@pytest.fixture
def reviewing(tmp_path: Path) -> Iterator[Pair]:
    with session(tmp_path, Reviewer({"title": "Backend Engineer", "company": "Initech", "must_have": ["Go"]})) as pair:
        yield pair


@pytest.fixture(scope="module")
def listed(tmp_path_factory: pytest.TempPathFactory) -> dict[str, types.Tool]:
    with career_in_process(tmp_path_factory.mktemp("listing")) as client:
        return {t.name: t for t in client.tools()}


def failed(answer: types.CallToolResult) -> bool:
    return answer.is_error and answer.content[0].text.startswith("Failed:")  # type: ignore[union-attr]


def sent(pair: Pair, name: str, **arguments: object) -> dict:
    return json.loads(pair.mcp.text(name, **arguments))


def file_of(answer: types.CallToolResult) -> types.BlobResourceContents:
    (content,) = answer.content
    assert isinstance(content, types.EmbeddedResource)
    assert isinstance(content.resource, types.BlobResourceContents)
    return content.resource


def web_file_name(response: httpx.Response) -> str:
    return response.headers["content-disposition"].split('"')[1]


# the tools carry annotations and dry_run

@pytest.mark.parametrize("name", READS)
def test_a_document_read_is_read_only(listed: dict[str, types.Tool], name: str) -> None:
    assert listed[name].annotations == types.ToolAnnotations(read_only_hint=True)


@pytest.mark.parametrize("name", MODEL_READS)
def test_a_model_read_is_read_only_and_open_world(listed: dict[str, types.Tool], name: str) -> None:
    assert listed[name].annotations == types.ToolAnnotations(read_only_hint=True, open_world_hint=True)


def test_generating_a_document_adds_nothing_and_destroys_nothing(listed: dict[str, types.Tool]) -> None:
    assert listed["generate_document"].annotations == types.ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True)


def test_generating_a_document_takes_dry_run(listed: dict[str, types.Tool]) -> None:
    assert listed["generate_document"].input_schema["properties"]["dry_run"]["type"] == "boolean"


@pytest.mark.parametrize("name", [*READS, *MODEL_READS])
def test_a_document_read_takes_no_dry_run(listed: dict[str, types.Tool], name: str) -> None:
    assert "dry_run" not in listed[name].input_schema["properties"]


# Scenario: Preview a tailored resume

def test_a_preview_has_lines_and_the_ats_check(plain: Pair) -> None:
    assert {"lines", "ats"} <= set(sent(plain, "preview_document", **KUBERNETES_JOB))


def test_the_preview_lines_equal_the_web_apps(plain: Pair) -> None:
    web = plain.web.post("/api/documents/preview", json=KUBERNETES_JOB).json()
    assert sent(plain, "preview_document", **KUBERNETES_JOB)["lines"] == web["lines"]


def test_the_preview_equals_the_web_apps_whole(plain: Pair) -> None:
    assert sent(plain, "preview_document", **KUBERNETES_JOB) == plain.web.post("/api/documents/preview", json=KUBERNETES_JOB).json()


# Scenario: Check and render a document

def test_the_check_equals_the_web_apps(plain: Pair) -> None:
    assert sent(plain, "check_document", **DOCX_BODY) == plain.web.post("/api/documents/check", json=DOCX_BODY).json()


def test_a_rendered_docx_is_an_embedded_resource_with_the_docx_type(plain: Pair) -> None:
    assert file_of(plain.mcp.call("render_document", **DOCX_BODY)).mime_type == DOCX


def test_a_rendered_file_has_the_name_the_web_app_gives_it(plain: Pair) -> None:
    web = plain.web.post("/api/documents/render", json=DOCX_BODY)
    assert str(file_of(plain.mcp.call("render_document", **DOCX_BODY)).uri).endswith(web_file_name(web))


def test_a_rendered_file_name_ends_in_docx(plain: Pair) -> None:
    assert str(file_of(plain.mcp.call("render_document", **DOCX_BODY)).uri).endswith(".docx")


def test_a_rendered_file_holds_the_resume_in_base64(plain: Pair) -> None:
    data = base64.b64decode(file_of(plain.mcp.call("render_document", **DOCX_BODY)).blob)
    assert "Jane Doe" in "\n".join(p.text for p in Document(BytesIO(data)).paragraphs)


def test_a_rendered_file_is_not_an_error(plain: Pair) -> None:
    assert not plain.mcp.call("render_document", **DOCX_BODY).is_error


def test_rendered_markdown_comes_back_as_text(plain: Pair) -> None:
    web = plain.web.post("/api/documents/render", json={**RESUME, "format": "markdown"})
    assert plain.mcp.text("render_document", **RESUME, format="markdown") == web.text


def test_the_stdio_server_renders_a_docx_as_an_embedded_resource(plain: Pair, tmp_path: Path) -> None:
    with career_mcp(tmp_path) as stdio:
        assert file_of(stdio.call("render_document", **DOCX_BODY)).mime_type == DOCX


# Scenario: Export the resume as Markdown

def test_the_markdown_export_equals_the_web_apps(plain: Pair) -> None:
    assert plain.mcp.text("export_resume", format="markdown") == plain.web.get("/api/resume/markdown").text


def test_the_export_is_markdown_by_default(plain: Pair) -> None:
    assert plain.mcp.text("export_resume") == plain.web.get("/api/resume/markdown").text


def test_the_html_export_equals_the_web_apps(plain: Pair) -> None:
    assert plain.mcp.text("export_resume", format="html") == plain.web.get("/api/resume/html").text


def test_a_docx_export_is_a_file(plain: Pair) -> None:
    assert file_of(plain.mcp.call("export_resume", format="docx")).mime_type == DOCX


# Refusals

def test_an_unknown_template_says_so_as_the_web_app_does(plain: Pair) -> None:
    answer = plain.mcp.call("preview_document", template="nope")
    assert failed(answer) and answer.content[0].text == "Failed: Unknown template: nope"  # type: ignore[union-attr]


def test_an_unknown_format_says_so_as_the_web_app_does(plain: Pair) -> None:
    answer = plain.mcp.call("render_document", **RESUME, format="nope")
    assert failed(answer) and answer.content[0].text == "Failed: Unknown format: nope"  # type: ignore[union-attr]


def test_an_unknown_export_format_is_refused(plain: Pair) -> None:
    assert failed(plain.mcp.call("export_resume", format="nope"))


def test_a_letter_without_a_posting_says_what_is_missing(writing: Pair) -> None:
    detail = writing.web.post("/api/documents/generate", json=LETTER).json()["detail"]
    assert writing.mcp.text("generate_document", **LETTER) == f"Failed: {detail}"


def test_a_call_without_a_template_is_refused(plain: Pair) -> None:
    assert failed(plain.mcp.call("check_document", format="docx"))


# Scenario: Write a draft and suggest rewordings with the model

def test_the_draft_equals_the_one_the_web_app_writes(writing: Pair) -> None:
    assert sent(writing, "generate_document", **RESUME) == writing.web.post("/api/documents/generate", json=RESUME).json()


def test_generating_saves_no_document(writing: Pair) -> None:
    before = writing.web.get("/api/saved-documents").json()
    writing.mcp.call("generate_document", **RESUME)
    assert writing.web.get("/api/saved-documents").json() == before


def test_a_dry_run_draft_says_what_it_will_do(writing: Pair) -> None:
    assert writing.mcp.text("generate_document", **RESUME, dry_run=True).startswith("Write a draft with template 'resume-classic'")


def test_a_dry_run_draft_does_not_call_the_model(writing: Pair) -> None:
    writing.mcp.call("generate_document", **RESUME, dry_run=True)
    assert writing.model.payloads == []  # type: ignore[union-attr]


def test_a_dry_run_draft_of_an_unknown_template_fails(writing: Pair) -> None:
    assert failed(writing.mcp.call("generate_document", template="nope", dry_run=True))


def test_a_dry_run_draft_without_a_model_says_so(plain: Pair) -> None:
    assert failed(plain.mcp.call("generate_document", **RESUME, dry_run=True))


def test_the_suggestions_equal_the_web_apps(rewording: Pair) -> None:
    body = {**RESUME, "job_text": JOB}
    assert sent(rewording, "suggest_rewordings", **body) == rewording.web.post("/api/documents/suggest", json=body).json()


def test_the_suggestions_list_the_reworded_bullet(rewording: Pair) -> None:
    suggestions = sent(rewording, "suggest_rewordings", **RESUME, job_text=JOB)["suggestions"]
    assert [s["after"] for s in suggestions] == ["Moved 40 services to Kubernetes"]


# Scenario: Analyze fit against a posting

def test_the_fit_lists_the_missing_must_have(reviewing: Pair) -> None:
    assert sent(reviewing, "analyze_fit", job_text=GO_POSTING)["missing_must_have"] == ["Go"]


def test_the_fit_equals_the_web_apps(reviewing: Pair) -> None:
    assert sent(reviewing, "analyze_fit", job_text=GO_POSTING) == reviewing.web.post("/api/fit", json={"job_text": GO_POSTING}).json()


# Scenario: Without a model, model tools say so

@pytest.mark.parametrize(("name", "arguments", "route"), MODEL_TOOLS)
def test_without_a_model_the_tool_fails_with_the_routes_message(plain: Pair, name: str, arguments: dict, route: str) -> None:
    detail = plain.web.post(route, json=arguments).json()["detail"]
    assert plain.mcp.text(name, **arguments) == f"Failed: {detail}"


@pytest.mark.parametrize(("name", "arguments", "route"), MODEL_TOOLS)
def test_without_a_model_the_answer_is_an_error_result(plain: Pair, name: str, arguments: dict, route: str) -> None:
    assert plain.mcp.call(name, **arguments).is_error
