"""Document generation API: rejected slots are revised once, and the model call limits."""

import json
from pathlib import Path


from generate_support import (
    CUT,
    ETL,
    LETTER,
    MIGRATED,
    Model,
    RESUME,
    bullets,
    client,
    experience,
    find,
    generate,
    good,
    ids,
    items,
    letter_answer,
    nodes,
    no_env_llm,
    open_client,
    redo,
    section,
)


def test_an_invented_number_is_rejected_and_the_one_revision_is_told_only_that_slot_and_its_reasons(tmp_path: Path) -> None:
    def write(p):
        out = good(p)
        bullets(out)[0]["text"] = "Reduced build times by 90%"
        return out

    def repair(p):
        return redo(p, lambda f: "Reduced build times by 60%")

    model = Model(write, repair)
    with open_client(tmp_path, model) as client:
        known = ids(client)
        draft = generate(client, RESUME)
    assert len(model.payloads) == 2  # one writing call and one revision
    failed = model.payloads[1]["failed"]
    assert [f["slot"] for f in failed] == [f"bullet:{known[CUT]}"] and failed[0]["text"] == "Reduced build times by 90%"
    assert "number not in the source: 90" in failed[0]["reasons"][0]
    assert draft["slots"][f"bullet:{known[CUT]}"] == "Reduced build times by 60%" and draft["flags"] == {}


def test_the_prompt_is_the_versioned_file_for_the_kind_and_the_tool_reply_carries_the_revise_rules(tmp_path: Path) -> None:
    def write(p):
        out = good(p)
        bullets(out)[0]["text"] = "Reduced build times by 90%"
        return out

    model = Model(write, lambda p: {"sections": []})
    letter = Model(lambda p: {"sections": []})
    with open_client(tmp_path, model) as client:
        generate(client, RESUME)
    write, revise = model.systems
    assert write.startswith("You write a person's job application document") and "Write the whole resume at once" in write and "Template instructions:" not in write
    assert "Write the body of a cover letter" not in write and "were rejected for the reasons given" not in write and "submit_document" in write
    assert revise == write and "were rejected for the reasons given" in model.replies[0]  # the revise rules come with the tool's reply, in the same conversation
    with open_client(tmp_path / "letter", letter) as client:
        client.post("/api/documents/generate", json=LETTER)
    assert "Write the body of a cover letter" in letter.systems[0] and "Write the whole resume at once" not in letter.systems[0]


def test_a_second_failure_is_final_a_bullet_shows_the_facts_own_title_flagged_and_the_rest_is_kept(tmp_path: Path) -> None:
    def write(p):
        out = good(p)
        bullets(out)[0]["text"] = "Reduced build times by 90%"
        return out

    model = Model(write, lambda p: redo(p, lambda f: "Reduced build times by 80%"))
    with open_client(tmp_path, model) as client:
        known = ids(client)
        draft = generate(client, RESUME)
    assert len(model.payloads) == 2  # the revision runs exactly once
    slot = f"bullet:{known[CUT]}"
    assert draft["slots"][slot] == CUT and draft["flags"][slot]["code"] == "not_rewritten" and "80" in draft["flags"][slot]["reasons"][0]
    assert draft["slots"][f"bullet:{known[ETL]}"] == "Built ETL jobs" and set(draft["flags"]) == {slot} and "summary" in draft["slots"]


def test_a_summary_that_fails_twice_is_left_empty_and_flagged_with_the_reason(tmp_path: Path) -> None:
    def write(p):
        out = good(p)
        items(out, "summary")[0]["text"] = "Platform engineer with 12 years at Initech."
        return out

    model = Model(write, lambda p: {"sections": []})  # the revision answers nothing
    with open_client(tmp_path, model) as client:
        draft = generate(client, RESUME)
    assert len(model.payloads) == 2
    assert nodes(draft, "summary")[0]["text"] == "" and "summary" not in draft["slots"] and draft["flags"]["summary"]["code"] == "rejected"
    assert any(r.startswith("number not in the source: 12") for r in draft["flags"]["summary"]["reasons"])
    assert any("Initech" in r for r in draft["flags"]["summary"]["reasons"])  # an employer the facts lack


def test_a_revision_call_that_fails_leaves_the_slot_flagged_not_a_503(tmp_path: Path) -> None:
    def write(p):
        out = good(p)
        bullets(out)[1]["text"] = "Moved 40 services to Terraform"
        return out

    with open_client(tmp_path, Model(write, repair=None)) as client:
        known = ids(client)
        draft = generate(client, RESUME)
    assert draft["flags"][f"bullet:{known[MIGRATED]}"]["code"] == "not_rewritten" and draft["slots"][f"bullet:{known[MIGRATED]}"] == MIGRATED


def test_an_unknown_id_is_dropped_and_a_slot_citing_no_printed_fact_is_revised(tmp_path: Path) -> None:
    def write(p):
        out = good(p)
        next(s for s in out["sections"] if s["key"] == "experience")["items"][0]["bullets"].append({"text": "Led a team of twelve", "fact_ids": ["not-a-fact"]})  # dropped: there is nothing to repair
        items(out, "summary")[0].update({"text": "Platform engineer.", "fact_ids": ["ghost"]})  # no cited fact is left
        return out

    model = Model(write, lambda p: {"sections": [section("summary", {"text": "Platform engineer.", "fact_ids": [find(p, CUT)]})]})
    with open_client(tmp_path, model) as client:
        draft = generate(client, RESUME)
    assert model.payloads[1]["failed"][0]["reasons"] == ["cites no fact"]
    assert draft["slots"]["summary"] == "Platform engineer." and draft["flags"] == {} and "not-a-fact" not in json.dumps(draft)


def test_more_than_30_percent_of_the_slots_rejected_after_the_revision_is_a_502(tmp_path: Path) -> None:
    def write(p):
        out = good(p)
        bullets(out)[0]["text"] = "Reduced build times by 90%"
        bullets(out)[1]["text"] = "Moved 70 services to Kubernetes"  # two of four written slots
        return out

    model = Model(write, lambda p: {"sections": []})
    with open_client(tmp_path, model) as client:
        res = client.post("/api/documents/generate", json=RESUME)
    assert res.status_code == 502 and res.json()["code"] == "ungrounded" and len(model.payloads) == 2
    assert len(res.json()["rejected"]) == 2 and "unchanged" in res.json()["detail"]


def test_a_reply_with_nothing_kept_is_a_502(tmp_path: Path) -> None:
    with open_client(tmp_path, Model(lambda p: {"sections": []})) as client:
        assert client.post("/api/documents/generate", json=RESUME).status_code == 502


def test_an_answer_that_is_not_a_document_is_503_like_any_unreadable_answer(tmp_path: Path) -> None:
    for answer in ({}, {"sections": "none"}, {"sections": [{"items": []}]}):
        with open_client(tmp_path / str(len(str(answer))), Model(lambda p, a=answer: a)) as client:
            res = client.post("/api/documents/generate", json=RESUME)
        assert res.status_code == 503 and res.json()["code"] == "llm_unavailable"


def test_a_model_that_answers_in_text_instead_of_calling_the_tool_is_503(tmp_path: Path) -> None:
    with open_client(tmp_path, Model(good, plain=True)) as client:
        res = client.post("/api/documents/generate", json=RESUME)
    assert res.status_code == 503 and res.json()["code"] == "llm_unavailable" and "tools" in res.json()["detail"]


def test_the_model_is_called_at_most_twice_and_accepted_text_is_never_rewritten_by_the_revision(tmp_path: Path) -> None:
    def write(p):
        out = good(p)
        bullets(out)[0]["text"] = "Reduced build times by 90%"
        return out

    def repair(p):  # the revision resends the whole document with other wording for an accepted bullet, and still breaks the rejected one
        out = good(p)
        bullets(out)[0]["text"] = "Reduced build times by 91%"
        bullets(out)[1]["text"] = "Moved 40 services somewhere else"
        return out

    model = Model(write, repair)
    with open_client(tmp_path, model) as client:
        known = ids(client)
        draft = generate(client, RESUME)
    assert len(model.payloads) == 2
    assert draft["slots"][f"bullet:{known[MIGRATED]}"] == "Moved 40 services to Kubernetes" and draft["flags"][f"bullet:{known[CUT]}"]["code"] == "not_rewritten"


def test_a_cover_letter_needs_no_inputs_when_a_posting_is_given_and_the_review_supplies_the_company_and_role(tmp_path: Path) -> None:
    def write(p):
        senior = find(p, "Senior Engineer", "position")
        return letter_answer(("I am applying for the Platform Engineer role at Initech to keep building reliable platforms.", [senior]))

    model = Model(write)
    posting = "Initech is hiring a Platform Engineer to run Kubernetes."
    with open_client(tmp_path, model) as client:
        draft = generate(client, {"template": "cover-letter", "job_text": posting, "inputs": {"company": "Initech", "role": "Platform Engineer"}})
        generate(client, {"template": "cover-letter"}, 422)  # no posting and no company and role: nothing to write it for
    assert model.payloads[0]["posting"] == posting and model.payloads[0]["company"] == "Initech" and model.payloads[0]["role"] == "Platform Engineer"
    assert draft["flags"] == {} and "Initech" in draft["slots"]["para:1"]  # the company in the posting is not an invented name
    assert "not an email" in model.systems[0] and "no subject line" in model.systems[0]
    assert "Template instructions" not in model.systems[0]  # nothing is added unless the request carries it


def test_template_instructions_go_to_the_writer_and_are_kept_for_regenerating(tmp_path: Path) -> None:
    def write(p):
        return letter_answer(("I would like to build platforms with Kubernetes at Acme.", [find(p, "Senior Engineer", "position")]))

    model = Model(write)
    style = "Direct and concise: three short paragraphs."
    with open_client(tmp_path, model) as client:
        generate(client, {**LETTER, "template_instructions": style})
        saved = client.post("/api/saved-documents", json={**LETTER, "template_instructions": style, "sections": [section("body", {"text": "I would like to build platforms at Acme.", "fact_ids": []})]})
        assert saved.status_code == 201
        client.post(f"/api/saved-documents/{saved.json()['id']}/regenerate", json={})
    assert len(model.systems) == 2 and all(f"Template instructions: {style}" in system for system in model.systems)  # the template's words go in the system message
