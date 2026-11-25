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
