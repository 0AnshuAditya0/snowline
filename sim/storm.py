"""Scripted storm: identical events fed to Snowline (frozen region + ladder)
and to a naive baseline (from-scratch re-solve that ignores the previous plan).
Usage: python -m sim.storm [--out demo_plans]"""
import argparse
import json
import tempfile
import random
from pathlib import Path

from solver.graph import load_roads, travel_matrix
from solver.ladder import resolve_with_ladder
from solver.model import solve, verify_plan
from solver.plans import LocalPlanStore
from solver.resolve import apply_event, initial_plan


def outage(i, node, pri, skill, mins):
    return {"type": "new_outage", "site": {
        "id": f"S{i}", "node": node, "priority": pri, "skill": skill,
        "service_minutes": mins, "status": "pending"}}


def block(a, b):
    return {"type": "road_blocked", "edge": [a, b]}


# synthetic storm: outages and snow-blocked roads arriving over the evening
STORM = [
    outage(13, 12, 3, "lineman", 60),     # Kasol, medical load
    block(1, 11),                          # Bhuntar-Jari road closes
    outage(14, 12, 3, "substation", 90),   # Kasol substation: skill-starved area
    outage(15, 4, 2, "lineman", 75),       # Naggar
    block(5, 7),                           # Patlikuhl-Burua closes: north is cut off
    outage(16, 10, 3, "lineman", 60),      # Solang, medical load
    outage(17, 14, 2, "lineman", 60),      # Banjar
    outage(18, 18, 1, "lineman", 45),      # Sethan
    block(8, 9),                           # Palchan-Kothi closes: Kothi isolated
    outage(19, 13, 3, "lineman", 60),      # Manikaran
]


def label(ev, names):
    if ev["type"] == "new_outage":
        s = ev["site"]
        return f"+{s['id']} p{s['priority']} {s['skill'][:3]} @{names[s['node']]}"
    a, b = ev["edge"]
    return f"BLOCK {names[a]}-{names[b]}"


def naive_step(state, prev_assign, event):
    state, _ = apply_event(state, event)
    travel = travel_matrix(load_roads(), state["blocked_edges"])
    res = solve(state["crews"], state["sites"], travel)  # prev=None: ignores history
    moved = [c for c, ss in res["assignments"].items()
             if set(ss) != set(prev_assign.get(c, []))]
    return state, res, moved

def heavy_sites(n, seed=7):
    """Extra pre-existing work so shift budgets bind. Deterministic.
    60% of it clusters around Manali, where few crews are based."""
    rng = random.Random(seed)
    cluster = [3, 4, 5, 6, 7, 8, 9, 10, 18, 19]
    rest = [0, 1, 2, 11, 12, 13, 14, 15, 16, 17]
    out = []
    for i in range(n):
        node = rng.choice(cluster if rng.random() < 0.6 else rest)
        skill = "substation" if rng.random() < 0.15 else "lineman"
        pri = rng.choices([3, 2, 1], weights=[20, 45, 35])[0]
        out.append({"id": f"S{101 + i}", "node": node, "priority": pri, "skill": skill,
                    "service_minutes": rng.randrange(45, 105, 5), "status": "pending"})
    return out


def run_storm(store, events=STORM, verbose=True, extra_sites=()):
    roads = load_roads()
    names = {n["id"]: n["name"] for n in roads["nodes"]}
    rec = initial_plan(store, extra_sites)
    n_state, n_assign = rec["state"], rec["assignments"]
    rows, violations = [], 0

    if verbose:
        print(f"initial plan v1: solve {rec['metrics']['solve_ms']} ms, "
              f"uncovered {rec['uncovered']}\n")
        print(f"{'#':>2}  {'event':<26} | {'SNOWLINE':^34} | {'NAIVE':^20}")
        print(f"{'':>2}  {'':<26} | {'moved':>5} {'ms':>4} {'rungs':>5} {'radius':>6} "
              f"{'uncov':<8}| {'moved':>5} {'ms':>4} {'uncov':<8}")
        print("-" * 96)

    for i, ev in enumerate(events, 1):
        rec = resolve_with_ladder(store, ev)
        travel = travel_matrix(load_roads(), rec["state"]["blocked_edges"])
        violations += len(verify_plan(rec, rec["state"]["crews"], rec["state"]["sites"], travel))
        n_state, n_res, n_moved = naive_step(n_state, n_assign, ev)
        n_assign = n_res["assignments"]

        log = rec["ladder_log"]
        row = {
            "n": i, "event": label(ev, names), "version": rec["version"],
            "snow_moved": len(rec["diff"]["moved"]), "snow_ms": sum(r["solve_ms"] for r in log),
            "rungs": len(log), "radius": log[-1]["radius_min"],
            "snow_uncovered": rec["uncovered"],
            "naive_moved": len(n_moved), "naive_ms": n_res["metrics"]["solve_ms"],
            "naive_uncovered": n_res["uncovered"],
        }
        rows.append(row)
        if verbose:
            rad = "all" if row["radius"] is None else str(row["radius"])
            print(f"{i:>2}  {row['event']:<26} | {row['snow_moved']:>5} {row['snow_ms']:>4} "
                  f"{row['rungs']:>5} {rad:>6} {','.join(row['snow_uncovered']) or '-':<8}| "
                  f"{row['naive_moved']:>5} {row['naive_ms']:>4} "
                  f"{','.join(row['naive_uncovered']) or '-':<8}")

    totals = {
        "events": len(rows),
        "snowline_moved_total": sum(r["snow_moved"] for r in rows),
        "naive_moved_total": sum(r["naive_moved"] for r in rows),
        "snowline_moved_max": max(r["snow_moved"] for r in rows),
        "naive_moved_max": max(r["naive_moved"] for r in rows),
        "snowline_solve_ms_total": sum(r["snow_ms"] for r in rows),
        "violations": violations,
    }
    if verbose:
        print("-" * 96)
        print(f"TOTAL crews moved over {totals['events']} events: "
              f"Snowline {totals['snowline_moved_total']} "
              f"(max {totals['snowline_moved_max']}/event)  vs  "
              f"naive {totals['naive_moved_total']} (max {totals['naive_moved_max']}/event)")
        print(f"constraint violations across all Snowline plans: {totals['violations']}")
    return {"rows": rows, "totals": totals}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="keep plan versions + report in this directory")
    ap.add_argument("--heavy", type=int, default=0, help="extra pre-existing sites")
    args = ap.parse_args()
    extra = heavy_sites(args.heavy) if args.heavy else ()
    if args.out:
        out = Path(args.out)
        if out.exists() and any(out.glob("plan_v*.json")):
            raise SystemExit(f"{out} already has plans (plans are immutable); pick a new dir")
        report = run_storm(LocalPlanStore(out), extra_sites=extra)
        (out / "storm_report.json").write_text(json.dumps(report, indent=2))
        print(f"\nsaved plan versions + storm_report.json to {out}/")
    else:
        with tempfile.TemporaryDirectory() as d:
            run_storm(LocalPlanStore(d), extra_sites=extra)