from solver.graph import load_roads, travel_matrix
from solver.model import verify_plan
from solver.plans import LocalPlanStore
from solver.resolve import initial_plan, resolve

S13 = {"id": "S13", "node": 12, "priority": 3, "skill": "lineman",
       "service_minutes": 60, "status": "pending"}
OUTAGE = {"type": "new_outage", "site": S13}


def fresh(tmp_path):
    store = LocalPlanStore(tmp_path)
    initial_plan(store)
    return store


def test_frozen_crews_never_move(tmp_path):
    store = fresh(tmp_path)
    rec = resolve(store, OUTAGE, radius=30)
    freed = set(rec["ladder_log"][0]["freed_ids"])
    assert freed and len(freed) < 15
    assert {m["crew"] for m in rec["diff"]["moved"]} <= freed


def test_new_outage_gets_covered_and_plan_is_valid(tmp_path):
    store = fresh(tmp_path)
    rec = resolve(store, OUTAGE, radius=30)
    assert rec["uncovered"] == []
    travel = travel_matrix(load_roads(), rec["state"]["blocked_edges"])
    assert verify_plan(rec, rec["state"]["crews"], rec["state"]["sites"], travel) == []
    assert len(rec["diff"]["moved"]) <= 3


def test_too_small_radius_leaves_critical_site_uncovered(tmp_path):
    # this is exactly what the Step 5 ladder will detect and widen
    store = fresh(tmp_path)
    rec = resolve(store, OUTAGE, radius=0)
    assert rec["uncovered"] == ["S13"]
    assert rec["diff"]["moved"] == []


def test_road_block_cuts_off_site_and_frees_affected_crew(tmp_path):
    store = fresh(tmp_path)
    rec = resolve(store, {"type": "road_blocked", "edge": [8, 9]}, radius=60)
    assert "S01" in rec["uncovered"]
    assert "C09" in {m["crew"] for m in rec["diff"]["moved"]}