"""E45d (PLANO §28.5): região aberta no motor, em rede de mentira (sem internet). T-a e T-b."""

import numpy as np
import pytest

from urbansim import SimConfig, Simulation
from urbansim.agents import DriversConfig
from urbansim.core.boundary import Birth, BoundaryFlows
from urbansim.core.kpis import compute_kpis
from urbansim.policies.dispatch import NearestVehiclePolicy
from urbansim.world.demand import generate_requests
from urbansim.world.network import make_network

CFG = SimConfig(n_vehicles=12, horizon_min=180.0, demand_per_hour=60.0, seed=3)


def _flows(cfg, n_births=40, exit_every=4, seed=11):
    net = make_network(cfg)
    rng = np.random.default_rng(seed)
    reqs = generate_requests(cfg, net, np.random.default_rng(np.random.SeedSequence(cfg.seed).spawn(3)[0]))
    births = [Birth(float(rng.uniform(0, cfg.horizon_min * 1.1)), net.sample(rng, 1)[0],
                    "occupied" if i % 2 else "empty") for i in range(n_births)]
    exits = frozenset(r.id for r in reqs if r.id % exit_every == 0)
    return reqs, BoundaryFlows(births=tuple(births), exit_requests=exits)


def _run(boundary=None, drivers=None, cfg=CFG):
    reqs, flows = _flows(cfg)
    return Simulation(cfg, NearestVehiclePolicy(), requests=reqs, drivers=drivers,
                      boundary=flows if boundary else None).run().log


def test_off_leaves_log_untouched():
    log = Simulation(CFG, NearestVehiclePolicy()).run().log
    assert log.boundary is None and "boundary" not in log.to_dict()
    assert log.present(50.0) == CFG.n_vehicles


@pytest.mark.parametrize("drivers", [None, DriversConfig("segue_oportunidade", zone_km=2.0)])
def test_conservation_and_exited_cars_never_return(drivers):
    log = _run(boundary=True, drivers=drivers)
    b = log.boundary
    assert b["births"] and b["exits"]
    born = {vid: t for t, vid, _, _ in b["births"]}
    gone = {vid: t for t, vid, _, _ in b["exits"]}
    # cada nascido começa a linha do tempo no instante do nascimento
    first = {}
    for lg in sorted(log.legs, key=lambda x: (x.vehicle_id, x.t_start)):
        first.setdefault(lg.vehicle_id, lg.t_start)
    for vid, t in born.items():
        assert vid >= CFG.n_vehicles
        assert vid not in first or first[vid] >= t - 1e-12
    # conservação: em cada instante, os carros com trecho aberto são exatamente inicial + nascidos − saídos
    for t in np.linspace(0.5, CFG.horizon_min - 0.5, 60):
        covering = {lg.vehicle_id for lg in log.legs if lg.t_start <= t < lg.t_end}
        assert len(covering) == log.present(t)
        assert log.present(t) == CFG.n_vehicles + sum(tb <= t for tb in born.values()) - sum(tg <= t for tg in gone.values())
    # quem saiu não tem trecho depois da saída e não é chamado de novo
    for vid, tg in gone.items():
        assert all(lg.t_end <= tg + 1e-12 for lg in log.legs if lg.vehicle_id == vid)
        assert not [e for e in log.events if e.vehicle_id == vid and e.kind == "assigned" and e.t > tg]
    # a saída fecha a corrida no portão: o pedido termina e o carro some
    exits_req = {rid for _, _, _, rid in b["exits"]}
    done = {r.request_id: r for r in log.requests}
    assert all(done[rid].outcome == "completed" for rid in exits_req)


def test_no_gap_in_present_cars_timeline():
    # todo carro presente (que não saiu) tem trechos contíguos do nascimento ao horizonte
    log = _run(boundary=True)
    born = {vid: t for t, vid, _, _ in log.boundary["births"]}
    gone = {vid for _, vid, _, _ in log.boundary["exits"]}
    by_v = {}
    for lg in sorted(log.legs, key=lambda x: (x.vehicle_id, x.t_start)):
        by_v.setdefault(lg.vehicle_id, []).append(lg)
    for vid, legs in by_v.items():
        for a, c in zip(legs, legs[1:], strict=False):
            assert abs(a.t_end - c.t_start) < 1e-9
        if vid not in gone:
            assert abs(legs[-1].t_end - CFG.horizon_min) < 1e-9
        assert abs(legs[0].t_start - born.get(vid, 0.0)) < 1e-9


def test_same_input_same_log_and_utilization_uses_presence():
    a, b = _run(boundary=True), _run(boundary=True)
    assert a.digest() == b.digest()
    k = compute_kpis(a)
    assert 0.0 < k.utilization <= 1.0


def test_birth_validation():
    with pytest.raises(ValueError):
        Birth(1.0, (0, 0), "parked")
    with pytest.raises(ValueError):
        Birth(-1.0, (0, 0), "empty")
