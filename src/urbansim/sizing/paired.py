"""IC pareado da diferença de N* entre duas variantes (E20, PLANO §10.2).

Dois braços rodam com as mesmas sementes (números aleatórios comuns). Comparar os ICs de cada N* separados
joga fora esse pareamento: a variação entre sementes, que é comum aos dois braços, entra duas vezes. Aqui cada
linha do bootstrap sorteia **um** conjunto de sementes e calcula N*ₐ e N*_b com ele; a diferença relativa
(N*_b − N*ₐ) / N*ₐ ganha um IC que só reflete o que difere entre os braços.

Lição do logistic-data-assesment: com sementes comuns o IC pareado fica estreito a ponto de um efeito
irrelevante passar. Por isso o gate exige um efeito mínimo (``tolerances.AB_MIN_EFFECT``), não só IC longe
de zero.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from urbansim import tolerances as tol

KEYS = ("p90_wait_min", "abandon_rate", "utilization")


@dataclass(frozen=True)
class SeedGrid:
    """KPIs por (N, semente) na vizinhança de um N*: o que o bootstrap pareado precisa de cada braço."""

    sizes: list[int]
    seeds: list[int]
    kpis: dict[str, list[list[float]]]  # kpi -> [tamanho][semente]

    def array(self, key: str, n_seeds: int) -> np.ndarray:
        return np.array(self.kpis[key], dtype=float)[:, :n_seeds]


def seed_grid(evaluator, n_star: int, replicas: int, k: int = 5) -> SeedGrid:
    sizes = list(range(max(1, n_star - k), n_star + k + 1))
    seeds = list(range(replicas))
    evaluator.prefetch((n, s) for n in sizes for s in seeds)
    kpis = {key: [[float(evaluator.kpis(n, s)[key]) for s in seeds] for n in sizes] for key in KEYS}
    return SeedGrid(sizes, seeds, kpis)


def _meets(sla, means: dict[str, np.ndarray]) -> np.ndarray:
    """Meta cumprida por tamanho (vetorizado; NaN viola, como em SLA.meets)."""
    ok = (means["p90_wait_min"] <= sla.p90_wait_max_min) & (means["abandon_rate"] <= sla.abandon_max)
    if sla.utilization_min is not None:
        ok &= means["utilization"] >= sla.utilization_min
    return ok


def nstar_per_row(grid: SeedGrid, sla, idx: np.ndarray) -> tuple[np.ndarray, int]:
    """N* de cada linha de sementes sorteadas; também conta quantas linhas bateram na borda da vizinhança."""
    n_seeds = idx.max() + 1
    arr = {k: grid.array(k, n_seeds) for k in KEYS}
    sizes = np.array(grid.sizes)
    out = np.empty(len(idx), dtype=int)
    edge = 0
    with np.errstate(all="ignore"):  # uma réplica sem embarques tem p90 NaN: a média ignora
        for i, row in enumerate(idx):
            means = {k: np.nanmean(arr[k][:, row], axis=1) for k in KEYS}
            ok = _meets(sla, means)
            hit = np.flatnonzero(ok)
            if hit.size == 0:
                out[i], edge = sizes[-1] + 1, edge + 1
            else:
                out[i] = sizes[hit[0]]
                edge += int(hit[0] == 0 and sizes[0] > 1)
    return out, edge


@dataclass(frozen=True)
class PairedDelta:
    a: str
    b: str
    n_a: int  # N* com as sementes comuns
    n_b: int
    seeds: int  # sementes comuns usadas
    rel: tuple[float, float, float]  # (estimativa, IC baixo, IC alto) de (N*_b − N*ₐ) / N*ₐ
    abs: tuple[float, float, float]  # o mesmo em veículos
    edge_share: float  # fração das linhas em que algum braço bateu na borda da vizinhança
    warnings: list[str] = field(default_factory=list)


def paired_delta(
    a: str,
    grid_a: SeedGrid,
    b: str,
    grid_b: SeedGrid,
    sla,
    bootstrap: int = 2000,
    seed: int = 2024,
    paired: bool = True,
) -> PairedDelta:
    """Δ de N* de ``b`` contra ``a``. ``paired=False`` sorteia sementes independentes (só para testes)."""
    r = min(len(grid_a.seeds), len(grid_b.seeds))
    rng = np.random.default_rng(seed)
    idx_a = rng.integers(0, r, size=(bootstrap, r))
    idx_b = idx_a if paired else rng.integers(0, r, size=(bootstrap, r))
    full = np.arange(r)[None, :]
    (na,), _ = nstar_per_row(grid_a, sla, full)
    (nb,), _ = nstar_per_row(grid_b, sla, full)
    sa, ea = nstar_per_row(grid_a, sla, idx_a)
    sb, eb = nstar_per_row(grid_b, sla, idx_b)
    d_abs = sb - sa
    d_rel = d_abs / sa
    lo_q, hi_q = 100 * (1 - tol.CONFIDENCE) / 2, 100 * (1 + tol.CONFIDENCE) / 2
    edge = (ea + eb) / (2 * bootstrap)
    warnings = []
    if edge > 0.025:
        warnings.append(f"{edge:.1%} das linhas do bootstrap bateram na borda da vizinhança: IC subestimado")
    return PairedDelta(
        a,
        b,
        int(na),
        int(nb),
        r,
        (float((nb - na) / na), *map(float, np.percentile(d_rel, [lo_q, hi_q]))),
        (float(nb - na), *map(float, np.percentile(d_abs, [lo_q, hi_q]))),
        float(edge),
        warnings,
    )


@dataclass(frozen=True)
class Gate:
    """Pergunta A/B registrada antes de rodar. ``direction`` diz o que é ganho: b menor ou maior que a."""

    id: str
    question: str
    a: str
    b: str
    # "menor": passa se Δ < −mínimo; "maior": passa se Δ > +mínimo;
    # "nao_pior": não inferioridade, passa se o IC inteiro ficar abaixo de +mínimo (b não piora a)
    direction: str = "menor"
    veto_of: str | None = None  # este gate é o controle de outro: o outro só vale se este passar


def gate_outcome(delta: PairedDelta, direction: str, min_effect: float = tol.AB_MIN_EFFECT) -> str:
    """'passa', 'empate' (IC inteiro dentro de ±mínimo) ou 'não passa'."""
    _, lo, hi = delta.rel
    if direction == "nao_pior":
        return "passa" if hi < min_effect else "não passa"
    if direction == "menor" and hi < -min_effect:
        return "passa"
    if direction == "maior" and lo > min_effect:
        return "passa"
    if lo >= -min_effect and hi <= min_effect:
        return "empate"
    return "não passa"
