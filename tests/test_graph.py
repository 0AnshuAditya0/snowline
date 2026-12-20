from solver.graph import load_roads, travel_matrix

ROADS = load_roads()


def test_symmetric():
    m = travel_matrix(ROADS)
    for a in m:
        for b, d in m[a].items():
            assert m[b][a] == d


def test_block_isolates_kothi():
    m = travel_matrix(ROADS, [(8, 9)])
    assert m[0].get(9) is None  # Kothi hangs off Palchan only


def test_block_forces_reroute():
    base = travel_matrix(ROADS)[1][11]
    rerouted = travel_matrix(ROADS, [(1, 11)])[1].get(11)
    assert rerouted is not None and rerouted > base