from solver.graph import load_roads, travel_matrix
from solver.ladder import RADII, resolve_with_ladder
from solver.model import verify_plan
from solver.plans import LocalPlanStore
from solver.resolve import initial_plan

LINEMAN = {"id": "S13", "node": 12, "priority": 3, "skill": "lineman",
           "service_minutes": 60, "status": "pending"}
SUB = {"id": "S14", "node": 12, "priority": 3, "skill": "substation",
       "service_minutes": 90, "status": "pending"}


def fresh(tmp_path):
    store = LocalPlanStore(tmp_path)
    initial_plan(store)
    return store


def test_easy_outage_accepted_on_first_rung(tmp_path):
    rec = resolve_with_ladder(fresh(tmp_path), {"type": "new_outage", "site": LINEMAN})
    assert len(rec["ladder_log"]) == 1 and rec["ladder_log"][0]["accepted"]
    assert rec["uncovered"] == []


def test_skill_starved_neighborhood_climbs_the_ladder(tmp_path):
    rec = resolve_with_ladder(fresh(tmp_path), {"type": "new_outage", "site": SUB})
    log = rec["ladder_log"]
    assert len(log) >= 2
    assert log[0]["uncovered"] == ["S14"] and not log[0]["accepted"]
    assert [r["accepted"] for r in log] == [False] * (len(log) - 1) + [True]
    radii = [r["radius_min"] if r["radius_min"] is not None else 10**9 for r in log]
    assert radii == sorted(radii)
    assert rec["uncovered"] == []
    travel = travel_matrix(load_roads(), rec["state"]["blocked_edges"])
    assert verify_plan(rec, rec["state"]["crews"], rec["state"]["sites"], travel) == []


def test_moved_crews_are_always_within_the_accepted_rung(tmp_path):
    rec = resolve_with_ladder(fresh(tmp_path), {"type": "new_outage", "site": SUB})
    freed = set(rec["ladder_log"][-1]["freed_ids"])
    assert {m["crew"] for m in rec["diff"]["moved"]} <= freed


def test_cut_off_village_does_not_trigger_full_resolve(tmp_path):
    rec = resolve_with_ladder(fresh(tmp_path), {"type": "road_blocked", "edge": [8, 9]})
    assert len(rec["ladder_log"]) == 1  # S01 is structurally uncoverable; widening is pointless
    assert "S01" in rec["uncovered"]