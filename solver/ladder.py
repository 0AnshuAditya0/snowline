"""Infeasibility ladder: widen the freed neighborhood until every coverable
site is covered. Full re-solve is the last resort. Every rung is logged."""
from solver.graph import load_roads, travel_matrix
from solver.model import build_costs
from solver.plans import commit_plan
from solver.resolve import resolve_once

RADII = (30, 60, 120, None)  # minutes from the epicenter; None = free everyone


def coverable_sites(state):
    """Sites that at least one crew could take (skill, reachable, fits a shift).
    Anything outside this set is structurally uncoverable; widening can't help."""
    travel = travel_matrix(load_roads(), state["blocked_edges"])
    cost = build_costs(state["crews"], state["sites"], travel)
    return {sid for (_, sid) in cost}


def resolve_with_ladder(store, event, radii=RADII):
    prev = store.latest()
    log = []
    for i, radius in enumerate(radii):
        state, result, rung = resolve_once(prev, event, radius)
        last = i == len(radii) - 1
        solved = result["assignments"] is not None
        newly = set(result["uncovered"]) - set(prev["uncovered"]) if solved else set()
        missing = sorted(newly & coverable_sites(state)) if solved else None
        rung["moved"] = len(result["moved"]) if solved else None

        if solved and not missing:
            rung["accepted"], rung["verdict"] = True, "all coverable sites covered"
        elif last and solved:
            rung["accepted"] = True
            rung["verdict"] = f"full re-solve; remaining shortfall is capacity: {missing}"
        else:
            rung["accepted"] = False
            rung["verdict"] = ("infeasible, widening" if not solved
                               else f"coverable site(s) uncovered {missing}, widening")
        log.append(rung)
        if rung["accepted"]:
            return commit_plan(store, event, state, result, ladder_log=log)
    raise RuntimeError(f"ladder exhausted: {log[-1]['status']}")


def print_ladder(rec):
    for r in rec["ladder_log"]:
        mark = "ACCEPT" if r["accepted"] else "retry "
        print(f"  [{mark}] radius={str(r['radius_min']):>4}  freed={r['freed_crews']:>2}  "
              f"solve={r['solve_ms']:>3} ms  moved={r['moved']}  {r['verdict']}")


if __name__ == "__main__":
    import tempfile

    from solver.plans import LocalPlanStore, print_diff
    from solver.resolve import initial_plan

    # a substation outage at Kasol: the only crew nearby is a lineman
    SUB = {"id": "S14", "node": 12, "priority": 3, "skill": "substation",
           "service_minutes": 90, "status": "pending"}
    with tempfile.TemporaryDirectory() as d:
        store = LocalPlanStore(d)
        initial_plan(store)
        rec = resolve_with_ladder(store, {"type": "new_outage", "site": SUB})
        print("priority-3 substation outage at Kasol:")
        print_ladder(rec)
        print()
        print_diff(rec)