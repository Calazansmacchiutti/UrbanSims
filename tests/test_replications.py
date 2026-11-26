import numpy as np
import pytest

from urbansim import tolerances as tol
from urbansim.experiments.replications import (
    adaptive_replications,
    confidence_interval,
    target_tolerance,
)


def fake_runner(mean: float, sd: float):
    def run_one(seed: int) -> dict[str, float]:
        rng = np.random.default_rng(seed)
        return {"p90_wait_min": rng.normal(mean, sd), "served_rate": 0.9}

    return run_one


def test_stops_when_half_width_reaches_tolerance():
    res = adaptive_replications(fake_runner(10.0, 1.5))
    assert res.converged
    est = res.estimates["p90_wait_min"]
    assert est.half_width <= target_tolerance(est.mean)
    # Com uma réplica a menos, ainda não tinha convergido (senão teria parado antes).
    if res.n > tol.N_REPLICAS_MIN:
        prev = confidence_interval(res.values["p90_wait_min"][:-1])
        assert prev.half_width > target_tolerance(prev.mean)


def test_respects_minimum_replicas():
    res = adaptive_replications(fake_runner(10.0, 0.0001))
    assert res.n == tol.N_REPLICAS_MIN and res.converged


def test_respects_maximum_and_reports_non_convergence():
    res = adaptive_replications(fake_runner(10.0, 50.0), n_max=30)
    assert res.n == 30 and not res.converged


def test_same_seeds_for_any_configuration():
    seen = []

    def run_one(seed):
        seen.append(seed)
        return {"p90_wait_min": 1.0}

    adaptive_replications(run_one)
    assert seen == list(range(len(seen)))


def test_ci_coverage_close_to_nominal():
    rng = np.random.default_rng(42)
    hits = 0
    trials = 2000
    for _ in range(trials):
        est = confidence_interval(rng.exponential(5.0, 15))  # distribuição assimétrica
        hits += abs(est.mean - 5.0) <= est.half_width
    assert 0.90 <= hits / trials <= 0.97


def test_ci_ignores_undefined_values():
    est = confidence_interval([1.0, float("nan"), 3.0])
    assert est.n == 2 and est.mean == pytest.approx(2.0)


def test_invalid_bounds_rejected():
    with pytest.raises(ValueError):
        adaptive_replications(fake_runner(1, 1), n_min=1)
