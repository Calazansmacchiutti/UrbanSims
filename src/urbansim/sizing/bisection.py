"""FleetSizer (M1.2): menor frota N* que cumpre a meta do perfil, com IC.

1. Faixa inicial pelo AnalyticSizer; alarga (dobrando) até lo falhar e hi cumprir, e registra.
2. Bisseção inteira em N com R réplicas e as MESMAS sementes 0..R−1 em todo N (sementes comuns).
   N cumpre a meta quando a média das R réplicas cumpre.
3. Vizinhança N̂−k..N̂+k avaliada com as mesmas sementes; IC de N* por bootstrap das sementes
   (reamostra as réplicas e recalcula o menor N que cumpre).
4. Se a meia-largura do IC passa da tolerância, dobra R (até o máximo) e repete.

Também calcula, nas réplicas de N*, o piso de referência com futuro conhecido (Vazifeh 2018) e a
verificação V4 (reencadeamento das viagens realizadas ≤ N*).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

from urbansim import tolerances as tol
from urbansim.analysis.warmup import resolve_window
from urbansim.core.engine import Simulation
from urbansim.sizing import analytic
from urbansim.sizing.offline_bound import realized_bound, reference_floor
from urbansim.sizing.profiles import ServiceProfile
from urbansim.sizing.sweep import Evaluator, sweep


class ProfileNotSupported(RuntimeError):
    pass


class InvariantViolation(RuntimeError):
    pass


def bisect_min(meets: Callable[[int], bool], lo: int, hi: int) -> int:
    """Menor n em (lo, hi] com meets(n), supondo meets(lo) falso e meets(hi) verdadeiro."""
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if meets(mid):
            hi = mid
        else:
            lo = mid
    return hi


def widen(meets: Callable[[int], bool], lo: int, hi: int, n_max: int = 100_000) -> tuple[int, int, list[str]]:
    """Alarga [lo, hi] até meets(lo) falso e meets(hi) verdadeiro. Devolve a faixa e o registro."""
    log: list[str] = []
    while lo > 0 and meets(lo):
        new = lo // 2
        log.append(f"lo = {lo} já cumpre a meta; desce para {new}")
        hi, lo = lo, new
    while not meets(hi):
        if hi >= n_max:
            raise RuntimeError(
                f"nenhuma frota até {n_max} cumpre a meta (meta inviável? p.ex. utilização mínima cai com N)"
            )
        new = hi * 2
        log.append(f"hi = {hi} não cumpre a meta; sobe para {new}")
        lo, hi = hi, new
    return lo, hi, log


@dataclass
class SizingResult:
    scenario: str
    profile: str
    unit: str
    n_star: int
    ci: tuple[float, float]
    replicas: int
    converged: bool
    bracket_initial: tuple[int, int]
    bracket_final: tuple[int, int]
    widenings: list[str]
    load: float
    curve: list[dict]
    window: tuple[float, float] | None  # None = aquecimento por MSER-5 em cada réplica
    n_runs: int
    reference_floor: float  # média nas réplicas de N*
    realized_bound_max: int  # maior valor da V4 nas réplicas de N*
    warnings: list[str] = field(default_factory=list)
    kpis_at_n_star: dict[str, float] = field(default_factory=dict)
    kpis_below: dict[str, float] = field(default_factory=dict)

    @property
    def half_width(self) -> float:
        return (self.ci[1] - self.ci[0]) / 2


class FleetSizer:
    def __init__(
        self,
        scenario,
        profile: ServiceProfile,
        evaluator: Evaluator | None = None,
        workers: int = 1,
        replicas_min: int = tol.N_REPLICAS_MIN,
        replicas_max: int = tol.N_REPLICAS_MAX,
        target_half_width: float = tol.NSTAR_HALF_WIDTH,
        neighborhood: int = 3,
        bootstrap: int = 2000,
        allow_incomplete: bool = False,
        progress: Callable[[str], None] | None = None,
    ) -> None:
        missing = profile.missing()
        if missing and not allow_incomplete:
            raise ProfileNotSupported(
                f"o perfil {profile.name} exige módulos que ainda não existem: {', '.join(missing)}"
            )
        self.scenario = scenario
        self.profile = profile
        self.evaluator = evaluator or Evaluator(scenario, workers=workers)
        self.replicas_min = replicas_min
        self.replicas_max = replicas_max
        self.target_half_width = target_half_width
        self.k = neighborhood
        self.bootstrap = bootstrap
        self.missing = missing
        self.progress = progress or (lambda msg: None)

    def _meets(self, replicas: int) -> Callable[[int], bool]:
        seeds = range(replicas)
        return lambda n: self.profile.sla.meets(self.evaluator.means(n, seeds))

    def _bootstrap_ci(self, n_hat: int, replicas: int) -> tuple[tuple[float, float], list[int], bool]:
        """IC de N* por bootstrap das sementes, na vizinhança de n_hat."""
        lo_n = max(1, n_hat - self.k)
        sizes = list(range(lo_n, n_hat + self.k + 1))
        seeds = list(range(replicas))
        self.evaluator.prefetch((n, s) for n in sizes for s in seeds)
        keys = ("p90_wait_min", "abandon_rate", "utilization")
        arr = {
            k: np.array([[self.evaluator.kpis(n, s)[k] for s in seeds] for n in sizes], dtype=float)
            for k in keys
        }
        rng = np.random.default_rng(2024)
        idx = rng.integers(0, replicas, size=(self.bootstrap, replicas))
        sla = self.profile.sla
        stars = []
        edge_hits = 0
        for row in idx:
            means = {k: np.nanmean(arr[k][:, row], axis=1) for k in keys}
            ok = [sla.meets({k: float(means[k][i]) for k in keys}) for i in range(len(sizes))]
            n_star = next((sizes[i] for i, good in enumerate(ok) if good), sizes[-1] + 1)
            if n_star in (sizes[0], sizes[-1] + 1) and sizes[0] > 1:
                edge_hits += 1
            stars.append(n_star)
        lo, hi = np.percentile(stars, [100 * (1 - tol.CONFIDENCE) / 2, 100 * (1 + tol.CONFIDENCE) / 2])
        return (float(lo), float(hi)), stars, edge_hits > 0.025 * self.bootstrap

    def min_fleet(self) -> SizingResult:
        sc, sla = self.scenario, self.profile.sla
        window = sc.fixed_window()  # None = MSER-5 em cada réplica
        br = analytic.bracket(sc, sla, window)
        initial = (br.lo, br.hi)
        widenings: list[str] = []
        replicas = self.replicas_min
        lo, hi = initial
        while True:
            meets = self._meets(replicas)
            lo, hi, log = widen(meets, lo, hi, n_max=20 * initial[1])
            widenings += [f"R = {replicas}: {m}" for m in log]
            n_hat = bisect_min(meets, lo, hi)
            ci, _, edge = self._bootstrap_ci(n_hat, replicas)
            while edge and self.k < 40:
                self.k *= 2
                ci, _, edge = self._bootstrap_ci(n_hat, replicas)
            hw = (ci[1] - ci[0]) / 2
            self.progress(
                f"R = {replicas}: N* = {n_hat}, IC [{ci[0]:.0f}, {ci[1]:.0f}], {self.evaluator.n_runs} simulações"
            )
            if hw <= self.target_half_width or replicas >= self.replicas_max:
                break
            replicas = min(2 * replicas, self.replicas_max)
            lo, hi = max(1, math.floor(ci[0]) - 1), math.ceil(ci[1]) + 1

        converged = hw <= self.target_half_width
        seeds = range(replicas)
        warnings = []
        if self.missing:
            warnings.append("resultado PROVISÓRIO: faltam " + ", ".join(self.missing))
        if not converged:
            warnings.append(
                f"IC de N* com meia-largura {hw:.1f} > {self.target_half_width} veículo mesmo com {replicas} réplicas"
            )
        if not initial[0] < n_hat <= initial[1]:
            warnings.append(f"a faixa analítica {initial} não continha N* = {n_hat}")

        # Pisos com futuro conhecido, nas réplicas de N* (até 10, para não pesar).
        floors, realized = [], []
        for seed in list(seeds)[:10]:
            sim = Simulation(sc.to_config(n_vehicles=n_hat, seed=seed), sc.policy())
            log = sim.run().log
            w = resolve_window(sc, log)
            floors.append(reference_floor(log, sim.network, w, sla.p90_wait_max_min).n_vehicles)
            realized.append(realized_bound(log, sim.network).n_vehicles)
        if max(realized) > n_hat:
            raise InvariantViolation(
                f"V4 falhou: reencadeamento das viagens realizadas usa {max(realized)} > N*"
            )
        floor = float(np.mean(floors))
        if floor > n_hat:
            warnings.append(f"piso de referência {floor:.1f} > N* (a meta tolera desistências e atrasos)")

        lo_c = max(1, n_hat - 2 * self.k)
        curve_sizes = sorted(
            set(range(lo_c, n_hat + 2 * self.k + 1, max(1, self.k // 2))) | {n_hat - 1, n_hat}
        )
        curve_sizes = [n for n in curve_sizes if n >= 1]
        curve = [p.curve_dict() for p in sweep(self.evaluator, curve_sizes, replicas)]
        return SizingResult(
            scenario=sc.name,
            profile=self.profile.name,
            unit=self.profile.unit,
            n_star=n_hat,
            ci=ci,
            replicas=replicas,
            converged=converged,
            bracket_initial=initial,
            bracket_final=(lo, hi),
            widenings=widenings,
            load=br.load,
            curve=curve,
            window=window,
            n_runs=self.evaluator.n_runs,
            reference_floor=floor,
            realized_bound_max=max(realized),
            warnings=warnings,
            kpis_at_n_star=self.evaluator.means(n_hat, seeds),
            kpis_below=self.evaluator.means(n_hat - 1, seeds) if n_hat > 1 else {},
        )
