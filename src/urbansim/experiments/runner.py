"""Comparação de políticas: mesmas sementes (mesma demanda e frota inicial) para todas."""

from collections.abc import Callable, Iterable
from dataclasses import replace

import numpy as np

from urbansim.config import SimConfig
from urbansim.core.engine import Simulation
from urbansim.core.kpis import KPIs, compute_kpis
from urbansim.policies.dispatch.base import DispatchPolicy

PolicyFactory = Callable[[], DispatchPolicy]


def run_experiment(
    cfg: SimConfig, policies: dict[str, PolicyFactory], seeds: Iterable[int]
) -> dict[str, list[KPIs]]:
    seeds = list(seeds)
    results: dict[str, list[KPIs]] = {}
    for name, make in policies.items():
        results[name] = [compute_kpis(Simulation(replace(cfg, seed=s), make()).run()) for s in seeds]
    return results


def summarize(results: dict[str, list[KPIs]]) -> str:
    """Tabela de médias por política, com desvio-padrão entre sementes."""
    fields = ["served_rate", "abandon_rate", "mean_wait_min", "p90_wait_min", "empty_km_share", "utilization"]
    header = f"{'política':<10}" + "".join(f"{f:>20}" for f in fields)
    lines = [header, "-" * len(header)]
    for name, runs in results.items():
        cells = []
        for f in fields:
            vals = np.array([getattr(k, f) for k in runs])
            cells.append(f"{np.nanmean(vals):>12.3f} ±{np.nanstd(vals):>6.3f}")
        lines.append(f"{name:<10}" + "".join(cells))
    return "\n".join(lines)
