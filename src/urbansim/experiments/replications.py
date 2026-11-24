"""Réplicas adaptativas com IC (M0.5).

Roda réplicas com sementes 0, 1, 2, ... até a meia-largura do IC do KPI-alvo ficar abaixo da
tolerância, respeitando o mínimo e o máximo de réplicas. A mesma lista de sementes é usada para
qualquer frota ou política, o que mantém os números aleatórios comuns.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from scipy import stats

from urbansim import tolerances as tol
from urbansim.analysis.warmup import resolve_window
from urbansim.core.engine import Simulation
from urbansim.core.kpis import compute_kpis


@dataclass(frozen=True)
class Estimate:
    mean: float
    half_width: float
    n: int  # réplicas com valor definido (KPIs indefinidos, como espera sem embarques, ficam de fora)

    def __str__(self) -> str:
        return f"{self.mean:.3f} ± {self.half_width:.3f}"


def confidence_interval(values, confidence: float = tol.CONFIDENCE) -> Estimate:
    x = np.asarray([v for v in values if not math.isnan(v)], dtype=float)
    n = len(x)
    if n == 0:
        return Estimate(float("nan"), float("inf"), 0)
    if n == 1:
        return Estimate(float(x[0]), float("inf"), 1)
    t = stats.t.ppf(0.5 + confidence / 2, n - 1)
    return Estimate(float(x.mean()), float(t * x.std(ddof=1) / math.sqrt(n)), n)


@dataclass(frozen=True)
class ReplicationResult:
    estimates: dict[str, Estimate]
    values: dict[str, list[float]]
    n: int
    converged: bool
    target: str


def target_tolerance(mean: float) -> float:
    return max(tol.P90_REL_HALF_WIDTH * abs(mean), tol.P90_ABS_HALF_WIDTH_MIN)


def adaptive_replications(
    run_one: Callable[[int], dict[str, float]],
    target: str = "p90_wait_min",
    tolerance: Callable[[float], float] = target_tolerance,
    n_min: int = tol.N_REPLICAS_MIN,
    n_max: int = tol.N_REPLICAS_MAX,
    confidence: float = tol.CONFIDENCE,
) -> ReplicationResult:
    """``run_one(semente)`` devolve os KPIs de uma réplica."""
    if not 2 <= n_min <= n_max:
        raise ValueError("precisa de 2 ≤ n_min ≤ n_max")
    values: dict[str, list[float]] = {}
    converged = False
    for seed in range(n_max):
        for k, v in run_one(seed).items():
            values.setdefault(k, []).append(float(v))
        if seed + 1 >= n_min:
            est = confidence_interval(values[target], confidence)
            if est.half_width <= tolerance(est.mean):
                converged = True
                break
    n = len(values[target])
    estimates = {k: confidence_interval(v, confidence) for k, v in values.items()}
    return ReplicationResult(estimates, values, n, converged, target)


def scenario_runner(scenario, n_vehicles: int | None = None) -> Callable[[int], dict[str, float]]:
    """KPIs de uma réplica do cenário na janela de medição dele."""

    def run_one(seed: int) -> dict[str, float]:
        log = Simulation(scenario.to_config(n_vehicles=n_vehicles, seed=seed), scenario.policy()).run().log
        return compute_kpis(log, resolve_window(scenario, log)).as_dict()

    return run_one
