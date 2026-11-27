"""E44b: características de caminho no grafo de conversões, em grafos feitos à mão."""

import numpy as np
import pytest

from urbansim.learn import paths as P

COL = {c: i for i, c in enumerate(P.COLUMNS)}


def bidirectional(pairs, highway):
    u, v, hw = [], [], []
    for (a, b), h in zip(pairs, highway, strict=True):
        u += [a, b]
        v += [b, a]
        hw += [h, h]
    return np.array(u), np.array(v), np.array(hw)


def cross(signal=0.0, left_hand=False):
    """Cruzamento em cruz: 0 no centro; 1 norte, 2 sul, 3 leste, 4 oeste. N–S primária, L–O residencial."""
    xy = np.array([[0, 0], [0, 1], [0, -1], [1, 0], [-1, 0]], dtype=float)
    u, v, hw = bidirectional([(0, 1), (0, 2), (0, 3), (0, 4)], ["primary", "primary", "residential", "residential"])
    km = np.ones(len(u))
    p = np.array([signal, 0, 0, 0, 0], dtype=float)
    return P.build_turn_graph(xy, u, v, km, hw, p, left_hand=left_hand)


THETA = np.array([1.0, 1.0, 1.0, 1.0, 0.5, 0.2, 0.05, 0.3])


def feat(tg, o, d, theta=THETA):
    return dict(zip(P.COLUMNS, tg.path_features(theta, np.array([o]), np.array([d]))[0], strict=True))


def test_straight_along_major_road_is_minor_crossing():
    f = feat(cross(), 2, 1)  # sul → norte pela primária
    assert f["km_arterial"] == pytest.approx(2.0)
    assert f["cruz_menor"] == 1.0 and f["cruz_igual"] == 0.0
    assert f["conv_cruzando"] == 0.0 and f["semaforo"] == 0.0


def test_straight_on_minor_road_crosses_equal_or_higher():
    f = feat(cross(), 4, 3)  # oeste → leste pela residencial, cruzando a primária
    assert f["km_local"] == pytest.approx(2.0)
    assert f["cruz_igual"] == 1.0 and f["cruz_menor"] == 0.0


def test_left_turn_crosses_flow_right_turn_does_not():
    assert feat(cross(), 2, 4)["conv_cruzando"] == 1.0  # vindo do sul, vira para o oeste: esquerda
    assert feat(cross(), 2, 3)["conv_cruzando"] == 0.0  # para o leste: direita


def test_left_hand_traffic_flips_the_crossing_side():
    assert feat(cross(left_hand=True), 2, 3)["conv_cruzando"] == 1.0
    assert feat(cross(left_hand=True), 2, 4)["conv_cruzando"] == 0.0


def test_signal_replaces_the_unsignalized_crossing():
    f = feat(cross(signal=1.0), 4, 3)
    assert f["semaforo"] == 1.0 and f["cruz_igual"] == 0.0
    g = feat(cross(signal=0.25), 4, 3)  # probabilidade do classificador divide o peso
    assert g["semaforo"] == pytest.approx(0.25) and g["cruz_igual"] == pytest.approx(0.75)


def test_turn_angle_sign():
    o = np.array([0.0, 0.0])
    assert P.turn_angle_deg(np.array([0.0, -1.0]), o, np.array([-1.0, 0.0])) == pytest.approx(90.0)
    assert P.turn_angle_deg(np.array([0.0, -1.0]), o, np.array([1.0, 0.0])) == pytest.approx(-90.0)
    assert P.is_crossing_turn(179.0) and P.is_crossing_turn(-179.0, left_hand=True)
    assert not P.is_crossing_turn(10.0)


def grid3():
    """Grade 3×3 de residenciais, 1 km por quadra. Nó i = (x, y) com i = 3·y + x."""
    xy = np.array([[x, y] for y in range(3) for x in range(3)], dtype=float)
    pairs = []
    for y in range(3):
        for x in range(3):
            i = 3 * y + x
            if x < 2:
                pairs.append((i, i + 1))
            if y < 2:
                pairs.append((i, i + 3))
    u, v, hw = bidirectional(pairs, ["residential"] * len(pairs))
    return P.build_turn_graph(xy, u, v, np.ones(len(u)), hw, np.zeros(9))


def test_routing_avoids_costly_left_turn_and_crossing():
    tg = grid3()
    # de (1,0) a (0,1): pelo centro (1 cruzamento + esquerda) ou pela esquina (0,0) (grau 2, nada)
    f = feat(tg, 1, 3)
    assert f["km_local"] == pytest.approx(2.0)
    assert f["conv_cruzando"] == 0.0 and f["cruz_igual"] == 0.0


def test_path_cost_equals_features_dot_theta():
    tg = grid3()
    from scipy.sparse.csgraph import dijkstra

    G = tg.matrix(THETA)
    dist = dijkstra(G, directed=True, indices=[tg.source(0)])[0]
    f = tg.path_features(THETA, np.array([0]), np.array([8]))[0]
    assert dist[tg.sink(8)] == pytest.approx(f @ THETA, abs=1e-4)


def test_same_origin_and_destination_gives_zero():
    assert np.all(grid3().path_features(THETA, np.array([4]), np.array([4])) == 0)


def test_rank_and_class():
    assert P.rank_of("motorway_link") == 6 and P.class_of(6) == 0
    assert P.class_of(P.rank_of("secondary")) == 1
    assert P.class_of(P.rank_of("tertiary")) == 2
    assert P.class_of(P.rank_of("residential")) == 3 and P.rank_of("road") == 1


def test_ramp_is_not_a_crossing_on_the_expressway():
    # expressa 0 → 1 → 2 em linha reta, com uma alça entrando em 1 vinda de 3
    xy = np.array([[0, 0], [1, 0], [2, 0], [1, -1]], dtype=float)
    u = np.array([0, 1, 3])
    v = np.array([1, 2, 1])
    hw = np.array(["motorway", "motorway", "motorway_link"])
    tg = P.build_turn_graph(xy, u, v, np.ones(3), hw, np.zeros(4))
    assert tg.degree[1] == 3
    f = feat(tg, 0, 2)
    assert f["km_expressa"] == pytest.approx(2.0)
    assert f["cruz_igual"] == 0.0 and f["cruz_menor"] == 0.0 and f["conv_cruzando"] == 0.0


def test_link_does_not_make_arterial_stop():
    # arterial 0 → 1 → 2, com uma alça ligada em 1: segue sem cruzar ninguém
    xy = np.array([[0, 0], [1, 0], [2, 0], [1, 1]], dtype=float)
    u, v, hw = bidirectional([(0, 1), (1, 2), (1, 3)], ["primary", "primary", "motorway_link"])
    tg = P.build_turn_graph(xy, u, v, np.ones(len(u)), hw, np.zeros(4))
    f = feat(tg, 0, 2)
    assert f["cruz_igual"] == 0.0 and f["cruz_menor"] == 0.0


def test_vectorized_matches_path_by_path_reference():
    rng = np.random.default_rng(3)
    n = 6  # grade 6×6 com vias de classes sorteadas e semáforos sorteados
    xy = np.array([[x, y] for y in range(n) for x in range(n)], dtype=float)
    pairs = []
    for y in range(n):
        for x in range(n):
            i = n * y + x
            if x < n - 1:
                pairs.append((i, i + 1))
            if y < n - 1:
                pairs.append((i, i + n))
    kinds = rng.choice(["primary", "secondary", "tertiary", "residential"], len(pairs))
    u, v, hw = bidirectional(pairs, list(kinds))
    km = rng.uniform(0.1, 0.5, len(u))
    tg = P.build_turn_graph(xy, u, v, km, hw, rng.uniform(0, 1, n * n) * (rng.uniform(size=n * n) < 0.4))
    o = rng.integers(0, n * n, 300)
    d = rng.integers(0, n * n, 300)
    np.testing.assert_allclose(tg.path_features(THETA, o, d), tg.path_features_loop(THETA, o, d), atol=1e-9)
