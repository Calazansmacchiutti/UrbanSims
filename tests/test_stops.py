"""E45b (PLANO §27.6): paradas no embarque e no desembarque, em rede de mentira (sem internet)."""

import numpy as np
import pytest

from urbansim.config import SimConfig
from urbansim.core.engine import Simulation
from urbansim.policies.dispatch import NearestVehiclePolicy
from urbansim.world.network import make_network
from urbansim.world.stops import BoardingModel


def _model(seed=0):
    cfg = SimConfig(n_vehicles=1, horizon_min=10.0, seed=seed)
    return BoardingModel("lyft_t4b", "tarde", make_network(cfg), seed)


def test_draws_reproduce_global_shape_on_grid():
    m = _model()
    x = np.array([m.draw((0, 0)) for _ in range(20_000)])
    q90 = float(np.interp(0.9, m.u, m.q))
    assert abs(np.median(x) / m.q50 - 1) <= 0.02
    assert abs(np.quantile(x, 0.9) / q90 - 1) <= 0.03
    assert x.min() >= 0


def test_draws_follow_local_median():
    m = _model()
    m.median = np.full(5, m.q50 + 0.4)  # um local com mediana 0,4 min acima da global
    x = np.array([m.draw(3) for _ in range(20_000)])
    q90 = float(np.interp(0.9, m.u, m.q)) + 0.4
    assert abs(np.median(x) / (m.q50 + 0.4) - 1) <= 0.02
    assert abs(np.quantile(x, 0.9) / q90 - 1) <= 0.03


def _run(**kw):
    cfg = SimConfig(n_vehicles=6, horizon_min=90.0, demand_per_hour=40.0, seed=7, **kw)
    return Simulation(cfg, NearestVehiclePolicy()).run()


def test_engine_inserts_boarding_and_alighting_legs():
    res = _run(boarding_model="lyft_t4b", boarding_period="tarde", alighting_min=0.5)
    legs = sorted(res.log.legs, key=lambda lg: (lg.vehicle_id, lg.t_start))
    by_req = {}
    for lg in legs:
        if lg.request_id is not None:
            by_req.setdefault(lg.request_id, []).append(lg)
    net = make_network(SimConfig())  # a mesma grade padrão do _run
    full = [ls for ls in by_req.values() if [lg.state for lg in ls] == ["to_pickup", "boarding", "occupied", "alighting"]]
    assert full, "nenhuma viagem completa com as duas paradas"
    picks = {r.request_id: r.t_pickup for r in res.log.requests if r.t_pickup is not None}
    for tp, bd, oc, al in full:
        assert bd.km == 0 and al.km == 0
        assert bd.t_start == tp.t_end == picks[bd.request_id]  # a espera termina na chegada
        assert oc.t_start == bd.t_end
        assert abs((oc.t_end - oc.t_start) - net.travel_time(oc.route[0], oc.route[-1])) < 1e-9
        assert al.t_start == oc.t_end and abs((al.t_end - al.t_start) - 0.5) < 1e-12


def test_same_seed_same_log_and_off_means_no_new_legs():
    a = _run(boarding_model="lyft_t4b", boarding_period="tarde")
    b = _run(boarding_model="lyft_t4b", boarding_period="tarde")
    assert [(lg.state, lg.t_start, lg.t_end) for lg in a.log.legs] == [(lg.state, lg.t_start, lg.t_end) for lg in b.log.legs]
    off = _run()
    assert not {lg.state for lg in off.log.legs} & {"boarding", "alighting"}
    assert "boarding_model" not in off.log.config and "alighting_min" not in off.log.config


def test_scenario_stops_spec():
    from urbansim.experiments.scenario import Scenario

    s = Scenario(name="x", stops={"boarding": {"period": "tarde"}, "alighting_min": 0.3})
    cfg = s.to_config(n_vehicles=3)
    assert (cfg.boarding_model, cfg.boarding_period, cfg.alighting_min) == ("lyft_t4b", "tarde", 0.3)
    with pytest.raises(ValueError):
        Scenario(name="x", stops={"boarding": {"period": "tarde"}}, service={"mean_min": 5.0})
    with pytest.raises(ValueError):
        Scenario(name="x", stops={"alighting_min": -1})
