"""E15: plataforma que reposiciona (M2.2) e comparação de N* por comportamento."""

import numpy as np
import pytest
from test_behaviors import CFG, _corner_requests, _mean_free_distance_to_corner, _run

from urbansim import Simulation
from urbansim.agents import DriversConfig, allocate_slots
from urbansim.experiments.scenario import parse_scenario
from urbansim.policies.dispatch import NearestVehiclePolicy
from urbansim.sizing.bisection import SizingResult
from urbansim.sizing.compare import Comparison, with_behavior, write_comparison_report
from urbansim.sizing.offline_bound import realized_bound
from urbansim.sizing.profiles import get_profile
from urbansim.world.network import GridNetwork


@pytest.mark.parametrize(
    "need, total, expected",
    [
        ([3.0, 1.0, 0.0], 4, [3, 1, 0]),
        ([1.5, 1.5, -2.0], 3, [2, 1, 0]),  # maior resto, empate pela ordem
        ([2.0, 2.0], 10, [2, 2]),  # nunca mais vagas que a necessidade
        ([-1.0, -3.0], 5, [0, 0]),
        ([0.4, 0.4, 0.2], 1, [1, 0, 0]),
    ],
)
def test_allocate_slots(need, total, expected):
    got = allocate_slots(np.array(need), total)
    assert got.tolist() == expected
    assert got.sum() <= total


def test_platform_conserves_vehicles_and_decides_for_every_candidate():
    log = (
        Simulation(
            CFG,
            NearestVehiclePolicy(),
            requests=_corner_requests(),
            drivers=DriversConfig("plataforma", zone_km=3.0),
        )
        .run()
        .log
    )
    # Cada decisão é de um carro livre e no máximo uma por carro por instante.
    seen = {(d.vehicle_id, d.t) for d in log.decisions}
    assert len(seen) == len(log.decisions)
    # Trechos contíguos: nenhum carro some ou se duplica.
    for v in range(log.n_vehicles):
        legs = log.legs_of(v)
        assert legs[0].t_start == 0 and legs[-1].t_end == pytest.approx(log.horizon)
        for a, b in zip(legs, legs[1:], strict=False):
            assert a.t_end == pytest.approx(b.t_start) and a.route[-1] == b.route[0]
    net = GridNetwork(CFG.grid_size, CFG.cell_km, CFG.speed_kmh)
    assert realized_bound(log, net).n_vehicles <= log.n_vehicles  # V4


def test_platform_moves_free_cars_to_the_demand():
    parado = _mean_free_distance_to_corner(_run("parado"))
    plat = _mean_free_distance_to_corner(_run("plataforma"))
    assert plat < 0.5 * parado


def test_platform_without_demand_keeps_everyone():
    log = Simulation(CFG, NearestVehiclePolicy(), requests=[], drivers=DriversConfig("plataforma")).run().log
    assert {d.action for d in log.decisions} == {"stay"}


def test_with_behavior_only_changes_the_drivers():
    sc = parse_scenario("name: x\ndrivers: {behavior: parado, zone_km: 2.0}\n")
    sc2 = with_behavior(sc, "plataforma")
    assert sc2.drivers.behavior == "plataforma" and sc2.drivers.zone_km == 2.0
    assert sc2.model_dump(exclude={"drivers"}) == sc.model_dump(exclude={"drivers"})
    assert sc.drivers.behavior == "parado"


def _fake(n, curve_n):
    curve = [
        {
            "n": m,
            "p90_wait_min": 9 - (m - curve_n) * 0.5,
            "p90_hw": 0.2,
            "abandon_rate": 0.0,
            "abandon_hw": 0.0,
            "served_rate": 1.0,
            "utilization": 0.5,
        }
        for m in range(curve_n - 3, curve_n + 4)
    ]
    k = {
        "p90_wait_min": 6.9,
        "abandon_rate": 0.0,
        "utilization": 0.5,
        "empty_km_share": 0.3,
        "reposition_km_share": 0.1,
    }
    return SizingResult(
        "t",
        "ride_hailing",
        "veículos",
        n,
        (n - 2, n + 2),
        10,
        True,
        (1, 2),
        (1, 2),
        [],
        10.0,
        curve,
        (60.0, 120.0),
        100,
        5.0,
        3,
        [],
        k,
        k,
    )


def test_price_of_anarchy_and_report(tmp_path):
    cmp = Comparison(
        "t",
        "ride_hailing",
        {"parado": _fake(110, 110), "segue_oportunidade": _fake(80, 80), "plataforma": _fake(75, 75)},
    )
    assert cmp.price_of_anarchy("segue_oportunidade") == pytest.approx(80 / 75)
    assert cmp.saving_vs_parado("plataforma") == 35
    sc = parse_scenario(
        "name: t\nhorizon_min: 120\nnetwork: {size: 6}\nfleet: {n_vehicles: 5}\n"
        "measurement: {window: {start: '01:00', end: '02:00'}, warmup: {method: fixed, min: 60}}\n"
    )
    path = write_comparison_report(cmp, sc, get_profile("ride_hailing"), tmp_path)
    md = path.read_text(encoding="utf-8")
    assert "Preço da anarquia" in md and "80 / 75 = **1.07**" in md and "30 a menos" in md
    assert (tmp_path / "p90.svg").read_text(encoding="utf-8").startswith("<svg")
    assert (tmp_path / "replay_oportunidade_x_plataforma.html").exists()
