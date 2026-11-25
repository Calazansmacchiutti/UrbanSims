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


# --- E18: variantes no compare -------------------------------------------------------


def test_with_drivers_merges_platform_fields():
    from urbansim.sizing.compare import with_drivers

    sc = parse_scenario("name: x\ndrivers: {zone_km: 2.0, platform: {target_exponent: 0.5}}\n")
    sc2 = with_drivers(sc, {"behavior": "plataforma", "platform": {"count_incoming": True}})
    assert sc2.drivers.zone_km == 2.0 and sc2.drivers.behavior == "plataforma"
    assert sc2.drivers.platform.count_incoming and sc2.drivers.platform.target_exponent == 0.5
    assert sc.drivers.platform.count_incoming is False


def test_variant_without_changes_is_the_base_behavior():
    from urbansim.sizing.compare import with_behavior, with_drivers

    sc = parse_scenario("name: x\nhorizon_min: 90\nnetwork: {size: 9}\nfleet: {n_vehicles: 8}\n")
    a = with_drivers(sc, {"behavior": "plataforma"}).simulation(seed=1).run().log
    b = with_behavior(sc, "plataforma").simulation(seed=1).run().log
    assert a.digest() == b.digest()


def test_load_variants_file():
    from urbansim.sizing.compare import load_variants

    vs = load_variants("scenarios/variantes_plataforma.yaml")
    assert vs.reference == "plataforma_v2" and vs.replicas_min == 40
    assert vs.variants["plataforma"] == {"behavior": "plataforma"}
    sc = parse_scenario("name: x\n")
    from urbansim.sizing.compare import with_drivers

    for ov in vs.variants.values():  # toda variante é um drivers: válido
        with_drivers(sc, ov)
    assert all(a in vs.variants and b in vs.variants for a, b in vs.replays)


def test_load_variants_rejects_unknown_reference(tmp_path):
    from urbansim.sizing.compare import load_variants

    f = tmp_path / "v.yaml"
    f.write_text("reference: z\nvariants: {a: {behavior: plataforma}}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="referência"):
        load_variants(f)


def test_compare_with_variants_end_to_end(tmp_path):
    import json

    from urbansim.cli import main

    scenario = tmp_path / "mini.yaml"
    scenario.write_text(
        "name: mini\n"
        "horizon_min: 120\n"
        "network: {size: 11, cell_km: 0.5, speed_kmh: 25}\n"
        "demand: {per_hour: 60, profile: [0.6, 1.4], patience_min: 10}\n"
        "drivers: {zone_km: 1.5}\n"
        "measurement: {window: {start: '01:00', end: '02:00'}, warmup: {method: fixed, min: 60}}\n",
        encoding="utf-8",
    )
    variants = tmp_path / "escada.yaml"
    variants.write_text(
        "reference: v2\n"
        "variants:\n"
        "  v1: {behavior: plataforma}\n"
        "  v2: {behavior: plataforma, demand_view: modelo, platform: {count_incoming: true}}\n"
        "  motorista: {behavior: segue_oportunidade, demand_view: modelo}\n"
        "replays: [[v1, v2]]\n",
        encoding="utf-8",
    )
    main(["compare", str(scenario), "--variants", str(variants), "--out", str(tmp_path)])
    out = tmp_path / "mini_ride_hailing_escada"
    res = json.loads((out / "resultado.json").read_text(encoding="utf-8"))
    assert set(res) == {"v1", "v2", "motorista"}
    md = (out / "relatorio.md").read_text(encoding="utf-8")
    assert "## Variantes" in md and "`platform.count_incoming: True`" in md
    assert "`motorista`: " in md and "de `v2`" in md and "--variants" in md
    assert (out / "replay_v1_x_v2.html").exists()
