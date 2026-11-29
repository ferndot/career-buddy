"""Shared fixtures and fake-model helpers for the document generation API tests."""

import json
from pathlib import Path
import httpx
import pytest
from fastapi.testclient import TestClient
from career_buddy.web.app import create_app
from llm_support import connect_mock
from test_api import seed_jane


"""Generating a resume or letter over HTTP, with the LLM mocked at the transport as a tool-calling chat model: what the writer is sent, what it
may write, grounding, the one revision, and the flags and thresholds that follow."""




RESUME = {"template": "resume-classic"}
LETTER = {"template": "cover-letter", "job_text": "Engineer at Acme: Kubernetes platform work", "inputs": {"company": "Acme", "role": "Engineer"}}
CUT = "Cut build times by 60%"
MIGRATED = "Migrated 40 services to Kubernetes"
ETL = "Built ETL jobs"


class Model:
    """A mocked tool-calling model. `write` and `repair` get the payload the writer sent (a revision adds "failed": what the tool replied) and return
    the document it submits. `repair=None` makes the revision call fail with a server error. `plain` answers in text, with no tool call."""

    def __init__(self, write=lambda p: {}, repair=None, status: int = 200, plain: bool = False) -> None:
        self.write, self.repair, self.status, self.plain = write, repair, status, plain
        self.payloads: list[dict] = []
        self.systems: list[str] = []  # the system prompt of each call
        self.replies: list[str] = []  # what the tool replied to the model, before each revision

    def respond(self, request: httpx.Request) -> httpx.Response:
        if self.status != 200:
            return httpx.Response(self.status, text="no")
        messages = json.loads(request.content)["messages"]
        payload = json.loads(messages[1]["content"])
        payload["facts"] = flat(payload["facts"])
        revising = messages[-1]["role"] == "tool"
        if revising and "rejected" in messages[-1]["content"]:
            self.replies.append(messages[-1]["content"])
            payload["failed"] = json.loads(messages[-1]["content"].split("\n\n", 1)[1])["rejected"]
        self.payloads.append(payload)
        self.systems.append(messages[0]["content"])
        answer = self.repair if revising else self.write
        if answer is None:
            return httpx.Response(500, text="no")
        if self.plain:
            return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": "Here is your resume."}}]})
        call = {"id": f"call{len(self.payloads)}", "type": "function", "function": {"name": "submit_document", "arguments": json.dumps(answer(payload))}}
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [call]}}]})


def flat(facts: dict) -> list[dict]:
    """The grouped facts of a request as one list of facts with their kind and position, for the fake model to look things up."""
    def one(kind: str, f: dict, pid: str = "", when: dict | None = None) -> dict:
        return {"id": f["id"], "kind": kind, "text": f.get("text") or f.get("title", ""), "position_id": pid, "started": "", "finished": "", **(when or f)} | {"id": f["id"]}
    return [*([one("summary", facts["summary"])] if "summary" in facts else []),
            *(x for p in facts["positions"] for x in [one("position", p), *(one("achievement", a, p["id"], p) for a in p["achievements"])] if "title" in p or x["kind"] == "achievement"),
            *(one("skill", f) for f in facts["skills"]), *(one("education", f) for f in facts["education"])]


def find(payload: dict, text: str, kind: str | None = None) -> str:
    return next(f["id"] for f in payload["facts"] if text in f["text"] and kind in (None, f["kind"]))


@pytest.fixture(autouse=True)
def no_env_llm(monkeypatch) -> None:
    monkeypatch.delenv("CAREER_BUDDY_LLM_BASE_URL", raising=False)


def open_client(tmp_path: Path, model: Model | None = None, counter=None) -> TestClient:
    client = TestClient(create_app(tmp_path, llm_transport=httpx.MockTransport(model.respond) if model else None, page_counter=counter))
    client.__enter__()
    seed_jane(client)  # before the model connects, so the offline reader finishes the import in the call
    if model:
        connect_mock(client)
    return client


@pytest.fixture
def client(tmp_path: Path):
    c = open_client(tmp_path)
    yield c
    c.__exit__(None, None, None)


def generate(client: TestClient, body: dict, status: int = 200) -> dict:
    res = client.post("/api/documents/generate", json=body)
    assert res.status_code == status, res.text
    return res.json()


def ids(client: TestClient) -> dict[str, str]:
    """Jane's facts by text: the achievements, skills and positions."""
    profile = client.get("/api/profile").json()
    found = {a: i for p in profile["positions"] for a, i in zip(p["achievements"], p["achievement_ids"])}
    return found | dict(zip(profile["skills"], profile["skill_ids"])) | {p["title"]: p["id"] for p in profile["positions"]}


def hide(client: TestClient, fact_id: str) -> None:
    fact = next(f for f in client.get("/api/facts").json() if f["id"] == fact_id)
    assert client.patch(f"/api/facts/{fact_id}", json={"attributes": {**fact["attributes"], "hidden": "true"}}).status_code == 200


def section(key: str, *items: dict) -> dict:
    return {"key": key, "items": list(items)}


def experience(p: dict, *written: tuple[str, str]) -> dict:
    """The experience section for (achievement id, text) pairs: each position's bullets together, as the model would write them."""
    position = {f["id"]: f["position_id"] for f in p["facts"]}
    out: dict[str, list] = {}
    for fid, text in written:
        out.setdefault(position[fid], []).append({"text": text, "fact_ids": [fid]})
    return section("experience", *({"position_id": pid, "bullets": bullets} for pid, bullets in out.items()))


def bullets(answer: dict) -> list[dict]:
    return [b for s in answer["sections"] if s["key"] == "experience" for i in s["items"] for b in i["bullets"]]


def items(answer: dict, key: str) -> list[dict]:
    return next(s for s in answer["sections"] if s["key"] == key)["items"]


def nodes(draft: dict, key: str) -> list[dict]:
    """The texts of a section of a draft: its items, or for experience all the bullets."""
    got = next((s for s in draft["sections"] if s["key"] == key), {"items": []})["items"]
    return [b for i in got for b in i["bullets"]] if key == "experience" else got


# a resume of Jane's: a summary, three bullets, a skills line. Four written slots (the skills line is not counted), so one rejected slot is 25%.
def good(p: dict) -> dict:
    cut, kube, etl = find(p, CUT), find(p, MIGRATED), find(p, ETL)
    return {"sections": [
        section("summary", {"text": "Platform engineer who cut build times by 60%.", "fact_ids": [find(p, "Senior Engineer", "position"), cut]}),
        experience(p, (cut, "Reduced build times by 60%"), (kube, "Moved 40 services to Kubernetes"), (etl, "Built ETL jobs")),
        section("skills", {"text": "Kubernetes, Python", "fact_ids": [find(p, "Kubernetes", "skill"), find(p, "Python", "skill")]})]}


def redo(p: dict, text) -> dict:
    """A revision as the model would submit it: each rejected text written again by `text(rejection)`; None leaves it out."""
    out = []
    for f in p["failed"]:
        if (new := text(f)) is None:
            continue
        if f["slot"].startswith("bullet:"):
            out.append(experience(p, (f["fact_ids"][0], new))["items"][0])
        else:
            out.append(section(f["slot"].split(":")[0], {"text": new, "fact_ids": f["fact_ids"]}))
    return {"sections": [section("experience", *(i for i in out if "bullets" in i))] + [s for s in out if "bullets" not in s]}


def letter_answer(*paragraphs: tuple[str, list[str]]) -> dict:
    return {"sections": [section("body", *({"text": t, "fact_ids": ids_} for t, ids_ in paragraphs))]}
