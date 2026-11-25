"""US-0014: a client saves, lists, reads, downloads, regenerates and deletes documents through the MCP server, on the data directory of a running web app.
Each test mirrors one scenario of the story. The web app's public routes give the answers the tools must equal.
The model is the mocked transport the web app and the server both call, as in test_mcp_document_tools."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from mcp import types

from test_generate_api import CUT, RESUME, Model, ids
from test_mcp_document_tools import DOCX, Pair, failed, file_of, listed, no_env_llm, plain, sent, session, web_file_name  # noqa: F401  (fixtures)
from test_saved_documents_live import NEW, OLD, reword, save as save_on_web, written

READS = ["list_saved_documents", "get_saved_document", "download_saved_document"]
SAVING = {"template": "resume-classic", "job_title": "SRE", "company": "Initech"}
OWN_SUMMARY = {"summary": "My own summary"}


@pytest.fixture
def rewriting(tmp_path: Path) -> Iterator[Pair]:
    with session(tmp_path, Model(reword)) as pair:
        yield pair


@pytest.fixture
def kept(plain: Pair) -> dict:
    return save_on_web(plain.web, label="For Acme")


@pytest.fixture
def mine(rewriting: Pair) -> dict:
    known = ids(rewriting.web)
    return save_on_web(rewriting.web, overrides=OWN_SUMMARY, sections=written(rewriting.web, "Old summary", **{known[CUT]: OLD}))


def saved_ids(pair: Pair) -> list[str]:
    return [d["id"] for d in pair.web.get("/api/saved-documents").json()]


def content(pair: Pair, record: dict) -> dict:
    return pair.web.get(f"/api/saved-documents/{record['id']}/content").json()


# the tools carry annotations and dry_run

@pytest.mark.parametrize("name", READS)
def test_a_saved_document_read_is_read_only(listed: dict[str, types.Tool], name: str) -> None:
    assert listed[name].annotations == types.ToolAnnotations(read_only_hint=True)


@pytest.mark.parametrize("name", READS)
def test_a_saved_document_read_takes_no_dry_run(listed: dict[str, types.Tool], name: str) -> None:
    assert "dry_run" not in listed[name].input_schema["properties"]


def test_saving_a_document_adds_and_destroys_nothing(listed: dict[str, types.Tool]) -> None:
    assert listed["save_document"].annotations == types.ToolAnnotations(read_only_hint=False, destructive_hint=False)


def test_regenerating_adds_and_destroys_nothing_and_calls_the_model(listed: dict[str, types.Tool]) -> None:
    assert listed["regenerate_saved_document"].annotations == types.ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True)


def test_deleting_a_saved_document_is_destructive(listed: dict[str, types.Tool]) -> None:
    assert listed["delete_saved_document"].annotations == types.ToolAnnotations(read_only_hint=False, destructive_hint=True)


@pytest.mark.parametrize("name", ["save_document", "regenerate_saved_document", "delete_saved_document"])
def test_a_saved_document_write_takes_dry_run(listed: dict[str, types.Tool], name: str) -> None:
    assert listed[name].input_schema["properties"]["dry_run"]["type"] == "boolean"


# Scenario: Save a document

def test_a_dry_run_save_says_the_name_it_will_give(plain: Pair) -> None:
    said = plain.mcp.text("save_document", **SAVING, dry_run=True)
    assert "SRE · Initech" in said and not said.startswith("Failed:")


def test_a_dry_run_save_keeps_nothing(plain: Pair) -> None:
    plain.mcp.call("save_document", **SAVING, dry_run=True)
    assert plain.web.get("/api/saved-documents").json() == []


def test_a_save_starts_with_changed_and_the_words_of_the_dry_run(plain: Pair) -> None:
    said = plain.mcp.text("save_document", **SAVING, dry_run=True)
    assert plain.mcp.text("save_document", **SAVING).splitlines()[0] == f"Changed: {said}"


def test_a_save_has_the_web_apps_record_on_its_second_line(plain: Pair) -> None:
    record = json.loads(plain.mcp.text("save_document", **SAVING).splitlines()[1])
    assert record == plain.web.get("/api/saved-documents").json()[0]


def test_a_saved_document_is_listed_by_the_web_app(plain: Pair) -> None:
    record = json.loads(plain.mcp.text("save_document", **SAVING).splitlines()[1])
    assert saved_ids(plain) == [record["id"]]


def test_a_save_takes_the_label_it_is_given(plain: Pair) -> None:
    plain.mcp.call("save_document", **SAVING, label="For Initech")
    assert plain.web.get("/api/saved-documents").json()[0]["label"] == "For Initech"


def test_saving_an_unknown_template_says_so_as_the_web_app_does(plain: Pair) -> None:
    assert plain.mcp.text("save_document", template="nope") == "Failed: Unknown template: nope"


def test_a_dry_run_save_of_an_unknown_template_fails(plain: Pair) -> None:
    assert failed(plain.mcp.call("save_document", template="nope", dry_run=True))


# Scenario: List, read and download a saved document

def test_the_list_equals_the_web_apps(plain: Pair, kept: dict) -> None:
    assert sent(plain, "list_saved_documents") == plain.web.get("/api/saved-documents").json()


def test_the_list_of_no_documents_is_empty(plain: Pair) -> None:
    assert sent(plain, "list_saved_documents") == []


def test_the_content_equals_the_web_apps(plain: Pair, kept: dict) -> None:
    assert sent(plain, "get_saved_document", id=kept["id"]) == content(plain, kept)


def test_the_content_has_its_slots_and_source(plain: Pair, kept: dict) -> None:
    assert {"slots", "source"} <= set(sent(plain, "get_saved_document", id=kept["id"]))


def test_a_docx_download_is_an_embedded_resource_with_the_docx_type(plain: Pair, kept: dict) -> None:
    assert file_of(plain.mcp.call("download_saved_document", id=kept["id"], format="docx")).mime_type == DOCX


def test_a_download_is_a_docx_by_default(plain: Pair, kept: dict) -> None:
    assert file_of(plain.mcp.call("download_saved_document", id=kept["id"])).mime_type == DOCX


def test_a_download_has_the_name_the_web_app_gives_it(plain: Pair, kept: dict) -> None:
    web = plain.web.get(f"/api/saved-documents/{kept['id']}/file")
    assert str(file_of(plain.mcp.call("download_saved_document", id=kept["id"])).uri).endswith(web_file_name(web))


def test_a_txt_download_comes_back_as_text(plain: Pair, kept: dict) -> None:
    web = plain.web.get(f"/api/saved-documents/{kept['id']}/file", params={"format": "txt"})
    assert plain.mcp.text("download_saved_document", id=kept["id"], format="txt") == web.text


def test_a_download_in_an_unknown_format_is_refused(plain: Pair, kept: dict) -> None:
    assert failed(plain.mcp.call("download_saved_document", id=kept["id"], format="nope"))


# Scenario: Regenerate keeps my own wording

def test_a_dry_run_regenerate_says_what_it_will_do(rewriting: Pair, mine: dict) -> None:
    assert "again" in rewriting.mcp.text("regenerate_saved_document", id=mine["id"], dry_run=True)


def test_a_dry_run_regenerate_sends_the_model_no_request(rewriting: Pair, mine: dict) -> None:
    rewriting.mcp.call("regenerate_saved_document", id=mine["id"], dry_run=True)
    assert rewriting.model.payloads == []  # type: ignore[union-attr]


def test_a_dry_run_regenerate_leaves_the_content_unchanged(rewriting: Pair, mine: dict) -> None:
    before = content(rewriting, mine)
    rewriting.mcp.call("regenerate_saved_document", id=mine["id"], dry_run=True)
    assert content(rewriting, mine) == before


def test_a_regenerate_starts_with_changed_and_the_words_of_the_dry_run(rewriting: Pair, mine: dict) -> None:
    said = rewriting.mcp.text("regenerate_saved_document", id=mine["id"], dry_run=True)
    assert rewriting.mcp.text("regenerate_saved_document", id=mine["id"]).splitlines()[0] == f"Changed: {said}"


def test_a_regenerate_writes_new_text_for_a_slot_with_none_of_mine(rewriting: Pair, mine: dict) -> None:
    rewriting.mcp.call("regenerate_saved_document", id=mine["id"])
    assert NEW in content(rewriting, mine)["slots"].values()


def test_a_regenerate_leaves_my_own_wording(rewriting: Pair, mine: dict) -> None:
    rewriting.mcp.call("regenerate_saved_document", id=mine["id"])
    assert content(rewriting, mine)["overrides"] == OWN_SUMMARY


def test_a_regenerate_shows_my_wording_in_the_slot(rewriting: Pair, mine: dict) -> None:
    rewriting.mcp.call("regenerate_saved_document", id=mine["id"])
    assert content(rewriting, mine)["slots"]["summary"] == "My own summary"


def test_a_regenerate_keeps_the_new_directions_it_is_given(rewriting: Pair, mine: dict) -> None:
    rewriting.mcp.call("regenerate_saved_document", id=mine["id"], instructions="Brief")
    assert content(rewriting, mine)["source"]["instructions"] == "Brief"


def test_a_regenerate_without_a_model_says_so_as_the_web_app_does(plain: Pair, kept: dict) -> None:
    detail = plain.web.post(f"/api/saved-documents/{kept['id']}/regenerate", json={}).json()["detail"]
    assert plain.mcp.text("regenerate_saved_document", id=kept["id"]) == f"Failed: {detail}"


def test_a_dry_run_regenerate_without_a_model_says_so(plain: Pair, kept: dict) -> None:
    assert failed(plain.mcp.call("regenerate_saved_document", id=kept["id"], dry_run=True))


# Scenario: Delete a saved document

def test_a_dry_run_delete_names_the_document_and_says_it_cannot_be_undone(plain: Pair, kept: dict) -> None:
    said = plain.mcp.text("delete_saved_document", id=kept["id"], dry_run=True)
    assert "For Acme" in said and "cannot be undone" in said


def test_a_dry_run_delete_keeps_the_document(plain: Pair, kept: dict) -> None:
    plain.mcp.call("delete_saved_document", id=kept["id"], dry_run=True)
    assert saved_ids(plain) == [kept["id"]]


def test_a_delete_starts_with_changed_and_the_words_of_the_dry_run(plain: Pair, kept: dict) -> None:
    said = plain.mcp.text("delete_saved_document", id=kept["id"], dry_run=True)
    assert plain.mcp.text("delete_saved_document", id=kept["id"]) == f"Changed: {said}"


def test_a_deleted_document_is_no_longer_listed(plain: Pair, kept: dict) -> None:
    plain.mcp.call("delete_saved_document", id=kept["id"])
    assert saved_ids(plain) == []


# Scenario: An unknown id is a Failed result

@pytest.mark.parametrize("name", ["get_saved_document", "delete_saved_document", "download_saved_document", "regenerate_saved_document"])
def test_an_unknown_id_is_a_failed_result(plain: Pair, name: str) -> None:
    answer = plain.mcp.call(name, id="nope")
    assert failed(answer) and "no saved document with the id 'nope'" in answer.content[0].text  # type: ignore[union-attr]


def test_a_dry_run_delete_of_an_unknown_id_fails(plain: Pair) -> None:
    assert failed(plain.mcp.call("delete_saved_document", id="nope", dry_run=True))


def test_a_valid_looking_id_that_is_not_kept_fails(plain: Pair) -> None:
    assert failed(plain.mcp.call("get_saved_document", id="0" * 32))


# Saving the text a draft wrote

def test_a_save_with_the_sections_of_a_draft_keeps_the_text_the_model_wrote(rewriting: Pair) -> None:
    draft = sent(rewriting, "generate_document", template="resume-classic")
    record = json.loads(rewriting.mcp.text("save_document", template="resume-classic", sections=draft["sections"]).splitlines()[1])
    assert NEW in content(rewriting, record)["slots"].values()


def test_a_save_with_a_section_that_is_not_one_fails(plain: Pair) -> None:
    assert failed(plain.mcp.call("save_document", template="resume-classic", sections=[{"title": "no key"}]))
