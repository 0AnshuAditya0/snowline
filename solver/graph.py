"""Road graph + all-pairs travel time. Blocked roads are removed edges.
Unreachable pairs are simply absent from the result (use .get() -> None)."""
import heapq
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def load_roads(path=DATA / "roads.json"):
    return json.loads(Path(path).read_text())


def edge_key(a, b):
    return (a, b) if a < b else (b, a)


def blocked_set(roads, extra=()):
    s = {edge_key(e["a"], e["b"]) for e in roads["edges"] if e["blocked"]}
    s |= {edge_key(a, b) for a, b in extra}
    return s


def _dijkstra(adj, src):
    dist = {src: 0}
    pq = [(0, src)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist.get(u, float("inf")):
            continue
        for v, w in adj[u]:
            nd = d + w
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                heapq.heappush(pq, (nd, v))
    return dist


def travel_matrix(roads, extra_blocked=()):
    """Returns {src: {dst: minutes}}; missing dst = unreachable."""
    blocked = blocked_set(roads, extra_blocked)
    adj = {n["id"]: [] for n in roads["nodes"]}
    for e in roads["edges"]:
        if edge_key(e["a"], e["b"]) in blocked:
            continue
        adj[e["a"]].append((e["b"], e["minutes"]))
        adj[e["b"]].append((e["a"], e["minutes"]))
    return {src: _dijkstra(adj, src) for src in adj}


if __name__ == "__main__":
    roads = load_roads()
    names = {n["id"]: n["name"] for n in roads["nodes"]}
    base = travel_matrix(roads)
    print(f"{len(roads['nodes'])} nodes, {len(roads['edges'])} edges")
    print("Kullu -> Kothi:", base[0].get(9), "min")
    print("Bhuntar -> Jari:", base[1].get(11), "min")
    for blk in [(8, 9), (1, 11)]:
        m = travel_matrix(roads, [blk])
        print(f"\nblock {names[blk[0]]}-{names[blk[1]]}:")
        print("  Kullu -> Kothi:", m[0].get(9))
        print("  Bhuntar -> Jari:", m[1].get(11))