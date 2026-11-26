from dataclasses import replace

import numpy as np
import pytest

from urbansim import SimConfig, Simulation, compute_kpis
from urbansim.core.entities import Request, RequestStatus, Vehicle
from urbansim.policies.dispatch import BatchHungarianPolicy, NearestVehiclePolicy
from urbansim.world.demand import generate_requests
from urbansim.world.network.grid import GridNetwork

CFG = SimConfig(horizon_min=120, n_vehicles=10, demand_per_hour=90)


def test_demand_is_reproducible_and_near_expected_rate():
    net = GridNetwork(CFG.grid_size, CFG.cell_km, CFG.speed_kmh)
    a = generate_requests(CFG, net, np.random.default_rng(1))
    b = generate_requests(CFG, net, np.random.default_rng(1))
    assert [(r.requested_at, r.origin) for r in a] == [(r.requested_at, r.origin) for r in b]
    # perfil (0.6, 1.0) nas 2 primeiras horas -> 90 * 1.6 = 144 esperados
    assert 100 < len(a) < 190
    assert all(r.origin != r.destination for r in a)


@pytest.mark.parametrize("policy", [NearestVehiclePolicy(), BatchHungarianPolicy(batch_interval=1.0)])
def test_every_request_ends_in_a_consistent_state(policy):
    res = Simulation(CFG, policy).run()
    for r in res.requests:
        if r.status is RequestStatus.ABANDONED:
            assert r.assigned_at is None
        if r.pickup_at is not None:
            assert r.requested_at <= r.assigned_at <= r.pickup_at
            assert r.wait_time <= r.patience + 60  # espera = paciência + busca
    k = compute_kpis(res)
    assert 0 <= k.served_rate <= 1 and 0 <= k.utilization <= 1


def test_same_seed_gives_same_scenario_across_policies():
    a = Simulation(CFG, NearestVehiclePolicy())
    b = Simulation(CFG, BatchHungarianPolicy())
    assert [r.requested_at for r in a.requests] == [r.requested_at for r in b.requests]
    assert [v.location for v in a.vehicles] == [v.location for v in b.vehicles]
    c = Simulation(replace(CFG, seed=7), NearestVehiclePolicy())
    assert [r.requested_at for r in a.requests] != [r.requested_at for r in c.requests]


def test_hungarian_beats_greedy_on_crossed_case():
    net = GridNetwork(10, 1.0, 60.0)
    # Guloso dá v0 para o pedido 0 (dist 1) e sobra v1 longe do pedido 1 (dist 8): total 9.
    # Ótimo: v0->r1 (dist 1), v1->r0 (dist 3): total 4.
    v0, v1 = Vehicle(0, (1, 0)), Vehicle(1, (5, 0))
    r0 = Request(0, 0.0, (2, 0), (9, 9), 10)
    r1 = Request(1, 0.1, (0, 0), (9, 9), 10)
    greedy = NearestVehiclePolicy().assign(0, [r0, r1], [v0, v1], net)
    optimal = BatchHungarianPolicy().assign(0, [r0, r1], [v0, v1], net)

    def cost(pairs):
        return sum(net.travel_time(v.location, r.origin) for v, r in pairs)

    assert cost(optimal) < cost(greedy)
