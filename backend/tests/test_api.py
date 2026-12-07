import json

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def client(tmp_path):
    settings = Settings(mock=True, mock_delay_ms=0, data_dir=tmp_path, frontend_dist=tmp_path / "none")
    with TestClient(create_app(settings)) as c:
        yield c


def parse_sse(body: str) -> list[tuple[str, object]]:
    events = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["mock"] is True


def test_ask_returns_contract(client):
    r = client.post("/api/ask", json={"question": "Điều kiện được hoãn thi?"})
    assert r.status_code == 200
    body = r.json()
    assert body["refused"] is False
    assert body["citations"] and body["retrieved"]
    assert {"mode", "model", "index_version", "latency_ms"} <= body["meta"].keys()
    assert any(n["layer"] > 0 for n in body["retrieved"])


def test_flat_mode_has_no_summaries(client):
    body = client.post("/api/ask", json={"question": "x", "mode": "flat"}).json()
    assert all(n["layer"] == 0 for n in body["retrieved"])


def test_refusal(client):
    body = client.post("/api/ask", json={"question": "!refuse"}).json()
    assert body["refused"] is True and body["citations"] == []


def test_error_maps_to_502(client):
    assert client.post("/api/ask", json={"question": "!error"}).status_code == 502


def test_validation_error(client):
    assert client.post("/api/ask", json={"question": ""}).status_code == 422


def test_stream_event_order(client):
    r = client.post("/api/ask/stream", json={"question": "hoãn thi"})
    assert r.status_code == 200
    events = parse_sse(r.text)
    names = [e for e, _ in events]
    assert names[0] == "retrieved" and names[-1] == "done"
    assert set(names[1:-1]) == {"token"}
    streamed = "".join(d["t"] for e, d in events if e == "token")
    assert streamed == events[-1][1]["answer"]


def test_stream_error_event(client):
    events = parse_sse(client.post("/api/ask/stream", json={"question": "!error"}).text)
    assert events[-1][0] == "error"


def test_node_lookup(client):
    assert client.get("/api/nodes/L1-0031").json()["children"]
    assert client.get("/api/nodes/nope").status_code == 404


def test_feedback_written(client, tmp_path):
    r = client.post("/api/feedback", json={"question": "q", "answer": "a", "rating": 1})
    assert r.json() == {"ok": True}
    assert (tmp_path / "feedback.jsonl").read_text(encoding="utf-8").strip()


def test_feedback_can_be_changed_and_withdrawn(client, tmp_path):
    body = {"question": "q", "answer": "a", "feedback_id": "answer-1"}
    for rating in (1, -1, 0):
        assert client.post("/api/feedback", json={**body, "rating": rating}).status_code == 200

    assert client.post("/api/feedback", json={"question": "q", "answer": "a", "rating": 0}).status_code == 422
    lines = (tmp_path / "feedback.jsonl").read_text(encoding="utf-8").splitlines()
    records = [json.loads(line) for line in lines]
    assert [(record["feedback_id"], record["rating"]) for record in records] == [
        ("answer-1", 1), ("answer-1", -1), ("answer-1", 0),
    ]


def test_ask_accepts_history(client):
    history = [{"question": "Điều kiện hoãn thi?", "answer": "Ốm đau [1]."}]
    body = client.post("/api/ask", json={"question": "Hạn nộp đơn?", "history": history}).json()
    assert body["meta"]["history_turns"] == 1


def test_history_validation(client):
    too_many = [{"question": "q", "answer": "a"}] * 21
    assert client.post("/api/ask", json={"question": "x", "history": too_many}).status_code == 422
    empty_question = [{"question": "", "answer": "a"}]
    assert client.post("/api/ask", json={"question": "x", "history": empty_question}).status_code == 422


def test_truncated_flag(client):
    body = client.post("/api/ask", json={"question": "!truncated"}).json()
    assert body["meta"]["truncated"] is True
