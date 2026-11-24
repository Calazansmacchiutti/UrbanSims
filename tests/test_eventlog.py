import math

import numpy as np
import pytest

from urbansim import SimConfig, Simulation
from urbansim.core.eventlog import EventLog
from urbansim.core.kpis import compute_kpis
from urbansim.policies.dispatch import BatchHungarianPolicy, NearestVehiclePolicy
from urbansim.world.network import GridNetwork

CFG = SimConfig(horizon_min=180, n_vehicles=25, demand_per_hour=120)
POLICIES = [NearestVehiclePolicy, lambda: BatchHungarianPolicy(batch_interval=1.0)]


@pytest.fixture(params=POLICIES, ids=["nearest", "batch"])
def result(request):
    return Simulation(CFG, request.param()).run()


def test_legs_cover_each_vehicle_contiguously(result):
    log = result.log
    for v in range(log.n_vehicles):
        legs = log.legs_of(v)
        assert legs[0].t_start == 0.0
        assert legs[-1].t_end == pytest.approx(log.horizon)
        for a, b in zip(legs, legs[1:], strict=False):
            assert a.t_end == pytest.approx(b.t_start), "trechos com buraco ou sobreposição"
            assert a.route[-1] == b.route[0], "o veículo teleportou entre trechos"
        assert all(leg.duration > 0 for leg in legs)


def test_routes_match_leg_distance(result):
    net = GridNetwork(CFG.grid_size, CFG.cell_km, CFG.speed_kmh)
    for leg in result.log.legs:
        if leg.truncated or leg.state == "idle":
            continue
        steps = len(leg.route) - 1
        assert leg.km == pytest.approx(steps * CFG.cell_km)
        assert leg.duration == pytest.approx(net.travel_time(leg.route[0], leg.route[-1]))


def test_every_request_has_a_final_state(result):
    for r in result.log.requests:
        assert r.outcome in {"completed", "abandoned", "onboard", "assigned", "pending"}
        if r.outcome == "abandoned":
            assert r.t_assigned is None and r.t_abandon == pytest.approx(r.t_request + CFG.patience_min)
        if r.outcome == "completed":
            assert r.t_request <= r.t_assigned <= r.t_pickup <= r.t_dropoff <= CFG.horizon_min


def test_kpis_from_log_match_direct_computation(result):
    k = compute_kpis(result.log)
    reqs = result.requests
    waits = [r.pickup_at - r.requested_at for r in reqs if r.pickup_at is not None]
    assert k.n_requests == len(reqs)
    assert k.served_rate == pytest.approx(len(waits) / len(reqs))
    assert k.abandon_rate == pytest.approx(sum(r.abandoned_at is not None for r in reqs) / len(reqs))
    assert k.mean_wait_min == pytest.approx(np.mean(waits))
    assert k.p90_wait_min == pytest.approx(np.percentile(waits, 90))


def test_utilization_counts_trips_in_progress_at_horizon(result):
    # Verificação cruzada: utilização pelo log contra a média das amostras por minuto do monitor.
    k = compute_kpis(result.log)
    sampled = np.mean([busy for _, busy, _ in result.log.samples]) / CFG.n_vehicles
    assert k.utilization == pytest.approx(sampled, abs=0.02)
    assert any(leg.truncated for leg in result.log.legs), "cenário deveria ter viagem em curso no fim"


def test_window_restricts_requests_and_time():
    res = Simulation(CFG, NearestVehiclePolicy()).run()
    k = compute_kpis(res, (60.0, 120.0))
    assert k.n_requests == sum(60 <= r.requested_at < 120 for r in res.requests)
    with pytest.raises(ValueError):
        compute_kpis(res, (100.0, 500.0))


def test_log_roundtrip_preserves_everything(tmp_path):
    res = Simulation(CFG, NearestVehiclePolicy()).run()
    path = res.log.save(tmp_path / "x.log.json")
    back = EventLog.load(path)
    assert back.digest() == res.log.digest()
    assert compute_kpis(back) == compute_kpis(res.log)


def test_log_is_deterministic():
    a = Simulation(CFG, NearestVehiclePolicy()).run().log
    b = Simulation(CFG, NearestVehiclePolicy()).run().log
    assert a.digest() == b.digest()


def test_grid_route_is_shortest():
    net = GridNetwork(5, 1.0, 30.0)
    route = net.route((3, 1), (0, 4))
    assert route[0] == (3, 1) and route[-1] == (0, 4)
    assert len(route) - 1 == net.distance_km((3, 1), (0, 4))
    assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(route, route[1:], strict=False))
    assert net.route((2, 2), (2, 2)) == ((2, 2),)


def test_infinite_patience_never_abandons():
    from dataclasses import replace

    res = Simulation(replace(CFG, patience_min=None, n_vehicles=5), NearestVehiclePolicy()).run()
    assert not any(r.outcome == "abandoned" for r in res.log.requests)
    assert math.isfinite(compute_kpis(res).mean_wait_min)
