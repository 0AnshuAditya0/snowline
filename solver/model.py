"""CP-SAT crew assignment. Assignment with a per-crew time budget (not full routing).
Travel is counted one-way per site, a conservative proxy; stated in README."""
import json
import time
from pathlib import Path

from ortools.sat.python import cp_model

from solver.graph import load_roads, travel_matrix

DATA = Path(__file__).resolve().parent.parent / "data"

UNCOVERED_W = {3: 9_000_000, 2: 4_000_000, 1: 1_000_000}
MOVED_W = 1_000


def load_state():
    crews = json.loads((DATA / "crews.json").read_text())
    sites = json.loads((DATA / "sites.json").read_text())
    return crews, sites


def build_costs(crews, sites, travel):
    """(crew, site) -> (travel_min, total_min). Missing key = crew can't take site."""
    cost = {}
    for c in crews:
        for s in sites:
            if c["skill"] != s["skill"]:
                continue
            t = travel.get(c["node"], {}).get(s["node"])
            if t is None:  # unreachable (blocked roads)
                continue
            total = t + s["service_minutes"]
            if total > c["shift_minutes_left"]:
                continue
            cost[(c["id"], s["id"])] = (t, total)
    return cost


def solve(crews, sites, travel, prev=None, frozen=None, time_limit_s=10.0):
    """prev: {crew_id: [site_id,...]} previous plan, or None for initial solve."""
    cost = build_costs(crews, sites, travel)
    m = cp_model.CpModel()
    a = {k: m.NewBoolVar(f"a_{k[0]}_{k[1]}") for k in cost}
    unc = {s["id"]: m.NewBoolVar(f"u_{s['id']}") for s in sites}

    # every site: exactly one crew, or explicitly uncovered
    for s in sites:
        m.Add(
            sum(a[(c["id"], s["id"])] for c in crews if (c["id"], s["id"]) in a)
            + unc[s["id"]] == 1
        )

    # shift budget per crew
    for c in crews:
        terms = [cost[(c["id"], s["id"])][1] * a[(c["id"], s["id"])]
                 for s in sites if (c["id"], s["id"]) in a]
        if terms:
            m.Add(sum(terms) <= c["shift_minutes_left"])

    # frozen crews: assignment fixed to previous plan (the minimal-perturbation guarantee)
    if frozen:
        assert prev is not None, "frozen requires prev"
        for c in crews:
            if c["id"] not in frozen:
                continue
            keep = set(prev.get(c["id"], []))
            for s in sites:
                k = (c["id"], s["id"])
                if k in a:
                    m.Add(a[k] == (1 if s["id"] in keep else 0))
                elif s["id"] in keep:
                    raise ValueError(f"frozen crew {c['id']} holds infeasible site {s['id']}")

    obj = [UNCOVERED_W[s["priority"]] * unc[s["id"]] for s in sites]
    obj += [cost[k][0] * a[k] for k in a]  # travel minutes

    # minimal perturbation: moved[c] = 1 if crew's site set differs from prev
    if prev is not None:
        for c in crews:
            mv = m.NewBoolVar(f"moved_{c['id']}")
            prev_sites = set(prev.get(c["id"], []))
            for s in sites:
                x = a.get((c["id"], s["id"]), 0)
                p = 1 if s["id"] in prev_sites else 0
                m.Add(mv >= x - p)
                m.Add(mv >= p - x)
            obj.append(MOVED_W * mv)
        # warm start from previous plan
        for k, var in a.items():
            m.AddHint(var, 1 if k[1] in set(prev.get(k[0], [])) else 0)

    m.Minimize(sum(obj))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_s
    solver.parameters.num_workers = 8
    t0 = time.perf_counter()
    status = solver.Solve(m)
    solve_ms = round((time.perf_counter() - t0) * 1000)
    name = solver.StatusName(status)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {"status": name, "assignments": None, "uncovered": None,
                "moved": None, "metrics": {"solve_ms": solve_ms}}

    assignments = {c["id"]: [] for c in crews}
    for (cid, sid), var in a.items():
        if solver.Value(var):
            assignments[cid].append(sid)
    uncovered = [sid for sid, v in unc.items() if solver.Value(v)]
    moved = []
    if prev is not None:
        moved = [cid for cid in assignments
                 if set(assignments[cid]) != set(prev.get(cid, []))]
    travel_min = sum(cost[(cid, sid)][0] for cid, ss in assignments.items() for sid in ss)
    return {
        "status": name,
        "assignments": assignments,
        "uncovered": uncovered,
        "moved": moved,
        "metrics": {"solve_ms": solve_ms, "moved_count": len(moved),
                    "travel_min": travel_min, "objective": solver.ObjectiveValue()},
    }


def verify_plan(plan, crews, sites, travel):
    """Independent checker: re-derives every constraint from raw data.
    Returns a list of violations (empty = valid). Never trusts the solver."""
    errs = []
    cmap = {c["id"]: c for c in crews}
    smap = {s["id"]: s for s in sites}
    seen = {}
    for cid, ss in plan["assignments"].items():
        used = 0
        for sid in ss:
            c, s = cmap[cid], smap[sid]
            if sid in seen:
                errs.append(f"{sid} assigned twice ({seen[sid]}, {cid})")
            seen[sid] = cid
            if c["skill"] != s["skill"]:
                errs.append(f"{cid} lacks skill for {sid}")
            t = travel.get(c["node"], {}).get(s["node"])
            if t is None:
                errs.append(f"{cid} cannot reach {sid}")
                continue
            used += t + s["service_minutes"]
        if used > cmap[cid]["shift_minutes_left"]:
            errs.append(f"{cid} over shift: {used} > {cmap[cid]['shift_minutes_left']}")
    for s in sites:
        covered = s["id"] in seen
        if covered == (s["id"] in plan["uncovered"]):
            errs.append(f"{s['id']} coverage inconsistent")
    return errs


if __name__ == "__main__":
    crews, sites = load_state()
    travel = travel_matrix(load_roads())
    plan = solve(crews, sites, travel)
    print(plan["status"], plan["metrics"])
    for cid, ss in plan["assignments"].items():
        if ss:
            print(f"  {cid}: {ss}")
    print("uncovered:", plan["uncovered"])
    print("violations:", verify_plan(plan, crews, sites, travel))