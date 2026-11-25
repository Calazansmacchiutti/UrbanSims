"""E21–E22: controles negativos da previsão e o desenho com centro móvel (PLANO §10.3–10.4)."""

import dataclasses

import numpy as np
import pytest

from urbansim import SimConfig, Simulation
from urbansim.agents import DriversConfig
from urbansim.experiments.scenario import load_scenario
from urbansim.policies.dispatch import NearestVehiclePolicy
from urbansim.world.demand import center_at, generate_requests
from urbansim.world.network import GridNetwork

CFG = SimConfig(horizon_min=180, n_vehicles=25, demand_per_hour=120)


def _mediator(view: str, seed: int = 0, cfg=CFG):
    cfg = dataclasses.replace(cfg, seed=seed)
    sim = Simulation(cfg, NearestVehiclePolicy(), drivers=DriversConfig("plataforma", demand_view=view))
    med = sim.mediator
    rng = np.random.default_rng(1)
    for node in sim.network.sample(rng, 5_000, sim.network.center_weights()):
        med.on_request(node)
    return med


# --- E21: controles -------------------------------------------------------------------


def test_uniform_spreads_the_recent_total_evenly():
    d = _mediator("uniforme")._estimate_demand(0.0)
    assert np.allclose(d, d[0]) and d.sum() == pytest.approx(5_000 / 15)


def test_shuffled_keeps_the_shares_but_moves_them():
    hist = _mediator("historico")._estimate_demand(0.0)
    shuf = _mediator("embaralhado")._estimate_demand(0.0)
    assert sorted(shuf) == pytest.approx(sorted(hist))  # o mesmo conjunto de frações
    assert np.argmax(shuf) != np.argmax(hist)  # a zona mais quente mudou de lugar
    # Controle negativo: a correlação com o padrão verdadeiro some.
    assert np.corrcoef(hist, shuf)[0, 1] < 0.5


def test_shuffle_is_fixed_by_the_seed():
    a, b, c = _mediator("embaralhado", 0), _mediator("embaralhado", 0), _mediator("embaralhado", 1)
    assert (a._perm == b._perm).all() and (a._perm != c._perm).any()


@pytest.mark.parametrize("view", ["uniforme", "embaralhado"])
def test_controls_run_and_conserve_vehicles(view):
    log = (
        Simulation(CFG, NearestVehiclePolicy(), drivers=DriversConfig("plataforma", demand_view=view))
        .run()
        .log
    )
    assert log.decisions
    for v in range(log.n_vehicles):
        legs = log.legs_of(v)
        assert legs[0].t_start == 0 and legs[-1].t_end == pytest.approx(log.horizon)


# --- E22: centro móvel -----------------------------------------------------------------


def test_without_center_path_demand_is_unchanged():
    net = GridNetwork(CFG.grid_size, CFG.cell_km, CFG.speed_kmh)
    a = generate_requests(CFG, net, np.random.default_rng(3))
    b = generate_requests(dataclasses.replace(CFG, center_path=None), net, np.random.default_rng(3))
    assert [(r.requested_at, r.origin) for r in a] == [(r.requested_at, r.origin) for r in b]


def test_center_is_interpolated_between_hours():
    cfg = dataclasses.replace(CFG, center_path=((0, 0), (10, 20)))
    assert center_at(cfg, 0) == (0, 0)
    assert center_at(cfg, 30) == pytest.approx((5, 10))
    assert center_at(cfg, 200) == (10, 20)  # parado depois do último ponto
    assert center_at(CFG, 30) is None


def test_origins_follow_the_moving_center():
    cfg = SimConfig(
        grid_size=21,
        cell_km=0.5,
        horizon_min=240,
        demand_per_hour=6000,
        center_path=((4, 4), (8, 8), (12, 12), (16, 16)),
    )
    net = GridNetwork(cfg.grid_size, cfg.cell_km, cfg.speed_kmh)
    reqs = generate_requests(cfg, net, np.random.default_rng(0))
    means = []
    for hour in range(4):
        o = np.array([r.origin for r in reqs if hour * 60 + 20 <= r.requested_at < hour * 60 + 40])
        means.append(o.mean(axis=0))
    # O gaussiano (sigma de 7 nós) é cortado na borda da grade, o que puxa a média para o meio: a média
    # das origens anda junto com o centro, sempre na mesma direção, mas não chega até o canto.
    steps = np.diff(np.array(means), axis=0)
    assert (steps > 0.8).all()
    assert means[0][0] < 10 < means[-1][0]


def test_model_view_follows_the_moving_center():
    cfg = SimConfig(grid_size=21, cell_km=0.5, horizon_min=240, center_path=((3, 3), (17, 17)))
    sim = Simulation(cfg, NearestVehiclePolicy(), drivers=DriversConfig("plataforma", demand_view="modelo"))
    med = sim.mediator
    early, late = med._estimate_demand(0.0), med._estimate_demand(55.0)
    assert np.argmax(early) == med.zones.zone_of((3, 3))
    assert med.zones.centers[np.argmax(late)][0] > 10


@pytest.mark.parametrize("name", ["centro_movel", "demanda_baixa", "despacho_lote"])
def test_design_scenarios_load(name):
    sc = load_scenario(f"scenarios/{name}.yaml")
    base = load_scenario("scenarios/base.yaml")
    assert sc.measurement == base.measurement and sc.network == base.network
    assert sc.model_dump(exclude={"name", "demand", "dispatch"}) == base.model_dump(
        exclude={"name", "demand", "dispatch"}
    )
