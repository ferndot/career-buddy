"""Document generation API: no model means 503, the facts the model sees, and the shape of its answer."""

import json
from pathlib import Path
from fastapi.testclient import TestClient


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
    hide,
    ids,
    items,
    letter_answer,
    nodes,
    no_env_llm,
    open_client,
    section,
)


# --- without a model ---

def test_without_a_model_generate_is_503_with_a_stable_code(client: TestClient) -> None:
    for body in (RESUME, LETTER, {**RESUME, "instructions": "x" * 2000}):
        res = client.post("/api/documents/generate", json=body)
        assert res.status_code == 503 and res.json()["code"] == "llm_unavailable" and "Settings" in res.json()["detail"]


def test_the_directions_are_free_text_up_to_2000_characters(client: TestClient) -> None:
    assert client.post("/api/documents/generate", json={**RESUME, "instructions": "x" * 2001}).status_code == 422


def test_unknown_template_is_404_and_a_letter_without_a_posting_or_company_and_role_is_422_even_without_a_model(client: TestClient) -> None:
    generate(client, {"template": "nope"}, 404)
    generate(client, {"template": "cover-letter"}, 422)


def test_a_model_that_is_down_is_503_with_the_same_code(tmp_path: Path) -> None:
    with open_client(tmp_path, Model(status=500)) as client:
        res = client.post("/api/documents/generate", json=RESUME)
    assert res.status_code == 503 and res.json()["code"] == "llm_unavailable" and "500" in res.json()["detail"]


# --- what the writer is sent ---

def test_the_writer_is_sent_every_printed_fact_with_its_dates_and_no_name_or_contact_details(tmp_path: Path) -> None:
    model = Model(good)
    with open_client(tmp_path, model) as client:
        generate(client, {**RESUME, "job_text": "Python platform engineer, Kubernetes", "instructions": "Warm, and stress Kubernetes",
                          "inputs": {"company": "Acme", "role": "Platform Engineer"}})
        known = ids(client)
    assert len(model.payloads) == 1
    sent = model.payloads[0]
    assert sent["kind"] == "resume" and sent["directions"] == "Warm, and stress Kubernetes" and sent["posting"] == "Python platform engineer, Kubernetes"
    assert sent["company"] == "Acme" and sent["role"] == "Platform Engineer" and sent["sections"] == ["summary", "experience", "education", "skills"] and "caps" not in sent
    by_text = {f["text"].split("\n")[0]: f for f in sent["facts"]}
    assert {f["kind"] for f in sent["facts"]} == {"summary", "position", "achievement", "skill", "education"}
    assert {CUT, MIGRATED, ETL, "Python", "Kubernetes", "Senior Engineer at Acme Corp", "Engineer at Globex", "Builds reliable data pipelines",
            "BSc Computer Science, University of Lisbon"} == set(by_text)
    cut, senior = by_text[CUT], by_text["Senior Engineer at Acme Corp"]
    assert cut["id"] == known[CUT] and cut["position_id"] == senior["id"] == known["Senior Engineer"]
    assert "2019" in senior["started"] and "2023" in senior["finished"]  # the position's period goes with the position and its achievements
    assert (cut["started"], cut["finished"]) == (senior["started"], senior["finished"])
    assert "2016" in by_text["Engineer at Globex"]["started"] and "2019" in by_text["Engineer at Globex"]["finished"]
    edu = by_text["BSc Computer Science, University of Lisbon"]
    assert (edu["started"], edu["finished"]) == ("2012", "2016")
    assert by_text["Python"]["started"] == ""
    text = json.dumps(sent)
    assert "Jane" not in text and "Portugal" not in text and "Platform engineer" not in text  # no name, location or headline


def test_every_visible_fact_is_sent_even_when_a_position_has_many(tmp_path: Path) -> None:
    model = Model(good)
    with open_client(tmp_path, model) as client:
        senior = ids(client)["Senior Engineer"]
        extra = [client.post("/api/facts", json={"kind": "Achievement", "title": f"Extra task {n}", "parent_id": senior}).json()["id"] for n in range(8)]
        generate(client, RESUME)
    assert set(extra) <= {f["id"] for f in model.payloads[0]["facts"]}  # a position with eleven achievements: all eleven are in the request


def test_a_hidden_fact_is_not_sent_and_cannot_be_printed(tmp_path: Path) -> None:
    model = Model()
    with open_client(tmp_path, model) as client:
        known = ids(client)
        hide(client, known[ETL])
        hide(client, known["Kubernetes"])

        def names_them(p):  # the model writes bullets and skills for facts it was not sent
            return {"sections": [
                section("summary", {"text": "Engineer.", "fact_ids": [known[CUT]]}),
                {"key": "experience", "items": [{"position_id": known["Senior Engineer"], "bullets": [
                    {"text": "Built ETL", "fact_ids": [known[ETL]]}, {"text": "Reduced build times by 60%", "fact_ids": [known[CUT]]}]}]},
                section("skills", {"text": "Kubernetes, Python", "fact_ids": [known["Kubernetes"], known["Python"]]})]}

        model.write = names_them
        draft = generate(client, RESUME)
    sent = model.payloads[0]["facts"]
    texts = {f["text"].split("\n")[0] for f in sent}
    assert {CUT, MIGRATED, "Python"} <= texts and not texts & {ETL, "Kubernetes"}
    assert not {known[ETL], known["Kubernetes"]} & {f["id"] for f in sent}
    assert set(draft["slots"]) == {"summary", f"bullet:{known[CUT]}"}
    assert set(draft["flags"]) == {"skills"} and "skills" not in draft["slots"]  # the line naming a hidden skill is rejected and left empty; it does not sink the draft


def test_the_posting_is_cut_to_6000_characters_and_pinned_slots_are_left_to_the_user(tmp_path: Path) -> None:
    model = Model(good)
    with open_client(tmp_path, model) as client:
        known = ids(client)
        pinned = ["summary", f"bullet:{known[ETL]}"]
        draft = generate(client, {**RESUME, "job_text": "p" * 7000, "pinned": pinned})
    assert len(model.payloads[0]["posting"]) == 6000 and model.payloads[0]["pinned"] == sorted(pinned)
    assert "summary" not in draft["slots"] and f"bullet:{known[ETL]}" not in draft["slots"]  # the model wrote them; they are the user's
    assert nodes(draft, "summary")[0]["slot"] == "summary" and f"bullet:{known[ETL]}" in [b["slot"] for b in nodes(draft, "experience")]  # and keep their place


# --- what comes back ---

def test_the_returned_slots_come_from_the_model_and_cite_their_facts(tmp_path: Path) -> None:
    with open_client(tmp_path, Model(good)) as client:
        known = ids(client)
        draft = generate(client, RESUME)
    assert draft["flags"] == {}
    assert draft["slots"] == {"summary": "Platform engineer who cut build times by 60%.", f"bullet:{known[CUT]}": "Reduced build times by 60%",
                              f"bullet:{known[MIGRATED]}": "Moved 40 services to Kubernetes", f"bullet:{known[ETL]}": "Built ETL jobs",
                              "skills": "Kubernetes, Python"}
    assert nodes(draft, "summary")[0]["fact_ids"] == [known["Senior Engineer"], known[CUT]] and nodes(draft, "skills")[0]["fact_ids"] == [known["Kubernetes"], known["Python"]]
    senior = next(i for i in next(s for s in draft["sections"] if s["key"] == "experience")["items"] if i["position_id"] == known["Senior Engineer"])
    assert senior["heading"].startswith("Senior Engineer, Acme Corp") and [b["fact_ids"] for b in senior["bullets"]][0] == [known[CUT]]  # the heading is the facts' own


def test_the_resume_length_of_the_request_is_default_or_one_page_and_sets_the_caps(tmp_path: Path) -> None:
    model = Model(good)
    with open_client(tmp_path, model) as client:
        for pages in ("default", 1):
            generate(client, {**RESUME, "resume_pages": pages})
        generate(client, RESUME)  # left out: the default
        for pages in (2, 3, 4):
            assert client.post("/api/documents/generate", json={**RESUME, "resume_pages": pages}).status_code == 422
    assert "follow the general length rule, at most 2 pages, and do not state a page count. At most 15 skills" in model.systems[0]
    assert "this resume is 1 page long. At most 10 skills" in model.systems[1]
    assert model.systems[2] == model.systems[0]
    assert all("caps" not in m for m in model.payloads)
    assert all("General rules for a resume" in m and "3 to 6 bullets" in m for m in model.systems)  # the default rules for the kind go with every resume


def test_a_letter_gets_the_letter_rules_and_not_the_resume_ones(tmp_path: Path) -> None:
    model = Model(lambda p: letter_answer(("I am applying for the Engineer role at Acme.", [find(p, "Senior Engineer", "position")])))
    with open_client(tmp_path, model) as client:
        generate(client, LETTER)
    assert "General rules for a letter" in model.systems[0] and "250 to 400 words" in model.systems[0] and "3 to 6 bullets" not in model.systems[0]


def test_a_letter_is_one_body_block_of_the_models_paragraphs_with_the_company_and_role_named(tmp_path: Path) -> None:
    def write(p):
        senior, cut = find(p, "Senior Engineer", "position"), find(p, CUT)
        return letter_answer(("I am applying for the Engineer role at Acme because platform reliability is the work I enjoy most.", [senior]),
                             ("As Senior Engineer I cut build times by 60%, which gave every team faster feedback.", [senior, cut]),
                             ("I would welcome a conversation about the role.", [senior]))

    model = Model(write)
    with open_client(tmp_path, model) as client:
        draft = generate(client, LETTER)
    assert model.payloads[0]["kind"] == "letter" and model.payloads[0]["sections"] == ["body"] and model.payloads[0]["company"] == "Acme"
    assert [s["key"] for s in draft["sections"]] == ["body"]  # one block
    assert list(draft["slots"]) == ["para:1", "para:2", "para:3"] and draft["flags"] == {}
    assert draft["slots"]["para:2"].startswith("As Senior Engineer I cut build times by 60%") and len(nodes(draft, "body")[1]["fact_ids"]) == 2


# --- grounding, the revision and the thresholds ---
