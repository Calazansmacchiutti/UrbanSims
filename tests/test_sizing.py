import itertools

import numpy as np
import pytest

from urbansim.experiments.scenario import parse_scenario
from urbansim.sizing import analytic
from urbansim.sizing.bisection import FleetSizer, ProfileNotSupported, bisect_min, widen
from urbansim.sizing.offline_bound import Trips, compatibility, min_path_cover
from urbansim.sizing.profiles import SLA, ServiceProfile, get_profile
from urbansim.sizing.sweep import Evaluator
from urbansim.world.network import GridNetwork

SMALL = parse_scenario(
    """
name: pequeno
horizon_min: 120
network: {size: 11, cell_km: 0.5, speed_kmh: 25}
demand: {per_hour: 60, profile: [1.0], patience_min: 10}
measurement: {warmup: {method: fixed, min: 30}}
"""
)


# --- bisseção ------------------------------------------------------------------


@pytest.mark.parametrize("target", [1, 2, 7, 50, 99, 100])
def test_bisection_finds_exact_threshold(target):
    calls = []

    def meets(n):
        calls.append(n)
        return n >= target

    lo, hi, log = widen(meets, 0, 100)
    assert bisect_min(meets, lo, hi) == target
    assert len(calls) <= 2 + 8  # extremos + log2(100)


def test_widen_moves_bracket_and_logs():
    lo, hi, log = widen(lambda n: n >= 300, 10, 40)
    assert lo < 300 <= hi and any("sobe" in m for m in log)
    lo, hi, log = widen(lambda n: n >= 3, 10, 40)
    assert lo < 3 <= hi and any("desce" in m for m in log)


# --- piso offline --------------------------------------------------------------


def _brute_force_cover(adj: np.ndarray, order: np.ndarray) -> int:
    """Menor número de cadeias: testa todas as partições do conjunto de viagens."""
    n = len(order)

    def partitions(items):
        if not items:
            yield []
            return
        first, rest = items[0], items[1:]
        for p in partitions(rest):
            for i in range(len(p)):
                yield p[:i] + [[first, *p[i]]] + p[i + 1 :]
            yield [[first], *p]

    def chain_ok(block):
        seq = sorted(block, key=lambda i: (order[i], i))
        return all(adj[a, b] for a, b in itertools.pairwise(seq))

    return min(len(p) for p in partitions(list(range(n))) if all(chain_ok(b) for b in p))


@pytest.mark.parametrize("seed", range(12))
def test_min_path_cover_equals_brute_force(seed):
    rng = np.random.default_rng(seed)
    n = int(rng.integers(2, 8))
    net = GridNetwork(6, 1.0, 30.0)  # 2 min por quadra
    start = np.sort(rng.uniform(0, 40, n))
    o = rng.integers(0, 6, (n, 2)).astype(float)
    d = rng.integers(0, 6, (n, 2)).astype(float)
    trips = Trips(start, o[:, 0], o[:, 1], d[:, 0], d[:, 1])
    adj = compatibility(trips, net, delta=float(rng.uniform(0, 8)), time_ordered=True)
    assert min_path_cover(adj) == _brute_force_cover(adj, start)


def test_compatibility_respects_travel_and_delay():
    net = GridNetwork(10, 1.0, 60.0)  # 1 min por quadra
    # viagem 0: t=0, (0,0)->(3,0), dura 3, termina em t=3 em (3,0); viagem 1 em (5,0) no t=4: chega em t=5
    trips = Trips(
        np.array([0.0, 4.0]),
        np.array([0.0, 5.0]),
        np.array([0.0, 0.0]),
        np.array([3.0, 9.0]),
        np.array([0.0, 0.0]),
    )
    assert not compatibility(trips, net, delta=0.5, time_ordered=True)[0, 1]
    assert compatibility(trips, net, delta=1.0, time_ordered=True)[0, 1]
    assert not compatibility(trips, net, delta=100.0, time_ordered=True)[1, 0]  # ordem temporal


# --- faixa analítica -----------------------------------------------------------


def test_bracket_is_ordered_and_scales_with_demand():
    sla = get_profile("ride_hailing").sla
    b1 = analytic.bracket(SMALL, sla)
    sc2 = SMALL.model_copy(update={"demand": SMALL.demand.model_copy(update={"per_hour": 240.0})})
    b2 = analytic.bracket(sc2, sla)
    assert 1 <= b1.lo < b1.hi and b2.lo > b1.lo and b2.hi > b1.hi
    assert b2.load == pytest.approx(4 * b1.load, rel=0.05)


# --- FleetSizer ----------------------------------------------------------------


def oracle(threshold: float, noise: float = 0.0, utilization: float = 0.7):
    """p90 = 7·threshold/n (+ ruído por semente): a meta p90 ≤ 7 vale a partir de n = threshold."""

    def run(n, seed):
        eps = noise * np.random.default_rng(seed).normal()
        return {
            "p90_wait_min": 7.0 * threshold / n + eps,
            "abandon_rate": 0.0,
            "utilization": utilization,
            "served_rate": 1.0,
            "mean_wait_min": 3.0,
            "empty_km_share": 0.3,
        }

    return run


def test_fleet_sizer_exact_on_deterministic_oracle():
    sizer = FleetSizer(SMALL, get_profile("ride_hailing"), evaluator=Evaluator(run=oracle(23)))
    res = sizer.min_fleet()
    assert res.n_star == 23 and res.ci == (23.0, 23.0) and res.converged
    assert res.replicas == 10  # já convergiu no mínimo de réplicas
    assert res.realized_bound_max <= res.n_star


def test_fleet_sizer_noisy_oracle_ci_contains_truth():
    sizer = FleetSizer(
        SMALL, get_profile("ride_hailing"), evaluator=Evaluator(run=oracle(30, noise=0.4)), replicas_max=80
    )
    res = sizer.min_fleet()
    assert res.ci[0] <= 30 <= res.ci[1]
    assert abs(res.n_star - 30) <= 2


def test_profiles_with_missing_modules_are_refused():
    with pytest.raises(ProfileNotSupported, match="pooling"):
        FleetSizer(SMALL, get_profile("transporte_sob_demanda"))
    sizer = FleetSizer(
        SMALL, get_profile("locadora"), evaluator=Evaluator(run=oracle(12)), allow_incomplete=True
    )
    res = sizer.min_fleet()
    assert any("PROVISÓRIO" in w for w in res.warnings)


def test_infeasible_target_is_reported_not_looped_forever():
    sizer = FleetSizer(
        SMALL,
        get_profile("locadora"),
        evaluator=Evaluator(run=oracle(12, utilization=0.4)),
        allow_incomplete=True,
    )
    with pytest.raises(RuntimeError, match="inviável"):
        sizer.min_fleet()


def test_fleet_sizer_real_simulation_small():
    profile = ServiceProfile("teste", "teste", "teste", SLA(6.0, 0.05), "veículos")
    res = FleetSizer(SMALL, profile, replicas_max=20).min_fleet()
    assert res.realized_bound_max <= res.n_star
    assert res.ci[0] <= res.n_star <= res.ci[1]
    below, at = res.kpis_below, res.kpis_at_n_star
    assert not profile.sla.meets(below) and profile.sla.meets(at)
