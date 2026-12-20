import pytest
from fastapi.testclient import TestClient

import api.main as main

OUTAGE = {"type": "new_outage", "site": {
    "id": "S13", "node": 12, "priority": 3, "skill": "lineman", "service_minutes": 60}}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "SESSIONS_DIR", tmp_path)
    return TestClient(main.app)


def new_session(client, heavy=0):
    r = client.post("/sessions", json={"heavy": heavy})
    assert r.status_code == 200
    return r.json()["session"], r.json()["plan"]


def test_session_creates_v1(client):
    sid, plan = new_session(client)
    assert plan["version"] == 1 and len(plan["state"]["crews"]) == 15
    assert plan["uncovered"] == []


def test_outage_makes_v2_with_diff_and_ladder_log(client):
    sid, _ = new_session(client)
    r = client.post(f"/sessions/{sid}/events", json=OUTAGE)
    assert r.status_code == 200
    rec = r.json()
    assert rec["version"] == 2 and rec["parent"] == 1
    assert len(rec["diff"]["moved"]) >= 1 and rec["ladder_log"][-1]["accepted"]
    plans = client.get(f"/sessions/{sid}/plans").json()
    assert [p["version"] for p in plans] == [1, 2]
    assert client.get(f"/sessions/{sid}/plans/1").json()["version"] == 1


def test_road_block_event(client):
    sid, _ = new_session(client)
    r = client.post(f"/sessions/{sid}/events", json={"type": "road_blocked", "edge": [8, 9]})
    assert r.status_code == 200 and "S01" in r.json()["uncovered"]
    assert client.post(f"/sessions/{sid}/events",
                       json={"type": "road_blocked", "edge": [9, 8]}).status_code == 409


def test_rejects_bad_input(client):
    sid, _ = new_session(client)
    assert client.post(f"/sessions/{sid}/events", json=OUTAGE).status_code == 200
    assert client.post(f"/sessions/{sid}/events", json=OUTAGE).status_code == 409
    bad_node = {**OUTAGE, "site": {**OUTAGE["site"], "id": "S99", "node": 999}}
    assert client.post(f"/sessions/{sid}/events", json=bad_node).status_code == 422
    assert client.post(f"/sessions/{sid}/events",
                       json={"type": "road_blocked", "edge": [0, 9]}).status_code == 422


def test_unknown_session_and_traversal_are_404(client):
    assert client.get("/sessions/deadbeef/plans").status_code == 404
    assert client.get("/sessions/..%2F..%2Fetc/plans").status_code in (404, 422)