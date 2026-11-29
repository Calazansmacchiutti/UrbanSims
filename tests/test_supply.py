"""E46a (PLANO §29): lei de oferta e raio de chamada, em rede de mentira (sem internet). T-a e T-b'."""

import numpy as np
import pytest

from urbansim import SimConfig, Simulation
from urbansim.core.boundary import Birth, BoundaryFlows, SupplyLaw
from urbansim.experiments.scenario import DispatchSpec
from urbansim.policies.dispatch import NearestVehiclePolicy
from urbansim.world.demand import generate_requests
from urbansim.world.network import make_network

CFG = SimConfig(n_vehicles=10, horizon_min=180.0, demand_per_hour=80.0, seed=5)
LAW = SupplyLaw(lambda0_per_min=0.05, w_ref_min=4.0, elasticity=2.0)


def _reqs(cfg=CFG):
    net = make_network(cfg)
    return generate_requests(cfg, net, np.random.default_rng(np.random.SeedSequence(cfg.seed).spawn(3)[0])), net


def _run(law=LAW, births=(), exit_every=None, policy=None, cfg=CFG):
    reqs, _ = _reqs(cfg)
    exits = frozenset(r.id for r in reqs if exit_every and r.id % exit_every == 0)
    flows = BoundaryFlows(births=tuple(births), exit_requests=exits, supply=law)
    return Simulation(cfg, policy or NearestVehiclePolicy(), requests=reqs, boundary=flows).run().log


def test_off_nearest_without_radius_is_the_old_policy():
    # T-a: o raio desligado e a borda sem lei dão o mesmo log de antes
    reqs, _ = _reqs()
    a = Simulation(CFG, NearestVehiclePolicy(), requests=reqs).run().log
    reqs, _ = _reqs()
    b = Simulation(CFG, NearestVehiclePolicy(max_pickup_min=None), requests=reqs).run().log
    assert a.digest() == b.digest()
    log = _run(law=None)
    assert "supply" not in log.boundary
    assert all(k != "logon" for _, _, _, k in log.boundary["births"])


def test_radius_never_assigns_beyond_it():
    cap = 3.0
    reqs, net = _reqs()
    sim = Simulation(CFG, NearestVehiclePolicy(max_pickup_min=cap), requests=reqs)
    log = sim.run().log
    pk = [lg for lg in log.legs if lg.state == "to_pickup"]
    assert pk and all(lg.t_end - lg.t_start <= cap + 1e-9 for lg in pk)
    with pytest.raises(ValueError):
        NearestVehiclePolicy(max_pickup_min=0)
    assert DispatchSpec(policy="nearest", max_pickup_min=5).factory()().max_pickup_min == 5


@pytest.mark.parametrize("exit_every", [None, 5])
def test_conservation_with_supply_law(exit_every):
    # T-b': estoque = inicial + nascidos (agenda e lei) − saídos (portão e desligamento), em cada instante
    births = [Birth(30.0 + i, (0, 0), "empty") for i in range(5)]
    log = _run(births=births, exit_every=exit_every)
    b = log.boundary
    kinds = [k for _, _, _, k in b["births"]]
    assert "logon" in kinds and kinds.count("empty") == 5
    logoffs = [e for e in b["exits"] if e[3] is None]
    assert logoffs
    for t in np.linspace(0.5, CFG.horizon_min - 0.5, 60):
        covering = {lg.vehicle_id for lg in log.legs if lg.t_start <= t < lg.t_end}
        assert len(covering) == log.present(t)
    gone = {vid: t for t, vid, _, _ in b["exits"]}
    for vid, tg in gone.items():
        assert all(lg.t_end <= tg + 1e-12 for lg in log.legs if lg.vehicle_id == vid)
        assert not [e for e in log.events if e.vehicle_id == vid and e.kind == "assigned" and e.t > tg]


def test_logoff_only_after_idle_theta():
    log = _run()
    by_v = {}
    for lg in log.legs:
        by_v.setdefault(lg.vehicle_id, []).append(lg)
    for t, vid, _, rid in log.boundary["exits"]:
        assert rid is None
        last = max(by_v[vid], key=lambda x: x.t_end)
        assert last.state == "idle" and abs(last.t_end - t) < 1e-9
        assert t - last.t_start >= LAW.idle_theta_min - 1e-9


def test_entry_rate_follows_wait_and_is_capped():
    assert LAW.rate(LAW.w_ref_min) == pytest.approx(LAW.lambda0_per_min)
    assert LAW.rate(8.0) == pytest.approx(LAW.lambda0_per_min * np.exp(2.0))
    assert LAW.rate(1e6) == pytest.approx(LAW.lambda0_per_min * LAW.max_multiplier)
    flat = SupplyLaw(lambda0_per_min=0.05, w_ref_min=4.0, elasticity=0.0)
    assert flat.rate(100.0) == pytest.approx(0.05)
    # com pouca frota, a espera sobe e a lei põe mais carros que a entrada constante
    small = SimConfig(n_vehicles=3, horizon_min=180.0, demand_per_hour=80.0, seed=5)
    on = [k for _, _, _, k in _run(cfg=small).boundary["births"]].count("logon")
    off = [k for _, _, _, k in _run(law=flat, cfg=small).boundary["births"]].count("logon")
    assert on > off
    with pytest.raises(ValueError):
        SupplyLaw(lambda0_per_min=-1, w_ref_min=4.0, elasticity=1.0)
    with pytest.raises(ValueError):
        SupplyLaw(lambda0_per_min=1, w_ref_min=0.0, elasticity=1.0)


def test_supply_law_is_deterministic_and_logs_w_bar():
    a, b = _run(), _run()
    assert a.digest() == b.digest()
    wb = a.boundary["supply"]["w_bar"]
    assert wb[0] == [0.0, LAW.w_ref_min] and len(wb) >= CFG.horizon_min / LAW.step_min
