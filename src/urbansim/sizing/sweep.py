"""Varredura de N (M1.1): curva serviço × frota com as mesmas sementes em todo N.

Avaliações ficam num cache (N, semente) -> KPIs, compartilhado com a bisseção (sizing/bisection.py)
para nunca simular duas vezes a mesma réplica.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from urbansim.experiments.replications import Estimate, confidence_interval, scenario_runner

KPIS = ("served_rate", "abandon_rate", "mean_wait_min", "p90_wait_min", "empty_km_share", "utilization")


def _run_pair(scenario, n: int, seed: int) -> dict[str, float]:
    return scenario_runner(scenario, n)(seed)


class Evaluator:
    """KPIs de (N, semente) com cache. ``run`` pode ser trocado por um oráculo nos testes.

    Com ``workers > 1`` as réplicas que faltam são simuladas em paralelo (processos), e o
    resultado é idêntico ao sequencial: cada réplica depende só de (N, semente).
    """

    def __init__(
        self,
        scenario=None,
        run: Callable[[int, int], dict[str, float]] | None = None,
        workers: int = 1,
    ) -> None:
        self.scenario = scenario
        self.workers = workers if run is None else 1
        self._pool = None
        if run is None:
            if scenario is None:
                raise ValueError("passe um cenário ou uma função run(n, semente)")

            def run(n: int, seed: int) -> dict[str, float]:
                return scenario_runner(scenario, n)(seed)

        self._run = run
        self.cache: dict[tuple[int, int], dict[str, float]] = {}

    def kpis(self, n: int, seed: int) -> dict[str, float]:
        key = (n, seed)
        if key not in self.cache:
            self.cache[key] = self._run(n, seed)
        return self.cache[key]

    def prefetch(self, pairs: Iterable[tuple[int, int]]) -> None:
        missing = [p for p in dict.fromkeys(pairs) if p not in self.cache]
        if self.workers <= 1 or len(missing) < 2:
            for n, seed in missing:
                self.kpis(n, seed)
            return
        if self._pool is None:
            from concurrent.futures import ProcessPoolExecutor

            self._pool = ProcessPoolExecutor(max_workers=self.workers)
        futures = {p: self._pool.submit(_run_pair, self.scenario, *p) for p in missing}
        for p, f in futures.items():
            self.cache[p] = f.result()

    def close(self) -> None:
        if self._pool is not None:
            self._pool.shutdown()
            self._pool = None

    def values(self, n: int, seeds: Iterable[int], kpi: str) -> list[float]:
        seeds = list(seeds)
        self.prefetch((n, s) for s in seeds)
        return [self.kpis(n, s)[kpi] for s in seeds]

    def means(self, n: int, seeds: Iterable[int]) -> dict[str, float]:
        seeds = list(seeds)
        self.prefetch((n, s) for s in seeds)
        rows = [self.kpis(n, s) for s in seeds]
        out = {}
        for k in rows[0]:
            vals = [r[k] for r in rows if r[k] == r[k]]  # ignora NaN
            out[k] = sum(vals) / len(vals) if vals else float("nan")
        return out

    @property
    def n_runs(self) -> int:
        return len(self.cache)


@dataclass(frozen=True)
class SweepPoint:
    n: int
    estimates: dict[str, Estimate]

    def mean(self, kpi: str) -> float:
        return self.estimates[kpi].mean

    def curve_dict(self) -> dict:
        e = self.estimates
        return {
            "n": self.n,
            "p90_wait_min": e["p90_wait_min"].mean,
            "p90_hw": e["p90_wait_min"].half_width,
            "abandon_rate": e["abandon_rate"].mean,
            "abandon_hw": e["abandon_rate"].half_width,
            "served_rate": e["served_rate"].mean,
            "utilization": e["utilization"].mean,
        }


def sweep(evaluator: Evaluator, sizes: Iterable[int], replicas: int) -> list[SweepPoint]:
    seeds = range(replicas)
    sizes = list(sizes)
    evaluator.prefetch((n, s) for n in sizes for s in seeds)
    points = []
    for n in sizes:
        points.append(SweepPoint(n, {k: confidence_interval(evaluator.values(n, seeds, k)) for k in KPIS}))
    return points
