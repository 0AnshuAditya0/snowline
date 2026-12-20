"""Immutable plan versions + diff. Version N+1 never overwrites N."""
import json
import time
from pathlib import Path

PLANS_DIR = Path(__file__).resolve().parent.parent / "plans"


class PlanExists(Exception):
    pass


class LocalPlanStore:
    def __init__(self, root=PLANS_DIR):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, v):
        return self.root / f"plan_v{v:04d}.json"

    def save(self, record):
        try:
            with open(self._path(record["version"]), "x") as f:  # "x" = fail if exists
                json.dump(record, f, indent=2)
        except FileExistsError:
            raise PlanExists(f"plan v{record['version']} already exists")

    def load(self, v):
        return json.loads(self._path(v).read_text())

    def versions(self):
        return sorted(int(p.stem.split("_v")[1]) for p in self.root.glob("plan_v*.json"))

    def latest(self):
        vs = self.versions()
        return self.load(vs[-1]) if vs else None


def diff_plans(old, new):
    """Who moved, who stayed, and why. Compares assignment sets per crew."""
    old_a, new_a = old["assignments"], new["assignments"]
    old_sites = {s["id"] for s in old["state"]["sites"]}
    old_owner = {s: c for c, ss in old_a.items() for s in ss}
    new_owner = {s: c for c, ss in new_a.items() for s in ss}

    moved, stayed = [], []
    for cid in new_a:
        before, after = set(old_a.get(cid, [])), set(new_a[cid])
        if before == after:
            stayed.append(cid)
            continue
        reasons = []
        for s in sorted(after - before):
            if s not in old_sites:
                reasons.append(f"takes new outage {s}")
            elif s in old_owner:
                reasons.append(f"takes over {s} from {old_owner[s]}")
            else:
                reasons.append(f"takes {s} (was uncovered)")
        for s in sorted(before - after):
            if s in new_owner:
                reasons.append(f"hands {s} to {new_owner[s]}")
            else:
                reasons.append(f"drops {s} (now uncovered)")
        moved.append({"crew": cid, "before": sorted(before), "after": sorted(after),
                      "reasons": reasons})

    old_unc, new_unc = set(old["uncovered"]), set(new["uncovered"])
    return {
        "moved": moved,
        "stayed": stayed,
        "newly_uncovered": sorted(new_unc - old_unc),
        "newly_covered": sorted(old_unc - new_unc),
    }


def commit_plan(store, event, state, result, ladder_log=None):
    """Turn a solver result into the next immutable version and save it."""
    parent = store.latest()
    metrics = dict(result["metrics"])
    record = {
        "version": parent["version"] + 1 if parent else 1,
        "parent": parent["version"] if parent else None,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "event": event,
        "state": state,  # snapshot: crews, sites, blocked_edges
        "status": result["status"],
        "assignments": result["assignments"],
        "uncovered": result["uncovered"],
        "metrics": metrics,
        "ladder_log": ladder_log or [],
        "diff": None,
    }
    if parent:
        record["diff"] = diff_plans(parent, record)
        record["metrics"]["moved_count"] = len(record["diff"]["moved"])
    else:
        metrics.pop("moved_count", None)  # meaningless for an initial plan
    store.save(record)
    return record


def print_diff(rec):
    d = rec["diff"]
    print(f"v{rec['parent']} -> v{rec['version']}  event={rec['event']}")
    print(f"  moved {len(d['moved'])}, stayed {len(d['stayed'])}, "
          f"solve {rec['metrics']['solve_ms']} ms")
    for m in d["moved"]:
        print(f"  MOVED {m['crew']}: {m['before']} -> {m['after']}")
        for r in m["reasons"]:
            print(f"        - {r}")
    if d["newly_uncovered"]:
        print("  newly uncovered:", d["newly_uncovered"])
    if d["newly_covered"]:
        print("  newly covered:", d["newly_covered"])


if __name__ == "__main__":
    import tempfile
    from solver.graph import load_roads, travel_matrix
    from solver.model import load_state, solve

    crews, sites = load_state()
    travel = travel_matrix(load_roads())
    state = {"crews": crews, "sites": sites, "blocked_edges": []}

    with tempfile.TemporaryDirectory() as d:  # demo only, leaves no files behind
        store = LocalPlanStore(d)
        v1 = commit_plan(store, {"type": "initial"}, state, solve(crews, sites, travel))
        new_site = {"id": "S13", "node": 12, "priority": 3, "skill": "lineman",
                    "service_minutes": 60, "status": "pending"}
        sites2 = sites + [new_site]
        state2 = {**state, "sites": sites2}
        v2 = commit_plan(store, {"type": "new_outage", "site": "S13"}, state2,
                         solve(crews, sites2, travel, prev=v1["assignments"]))
        print_diff(v2)