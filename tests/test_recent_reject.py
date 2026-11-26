"""E24–E25: previsão que esquece (recente) e motorista que recusa (D2), PLANO §12."""

import dataclasses

import numpy as np
import pytest

from urbansim import SimConfig, Simulation
from urbansim.agents import DriversConfig
from urbansim.policies.dispatch import NearestVehiclePolicy

CFG = SimConfig(horizon_min=180, n_vehicles=25, demand_per_hour=120)


class _Clock:
    def __init__(self):
        self.now = 0.0


def _mediator(view="recente", tau=15.0):
    sim = Simulation(
        CFG,
        NearestVehiclePolicy(),
        drivers=DriversConfig("plataforma", demand_view=view, recency_tau_min=tau),
    )
    sim.env = _Clock()  # relógio manual: o teste escolhe quando cada pedido chega
    return sim.mediator


def _feed(med, events):
    for t, node in events:
        med.sim.env.now = t
        med.on_request(node)


# --- E24: recente -------------------------------------------------------------------


def test_huge_tau_reproduces_history():
    rng = np.random.default_rng(0)
    nodes = [(int(x), int(y)) for x, y in rng.integers(0, CFG.grid_size, size=(500, 2))]
    events = [(i * 0.3, n) for i, n in enumerate(nodes)]
    rec, hist = _mediator("recente", tau=1e9), _mediator("historico")
    _feed(rec, events)
    _feed(hist, events)
    t = events[-1][0]
    assert rec._estimate_demand(t) == pytest.approx(hist._estimate_demand(t), rel=1e-6)


def test_tiny_tau_follows_the_latest_zone():
    med = _mediator(tau=0.5)
    _feed(med, [(t, (0, 0)) for t in range(0, 60)] + [(60 + t * 0.1, (9, 9)) for t in range(10)])
    d = med._estimate_demand(61.0)
    assert np.argmax(d) == med.zones.zone_of((9, 9))
    hist = _mediator("historico")
    _feed(hist, [(t, (0, 0)) for t in range(0, 60)] + [(60 + t * 0.1, (9, 9)) for t in range(10)])
    # Controle: o historico ainda acha que a demanda está no canto.
    assert np.argmax(hist._estimate_demand(61.0)) == hist.zones.zone_of((0, 0))


def test_decay_does_not_depend_on_how_often_it_is_read():
    a, b = _mediator(tau=20.0), _mediator(tau=20.0)
    events = [(t * 1.7, (t % 10, (3 * t) % 10)) for t in range(40)]
    _feed(a, events)
    for t, node in events:
        b.sim.env.now = t
        b.on_request(node)
        b._estimate_demand(t)  # leituras extras no meio
        b._estimate_demand(t + 0.4)
    assert a._estimate_demand(80.0) == pytest.approx(b._estimate_demand(80.0))


def test_recent_view_runs_with_both_behaviors():
    for behavior in ("segue_oportunidade", "plataforma"):
        log = (
            Simulation(CFG, NearestVehiclePolicy(), drivers=DriversConfig(behavior, demand_view="recente"))
            .run()
            .log
        )
        assert log.decisions and log.agents["demand_view"] == "recente"


# --- E25: motorista que recusa (D2) ----------------------------------------------------

from urbansim.core.entities import Request, Vehicle  # noqa: E402
from urbansim.policies.dispatch import BatchHungarianPolicy  # noqa: E402
from urbansim.world.network import GridNetwork  # noqa: E402


def _log(drivers, policy=NearestVehiclePolicy, cfg=CFG):
    return Simulation(cfg, policy(), drivers=drivers).run().log


@pytest.mark.parametrize("policy", [NearestVehiclePolicy, lambda: BatchHungarianPolicy(batch_interval=1.0)])
def test_infinite_limit_means_nobody_rejects(policy):
    base = _log(DriversConfig("segue_oportunidade"), policy)
    loose = _log(DriversConfig("segue_oportunidade", reject_pickup_min=(1e6, 1e6)), policy)
    strip = lambda log: dataclasses.replace(log, agents=None).digest()  # noqa: E731
    assert strip(base) == strip(loose)
    assert not any(e.kind == "rejected" for e in loose.events)


@pytest.mark.parametrize("policy", [NearestVehiclePolicy, lambda: BatchHungarianPolicy(batch_interval=1.0)])
def test_rejections_are_logged_never_repeated_and_cost_service(policy):
    log = _log(DriversConfig("parado", reject_pickup_min=(2.0, 6.0)), policy)
    rej = [(e.vehicle_id, e.request_id) for e in log.events if e.kind == "rejected"]
    assert rej and len(rej) == len(set(rej))  # nunca o mesmo par duas vezes
    assigned = {(e.vehicle_id, e.request_id) for e in log.events if e.kind == "assigned"}
    assert not assigned & set(rej)  # quem recusou não leva aquele pedido
    from urbansim.core.kpis import compute_kpis

    accept = compute_kpis(_log(DriversConfig("parado"), policy), None)
    reject = compute_kpis(log, None)
    assert reject.abandon_rate > accept.abandon_rate  # recusar custa serviço


def test_nearest_rejects_and_the_next_accepts():
    net = GridNetwork(10, 1.0, 25.0)
    near, far = Vehicle(0, (0, 0)), Vehicle(1, (5, 0))
    r = Request(0, 0.0, (2, 0), (9, 9), None)
    policy = NearestVehiclePolicy()
    assert policy.assign(0, [r], [near, far], net) == [(near, r)]
    assert policy.assign(0, [r], [near, far], net, forbidden=frozenset({(0, 0)})) == [(far, r)]
    batch = BatchHungarianPolicy()
    assert batch.assign(0, [r], [near, far], net, forbidden=frozenset({(0, 0)})) == [(far, r)]
    assert batch.assign(0, [r], [near], net, forbidden=frozenset({(0, 0)})) == []


def test_limits_are_common_across_fleet_sizes():
    a = Simulation(CFG, NearestVehiclePolicy(), drivers=DriversConfig("parado", reject_pickup_min=(4, 12)))
    b = Simulation(
        dataclasses.replace(CFG, n_vehicles=30),
        NearestVehiclePolicy(),
        drivers=DriversConfig("parado", reject_pickup_min=(4, 12)),
    )
    assert b._reject_limit[:25] == a._reject_limit
    assert all(4 <= x <= 12 for x in b._reject_limit)


def test_request_rejected_by_everyone_waits_and_abandons():
    cfg = SimConfig(grid_size=10, cell_km=1.0, n_vehicles=2, horizon_min=60, seed=1)
    reqs = [Request(0, 1.0, (9, 9), (0, 9), 10.0)]
    sim = Simulation(
        cfg,
        NearestVehiclePolicy(),
        requests=reqs,
        drivers=DriversConfig("parado", reject_pickup_min=(0.0, 0.0)),
    )
    log = sim.run().log
    assert [r.outcome for r in log.requests] == ["abandoned"]
    assert sum(e.kind == "rejected" for e in log.events) == 2


def test_ab_file_variants_are_valid_drivers():
    from urbansim.experiments.scenario import load_scenario
    from urbansim.sizing.compare import load_variants, with_drivers

    vs = load_variants("scenarios/ab_recente_recusa.yaml")
    sc = load_scenario("scenarios/base.yaml")
    cfgs = {n: with_drivers(sc, ov).drivers.config() for n, ov in vs.variants.items()}
    assert cfgs["plataforma_v2_historico_recusa"].reject_pickup_min == (4.0, 12.0)
    assert cfgs["segue_oportunidade_recente"].recency_tau_min == 15.0
    assert {g.direction for g in vs.gates} == {"menor", "maior", "nao_pior"}
