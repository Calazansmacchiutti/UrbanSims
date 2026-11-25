"""E16–E17: previsão da demanda no mediador e componentes da plataforma v2 (PLANO §8)."""

import dataclasses
import math

import numpy as np
import pytest

from urbansim import SimConfig, Simulation
from urbansim.agents import DriversConfig, PlatformConfig
from urbansim.core.entities import VehicleStatus
from urbansim.experiments.scenario import parse_scenario
from urbansim.policies.dispatch import NearestVehiclePolicy
from urbansim.sizing.offline_bound import realized_bound

CFG = SimConfig(horizon_min=180, n_vehicles=25, demand_per_hour=120)

# Logs da E15 (sem o bloco de configuração dos agentes, que ganhou campos novos).
E15 = {
    "segue_demanda": "2ea91f8d40d2e413afd9bbcf1a0db3fe7dd111ab7be9c13b7f8190a941f9296b",
    "segue_oportunidade": "5be5740dbb04e72b65d136b28fe574ef0d6f61a809ace2fa20e7573a7718ec92",
    "plataforma": "72e4ae30e5d4406cdfe53eff24174459aa1cddde2a895e1f50964c2d0cf9e135",
}


def _log(drivers: DriversConfig, cfg=CFG):
    return Simulation(cfg, NearestVehiclePolicy(), drivers=drivers).run().log


def _started(drivers: DriversConfig, until: float):
    """Simulação parada em ``until``, com os processos de ``Simulation.run`` em andamento."""
    sim = Simulation(CFG, NearestVehiclePolicy(), drivers=drivers)
    sim.env.process(sim._arrivals())
    sim.scheduler.start()
    sim.env.process(sim.mediator.process())
    sim.env.run(until=until)
    return sim


@pytest.mark.parametrize("behavior", sorted(E15))
def test_defaults_reproduce_e15(behavior):
    log = _log(DriversConfig(behavior))
    assert dataclasses.replace(log, agents=None).digest() == E15[behavior]


# --- E16: demand_view ------------------------------------------------------------


def test_model_view_is_the_true_intensity():
    sim = Simulation(CFG, NearestVehiclePolicy(), drivers=DriversConfig("plataforma", demand_view="modelo"))
    med = sim.mediator
    d = med._estimate_demand(0.0)
    assert d.sum() == pytest.approx(120 * 0.6 / 60)  # primeira hora: multiplicador 0,6
    assert d / d.sum() == pytest.approx(med._zone_weights())
    # Antecipa o pico: a 5 min do fim da hora, metade do horizonte já está na hora seguinte.
    d = med._estimate_demand(55.0)
    assert 120 * 0.6 / 60 < d.sum() < 120 * 1.0 / 60


def test_history_view_learns_the_spatial_pattern():
    sim = Simulation(
        CFG, NearestVehiclePolicy(), drivers=DriversConfig("plataforma", demand_view="historico")
    )
    med = sim.mediator
    rng = np.random.default_rng(1)
    for node in sim.network.sample(rng, 20_000, sim.network.center_weights()):
        med.on_request(node)
    d = med._estimate_demand(0.0)
    assert d.sum() == pytest.approx(20_000 / med.cfg.memory_min)  # tudo ainda está na memória
    assert np.abs(d / d.sum() - med._zone_weights()).max() < 0.01


def test_unknown_demand_view_is_rejected():
    with pytest.raises(ValueError, match="demand_view"):
        DriversConfig("plataforma", demand_view="bola_de_cristal")


@pytest.mark.parametrize("view", ["historico", "modelo"])
def test_drivers_see_the_forecast(view):
    log = _log(DriversConfig("segue_oportunidade", demand_view=view))
    assert log.decisions and log.agents["demand_view"] == view
    # Com a previsão, nenhuma zona fica com demanda zero (prior uniforme ou pesos gaussianos), a não ser
    # no historico quando a memória recente está vazia (aí todas ficam com zero).
    assert all(d.demand_to > 0 or d.demand_from == 0 for d in log.decisions)
    assert any(d.demand_to > 0 for d in log.decisions)


# --- E17: componentes da plataforma -------------------------------------------------


def test_incoming_counts_cars_at_their_drop_off_zone():
    sim = _started(DriversConfig("plataforma"), until=90.0)
    med = sim.mediator
    expected = np.zeros(med.zones.n, dtype=int)
    for v in sim.vehicles:
        leg = sim._open.get(v.id)
        if v.status is VehicleStatus.OCCUPIED:
            expected[med.zones.zone_of(leg.route[-1])] += 1
        elif v.status is VehicleStatus.TO_PICKUP and leg.state is VehicleStatus.TO_PICKUP:
            expected[med.zones.zone_of(sim.requests[leg.request_id].destination)] += 1
    assert expected.sum() > 0
    assert med.incoming(math.inf).tolist() == expected.tolist()
    assert med.incoming(0.0).sum() <= expected.sum()


@pytest.mark.parametrize(
    "platform",
    [
        PlatformConfig(count_incoming=True),
        PlatformConfig(target_exponent=2 / 3),
        PlatformConfig(max_travel_min=6.0),
        PlatformConfig(count_incoming=True, target_exponent=2 / 3, max_travel_min=6.0),
    ],
)
def test_each_component_changes_decisions_and_conserves_vehicles(platform):
    log = _log(DriversConfig("plataforma", demand_view="modelo", platform=platform))
    base = _log(DriversConfig("plataforma", demand_view="modelo"))
    assert [(d.t, d.vehicle_id, d.zone_to) for d in log.decisions] != [
        (d.t, d.vehicle_id, d.zone_to) for d in base.decisions
    ]
    for v in range(log.n_vehicles):
        legs = log.legs_of(v)
        assert legs[0].t_start == 0 and legs[-1].t_end == pytest.approx(log.horizon)
        for a, b in zip(legs, legs[1:], strict=False):
            assert a.t_end == pytest.approx(b.t_start) and a.route[-1] == b.route[0]
    sim = Simulation(CFG, NearestVehiclePolicy())
    assert realized_bound(log, sim.network).n_vehicles <= log.n_vehicles  # V4


def test_travel_cutoff_is_respected():
    cut = 6.0
    log = _log(DriversConfig("plataforma", platform=PlatformConfig(max_travel_min=cut)))
    net = Simulation(CFG, NearestVehiclePolicy()).network
    moves = [d for d in log.decisions if d.action == "goto"]
    assert moves
    assert max(net.travel_time(d.at, d.target) for d in moves) <= cut + 1e-9
    free = _log(DriversConfig("plataforma"))
    assert max(net.travel_time(d.at, d.target) for d in free.decisions if d.action == "goto") > cut


def test_yaml_platform_section():
    sc = parse_scenario(
        """
name: t
drivers:
  behavior: plataforma
  demand_view: historico
  horizon_min: 8
  platform: {count_incoming: true, target_exponent: 0.667, max_travel_min: 10}
"""
    )
    cfg = sc.drivers.config()
    assert cfg.demand_view == "historico" and cfg.horizon_min == 8
    assert cfg.platform == PlatformConfig(count_incoming=True, target_exponent=0.667, max_travel_min=10)
    with pytest.raises(Exception, match="demand_view"):
        parse_scenario("name: t\ndrivers: {demand_view: x}")
