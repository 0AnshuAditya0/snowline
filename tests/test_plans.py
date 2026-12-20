import pytest

from solver.graph import load_roads, travel_matrix
from solver.model import load_state, solve
from solver.plans import LocalPlanStore, PlanExists, commit_plan, diff_plans

CREWS, SITES = load_state()
TRAVEL = travel_matrix(load_roads())
STATE = {"crews": CREWS, "sites": SITES, "blocked_edges": []}
S13 = {"id": "S13", "node": 12, "priority": 3, "skill": "lineman",
       "service_minutes": 60, "status": "pending"}


def two_versions(tmp_path):
    store = LocalPlanStore(tmp_path)
    v1 = commit_plan(store, {"type": "initial"}, STATE, solve(CREWS, SITES, TRAVEL))
    sites2 = SITES + [S13]
    v2 = commit_plan(store, {"type": "new_outage", "site": "S13"},
                     {**STATE, "sites": sites2},
                     solve(CREWS, sites2, TRAVEL, prev=v1["assignments"]))
    return store, v1, v2


def test_versions_chain_and_latest(tmp_path):
    store, v1, v2 = two_versions(tmp_path)
    assert (v1["version"], v1["parent"]) == (1, None)
    assert (v2["version"], v2["parent"]) == (2, 1)
    assert store.versions() == [1, 2]
    assert store.latest()["version"] == 2


def test_plans_are_immutable(tmp_path):
    store, v1, _ = two_versions(tmp_path)
    with pytest.raises(PlanExists):
        store.save(v1)


def test_diff_accounts_for_every_crew_and_explains_moves(tmp_path):
    _, v1, v2 = two_versions(tmp_path)
    d = v2["diff"]
    assert len(d["moved"]) + len(d["stayed"]) == len(CREWS)
    assert 1 <= len(d["moved"]) <= 3
    assert all(m["reasons"] for m in d["moved"])
    assert any("S13" in r for m in d["moved"] for r in m["reasons"])
    assert v2["uncovered"] == []


def test_diff_of_identical_plans_is_empty(tmp_path):
    store, v1, _ = two_versions(tmp_path)
    d = diff_plans(v1, v1)
    assert d["moved"] == [] and len(d["stayed"]) == len(CREWS)