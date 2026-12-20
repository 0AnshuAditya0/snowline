from sim.storm import STORM, run_storm
from solver.plans import LocalPlanStore


def test_storm_every_plan_valid_and_chain_intact(tmp_path):
    store = LocalPlanStore(tmp_path)
    report = run_storm(store, verbose=False)
    assert report["totals"]["violations"] == 0
    assert store.versions() == list(range(1, len(STORM) + 2))  # v1 + one per event
    assert all(store.load(v)["parent"] == v - 1 for v in store.versions()[1:])


def test_storm_moves_stay_inside_accepted_radius(tmp_path):
    store = LocalPlanStore(tmp_path)
    run_storm(store, verbose=False)
    for v in store.versions()[1:]:
        rec = store.load(v)
        freed = set(rec["ladder_log"][-1]["freed_ids"])
        assert {m["crew"] for m in rec["diff"]["moved"]} <= freed