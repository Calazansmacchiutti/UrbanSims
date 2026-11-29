"""E45a (PLANO §27.3): a rede com atrito aprendido, em redes de mentira (sem internet)."""

import numpy as np
import pytest
from test_road_network import lattice_arrays

from urbansim.config import SimConfig
from urbansim.world.network.friction import FrictionRoadNetwork
from urbansim.world.network.road import RoadNetwork
from urbansim.world.network.store import NetworkVersion

# ritmo (min/km) expressa, arterial, coletora, local; semáforo, cruz_igual, cruz_menor, conversão (min)
THETA = np.array([1.2, 2.4, 2.0, 3.0, 0.35, 0.08, 0.02, 0.4])


def version(size=7, seed=0, mixed=True):
    a, _ = lattice_arrays(size=size)
    if mixed:
        rng = np.random.default_rng(seed)
        hw = np.array(["residential", "tertiary", "primary", "secondary", "motorway"])
        # a mesma classe nas duas mãos de cada ligação
        key = {}
        out = []
        for u, v in zip(a["edge_u"], a["edge_v"], strict=True):
            k = (min(u, v), max(u, v))
            key.setdefault(k, hw[rng.integers(0, len(hw))])
            out.append(key[k])
        a["edge_highway"] = np.array(out, dtype="U32")
    return NetworkVersion("teste", "000000000000", a, {"area_km2": 9.0})


def signals(n, seed=1):
    return (np.random.default_rng(seed).random(n) < 0.4).astype(float)


@pytest.fixture(scope="module")
def net():
    ver = version()
    return FrictionRoadNetwork(ver, THETA, 1.5, signals(len(ver.arrays["node_x_km"])))


def test_uniform_pace_no_events_matches_old_network():
    ver = version(mixed=False)
    pace = 60.0 / 30.0  # a velocidade das arestas de mentira
    th = np.array([pace] * 4 + [0.0] * 4)
    fr = FrictionRoadNetwork(ver, th, 0.0, np.zeros(len(ver.arrays["node_x_km"])))
    old = RoadNetwork(ver)
    assert np.max(np.abs(fr.T - old.T)) < 1e-6


def test_table_equals_learned_features_times_theta(net):
    rng = np.random.default_rng(2)
    n = len(net.nodes)
    o, d = rng.integers(0, n, 300), rng.integers(0, n, 300)
    X = net.tg.path_features(THETA, o, d)
    assert np.max(np.abs(X @ THETA - net.T[o, d])) < 1e-3


def test_route_steps_sum_to_table_and_prefixes_agree(net):
    rng = np.random.default_rng(3)
    n = len(net.nodes)
    for _ in range(200):
        a, b = (int(x) for x in rng.integers(0, n, 2))
        r = net.route(a, b)
        assert r[0] == a and r[-1] == b
        st = net.step_times(r)
        assert len(st) == len(r) - 1
        assert abs(sum(st) - net.travel_time(a, b)) < 1e-9
        if len(r) > 2:
            k = int(rng.integers(1, len(r)))
            assert net.step_times(r[: k + 1]) == st[:k]  # reposicionamento cortado


def test_signals_and_turns_cost_time(net):
    ver = version()
    free = FrictionRoadNetwork(ver, np.r_[THETA[:4], 0, 0, 0, 0], 0.0, np.zeros(len(net.nodes)))
    assert np.all(net.T >= free.T - 1e-9)
    assert net.T.sum() > free.T.sum()


def test_step_time_alone_is_refused(net):
    with pytest.raises(TypeError):
        net.step_time(0, 1)


def test_engine_adds_fixed_time_only_with_passenger(monkeypatch, net):
    import urbansim.core.engine as E
    from urbansim.policies.dispatch import NearestVehiclePolicy

    monkeypatch.setattr(E, "make_network", lambda cfg: net)
    cfg = SimConfig(n_vehicles=5, horizon_min=60.0, demand_per_hour=30.0, seed=4)
    res = E.Simulation(cfg, NearestVehiclePolicy()).run()
    occ = [lg for lg in res.log.legs if lg.state == "occupied" and not lg.truncated]
    pick = [lg for lg in res.log.legs if lg.state == "to_pickup" and not lg.truncated]
    assert occ and pick
    for lg in occ:
        assert abs((lg.t_end - lg.t_start) - (net.travel_time(lg.route[0], lg.route[-1]) + 1.5)) < 1e-9
    for lg in pick:
        assert abs((lg.t_end - lg.t_start) - net.travel_time(lg.route[0], lg.route[-1])) < 1e-9


def test_scenario_refuses_friction_with_speed_factor():
    from urbansim.experiments.scenario import NetworkSpec

    with pytest.raises(ValueError):
        NetworkSpec(kind="osm", place="x", version="y", speed_factor=0.3, friction={"period": "tarde"})
    with pytest.raises(ValueError):
        NetworkSpec(kind="grid", friction={"period": "tarde"})
    ok = NetworkSpec(kind="osm", place="x", version="y", friction={"period": "tarde"})
    assert ok.friction.model == "conjunto5"
