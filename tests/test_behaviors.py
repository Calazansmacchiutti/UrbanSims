"""E14: os dois motoristas (segue_demanda e segue_oportunidade) no motor."""

import numpy as np
import pytest

from urbansim import SimConfig, Simulation
from urbansim.agents import DriversConfig
from urbansim.analysis.replay import position_at
from urbansim.core.entities import Request
from urbansim.experiments.scenario import load_scenario
from urbansim.policies.dispatch import NearestVehiclePolicy

CFG = SimConfig(grid_size=12, cell_km=1.0, n_vehicles=30, horizon_min=240, seed=3)


def _corner_requests(seed=0, rate=0.5):
    """Toda a demanda nasce no canto (x, y < 3); destinos espalhados pela cidade."""
    rng = np.random.default_rng(seed)
    out, t = [], 0.0
    while True:
        t += rng.exponential(1 / rate)
        if t >= CFG.horizon_min:
            return out
        o = (int(rng.integers(0, 3)), int(rng.integers(0, 3)))
        d = o
        while d == o:
            d = (int(rng.integers(0, CFG.grid_size)), int(rng.integers(0, CFG.grid_size)))
        out.append(Request(len(out), t, o, d, 10.0))


def _mean_free_distance_to_corner(log, t0=60.0):
    dists = []
    for leg in log.legs:
        if leg.state not in ("idle", "repositioning"):
            continue
        for t in np.arange(t0, log.horizon, 2.0):
            if leg.t_start <= t < leg.t_end:
                x, y = position_at(leg, float(t), CFG.speed_kmh, CFG.cell_km)
                dists.append(x + y)
    return float(np.mean(dists))


def _run(behavior):
    drivers = DriversConfig(behavior=behavior, zone_km=3.0)
    return Simulation(CFG, NearestVehiclePolicy(), requests=_corner_requests(), drivers=drivers).run().log


@pytest.mark.parametrize("behavior", ["segue_demanda", "segue_oportunidade"])
def test_free_drivers_converge_to_the_demand_corner(behavior):
    parado = _mean_free_distance_to_corner(_run("parado"))
    agent = _mean_free_distance_to_corner(_run(behavior))
    assert agent < 0.5 * parado, f"{behavior}: {agent:.1f} km contra {parado:.1f} km parado"


@pytest.mark.parametrize("behavior", ["segue_demanda", "segue_oportunidade"])
def test_same_seed_same_log(behavior):
    assert _run(behavior).digest() == _run(behavior).digest()


def test_demand_only_driver_never_sees_supply():
    log = _run("segue_demanda")
    assert log.decisions and all(d.supply_from is None and d.supply_to is None for d in log.decisions)
    log = _run("segue_oportunidade")
    assert all(d.supply_from is not None for d in log.decisions)


def test_without_recent_demand_drivers_stay():
    # Sem nenhum pedido, ninguém tem motivo para sair: todas as decisões são 'ficar'.
    log = (
        Simulation(CFG, NearestVehiclePolicy(), requests=[], drivers=DriversConfig("segue_oportunidade"))
        .run()
        .log
    )
    assert log.decisions and {d.action for d in log.decisions} == {"stay"}
    assert not any(leg.state == "repositioning" for leg in log.legs)


def test_base_scenario_accepts_every_behavior():
    sc = load_scenario("scenarios/base.yaml")
    for b in ("parado", "segue_demanda", "segue_oportunidade"):
        log = sc.simulation(n_vehicles=20, seed=0, behavior=b).run().log
        assert (log.agents is None) == (b == "parado")
