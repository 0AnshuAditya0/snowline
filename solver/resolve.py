"""Event -> epicenter -> free neighborhood -> frozen re-solve (one rung).
ladder.py (Step 5) calls resolve_once repeatedly with growing radius."""
import copy
import math

from solver.graph import load_roads, travel_matrix
from solver.model import build_costs, load_state, solve
from solver.plans import commit_plan


def initial_plan(store, extra_sites=()):
    crews, sites = load_state()
    sites = sites + list(extra_sites)
    state = {"crews": crews, "sites": sites, "blocked_edges": []}
    travel = travel_matrix(load_roads())
    return commit_plan(store, {"type": "initial"}, state, solve(crews, sites, travel))


def apply_event(state, event):
    """Returns (new_state, epicenter_nodes). Never mutates the input state."""
    st = copy.deepcopy(state)
    if event["type"] == "new_outage":
        st["sites"].append(event["site"])
        return st, [event["site"]["node"]]
    if event["type"] == "road_blocked":
        a, b = event["edge"]
        st["blocked_edges"].append([a, b])
        return st, [a, b]
    raise ValueError(f"unknown event type {event['type']}")


def pick_free_crews(old_state, new_state, prev, epicenter, radius):
    """Free = crews within `radius` minutes of the epicenter (measured on the
    pre-event road network), plus any crew whose existing work the event broke.
    radius=None means free everyone (last rung of the ladder)."""
    roads = load_roads()
    new_t = travel_matrix(roads, new_state["blocked_edges"])
    crews = new_state["crews"]
    if radius is None:
        return {c["id"] for c in crews}, new_t

    old_t = travel_matrix(roads, old_state["blocked_edges"])
    free = set()
    for c in crews:
        d = min((old_t[c["node"]].get(n, math.inf) for n in epicenter), default=math.inf)
        if d <= radius:
            free.add(c["id"])

    # a crew whose planned site just became unreachable must be free, however far away
    cost = build_costs(crews, new_state["sites"], new_t)
    for c in crews:
        if any((c["id"], sid) not in cost for sid in prev.get(c["id"], [])):
            free.add(c["id"])
    return free, new_t


def resolve_once(prev_rec, event, radius):
    """One solve at one radius. Does NOT commit. Returns (new_state, result, rung_log)."""
    state, epicenter = apply_event(prev_rec["state"], event)
    free, travel = pick_free_crews(prev_rec["state"], state,
                                   prev_rec["assignments"], epicenter, radius)
    frozen = {c["id"] for c in state["crews"]} - free
    result = solve(state["crews"], state["sites"], travel,
                   prev=prev_rec["assignments"], frozen=frozen)
    rung = {
        "radius_min": radius,
        "freed_crews": len(free),
        "freed_ids": sorted(free),
        "status": result["status"],
        "solve_ms": result["metrics"]["solve_ms"],
        "uncovered": result["uncovered"],
    }
    return state, result, rung


def resolve(store, event, radius=60):
    prev = store.latest()
    state, result, rung = resolve_once(prev, event, radius)
    if result["assignments"] is None:
        raise RuntimeError(f"re-solve failed: {result['status']}")
    return commit_plan(store, event, state, result, ladder_log=[rung])


if __name__ == "__main__":
    import tempfile

    from solver.plans import LocalPlanStore, print_diff

    S13 = {"id": "S13", "node": 12, "priority": 3, "skill": "lineman",
           "service_minutes": 60, "status": "pending"}
    ev = {"type": "new_outage", "site": S13}

    with tempfile.TemporaryDirectory() as d:
        store = LocalPlanStore(d)
        v1 = initial_plan(store)
        print("event: new priority-3 outage at Kasol (S13)\n")
        for r in (0, 30, 60, 120, None):
            _, res, rung = resolve_once(v1, ev, r)
            print(f"radius={str(r):>4}  freed={rung['freed_crews']:>2}  "
                  f"moved={len(res['moved'])}  uncovered={res['uncovered']}  "
                  f"solve={rung['solve_ms']} ms")

        # baseline: what a naive from-scratch re-solve does to the same plan
        state, _ = apply_event(v1["state"], ev)
        naive = solve(state["crews"], state["sites"], travel_matrix(load_roads()))
        naive_moved = [c for c in naive["assignments"]
                       if set(naive["assignments"][c]) != set(v1["assignments"].get(c, []))]
        print(f"\nnaive from-scratch re-solve moves {len(naive_moved)} crews\n")

        print_diff(resolve(store, ev, radius=60))