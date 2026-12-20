"""Generate synthetic-but-plausible district data (Kullu-valley-like geography).
Deterministic. Run: python data/generate.py
"""
import json
import math
from pathlib import Path

OUT = Path(__file__).parent

# id, name, lat, lon  (approximate; synthetic)
NODES = [
    (0, "Kullu", 31.957, 77.109), (1, "Bhuntar", 31.877, 77.150),
    (2, "Raison", 32.030, 77.115), (3, "Katrain", 32.100, 77.130),
    (4, "Naggar", 32.115, 77.170), (5, "Patlikuhl", 32.150, 77.155),
    (6, "Manali", 32.243, 77.189), (7, "Burua", 32.205, 77.175),
    (8, "Palchan", 32.275, 77.185), (9, "Kothi", 32.320, 77.170),
    (10, "Solang", 32.315, 77.155), (11, "Jari", 31.985, 77.310),
    (12, "Kasol", 32.010, 77.315), (13, "Manikaran", 32.025, 77.350),
    (14, "Banjar", 31.640, 77.340), (15, "Aut", 31.700, 77.200),
    (16, "Sainj", 31.780, 77.310), (17, "Largi", 31.760, 77.215),
    (18, "Sethan", 32.285, 77.210), (19, "Vashisht", 32.265, 77.185),
]

EDGES = [
    (1, 0), (0, 2), (2, 3), (3, 5), (5, 7), (7, 6), (6, 8), (8, 9),
    (8, 10), (8, 18), (6, 19), (3, 4), (4, 5), (2, 4),
    (1, 11), (11, 12), (12, 13), (0, 11),
    (1, 15), (15, 17), (15, 14), (1, 16), (16, 14),
]

# id, skill, node, shift_minutes_left
CREWS = [
    ("C01", "lineman", 0, 480), ("C02", "lineman", 0, 420),
    ("C03", "lineman", 1, 480), ("C04", "lineman", 2, 360),
    ("C05", "lineman", 3, 480), ("C06", "lineman", 4, 420),
    ("C07", "lineman", 6, 480), ("C08", "lineman", 6, 300),
    ("C09", "lineman", 8, 480), ("C10", "lineman", 11, 420),
    ("C11", "lineman", 15, 480), ("C12", "lineman", 16, 360),
    ("C13", "substation", 0, 480), ("C14", "substation", 6, 420),
    ("C15", "substation", 14, 480),
]

# id, node, priority (3 medical, 2 residential, 1 commercial), skill, service_min
SITES = [
    ("S01", 9, 2, "lineman", 90), ("S02", 7, 2, "substation", 120),
    ("S03", 4, 1, "lineman", 60), ("S04", 3, 3, "lineman", 75),
    ("S05", 2, 2, "lineman", 60), ("S06", 11, 2, "lineman", 90),
    ("S07", 12, 1, "lineman", 45), ("S08", 15, 2, "lineman", 60),
    ("S09", 16, 3, "lineman", 90), ("S10", 1, 1, "lineman", 45),
    ("S11", 6, 3, "substation", 90), ("S12", 17, 1, "lineman", 60),
]


def km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def main():
    coord = {n[0]: (n[2], n[3]) for n in NODES}
    edges = []
    for a, b in EDGES:
        # winding hill road factor 1.35, ~28 km/h average in winter
        minutes = max(5, round(km(*coord[a], *coord[b]) * 1.35 / 28 * 60))
        edges.append({"a": a, "b": b, "minutes": minutes, "blocked": False})
    roads = {
        "nodes": [{"id": i, "name": n, "lat": la, "lon": lo} for i, n, la, lo in NODES],
        "edges": edges,
    }
    crews = [{"id": i, "skill": s, "node": n, "shift_minutes_left": m} for i, s, n, m in CREWS]
    sites = [
        {"id": i, "node": n, "priority": p, "skill": s, "service_minutes": m, "status": "pending"}
        for i, n, p, s, m in SITES
    ]
    (OUT / "roads.json").write_text(json.dumps(roads, indent=2))
    (OUT / "crews.json").write_text(json.dumps(crews, indent=2))
    (OUT / "sites.json").write_text(json.dumps(sites, indent=2))
    print(f"{len(NODES)} nodes, {len(edges)} edges, {len(crews)} crews, {len(sites)} sites")


if __name__ == "__main__":
    main()