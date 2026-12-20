from solver.graph import load_roads, travel_matrix
from solver.model import load_state, solve, verify_plan

ROADS = load_roads()
CREWS, SITES = load_state()


def test_initial_solve_covers_everything():
    travel = travel_matrix(ROADS)
    plan = solve(CREWS, SITES, travel)
    assert plan["status"] == "OPTIMAL"
    assert plan["uncovered"] == []
    assert verify_plan(plan, CREWS, SITES, travel) == []
    assert plan["metrics"]["solve_ms"] < 2000


def test_blocked_road_leaves_site_uncovered_not_infeasible():
    travel = travel_matrix(ROADS, [(8, 9)])  # Kothi cut off
    plan = solve(CREWS, SITES, travel)
    assert plan["status"] == "OPTIMAL"
    assert plan["uncovered"] == ["S01"]
    assert verify_plan(plan, CREWS, SITES, travel) == []


def test_missing_skill_leaves_site_uncovered():
    no_sub = [c for c in CREWS if c["skill"] != "substation"]
    travel = travel_matrix(ROADS)
    plan = solve(no_sub, SITES, travel)
    assert set(plan["uncovered"]) == {"S02", "S11"}


def test_same_problem_with_prev_moves_nobody():
    travel = travel_matrix(ROADS)
    p1 = solve(CREWS, SITES, travel)
    p2 = solve(CREWS, SITES, travel, prev=p1["assignments"])
    assert p2["moved"] == []