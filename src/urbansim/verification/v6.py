"""V6: equilíbrio dos motoristas em duas zonas (MULTIAGENTE.md §3).

Duas zonas com taxas de pedidos λ_1 = 3 λ_2. O tempo esperado até a próxima corrida numa zona é
T_z = deslocamento + (livres_z + 1) / λ_z.

- **V6a, mercado estático (sem SimPy, sem deslocamento):** N motoristas decidem em rodadas, com o
  mesmo código de comportamento do simulador. Quem vê a oferta chega ao equilíbrio de Wardrop:
  livres_1 / livres_2 = λ_1 / λ_2, com folga de um motorista (a divisão é inteira). Quem vê só a
  demanda vai todo para a zona 1 (manada).
- **V6b, simulação:** cidade 10 × 10 km dividida em 2 × 2 zonas; só as duas de baixo têm pedidos,
  com origem e destino na mesma zona. Mede-se, na média do tempo depois do aquecimento, quantos
  carros livres ficam em cada zona, em dois níveis de demanda. Com oferta visível, a razão fica
  perto de 3 nos dois níveis (critério: dentro de ±35%). Só com a demanda, a razão depende do nível:
  com demanda alta o motorista não sai da zona fria (o deslocamento custa mais que a fila que ele
  não vê); com demanda baixa ele corre para a quente (manada). Isso é reportado, não exigido: era a
  hipótese inicial da E13 ("sem oferta visível, todos vão para a zona mais quente") e ela só vale
  quando 1/λ é grande perto do deslocamento.

O ±35% da V6b é folga para o que o mercado estático não tem: deslocamento entre zonas, carros
sendo chamados, a viagem que leva o carro de volta e o ruído do logit.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from urbansim.agents import DriversConfig, Observation, SegueDemanda, SegueOportunidade, ZoneGrid, ZoneView
from urbansim.analysis.replay import position_at
from urbansim.config import SimConfig
from urbansim.core.engine import Simulation
from urbansim.core.entities import Request
from urbansim.policies.dispatch import NearestVehiclePolicy

RATIO = 3.0
V6B_REL_TOL = 0.35


# --- V6a ----------------------------------------------------------------------------


def static_market(
    rates: tuple[float, ...],
    n_drivers: int,
    sees_supply: bool,
    temperature: float = 0.01,
    rounds: int = 30,
    seed: int = 0,
) -> np.ndarray:
    """Motoristas livres por zona depois de ``rounds`` rodadas de decisões em ordem sorteada."""
    rng = np.random.default_rng(seed)
    behavior = (SegueOportunidade if sees_supply else SegueDemanda)(temperature)
    zone = rng.integers(0, len(rates), size=n_drivers)
    for _ in range(rounds):
        for d in rng.permutation(n_drivers):
            counts = np.bincount(zone, minlength=len(rates))
            here = int(zone[d])
            views = tuple(
                ZoneView(
                    z,
                    (z, 0),
                    rates[z],
                    int(counts[z]) - (1 if z == here else 0) if sees_supply else None,
                    0.0,
                )
                for z in range(len(rates))
            )
            action = behavior.on_idle(Observation(0.0, int(d), (here, 0), here, 0.0, views), rng)
            if hasattr(action, "zone"):
                zone[d] = action.zone
    return np.bincount(zone, minlength=len(rates))


@dataclass(frozen=True)
class V6aResult:
    supply_aware: tuple[int, int]
    demand_only: tuple[int, int]
    expected: tuple[float, float]

    @property
    def passed(self) -> bool:
        a = self.supply_aware
        return abs(a[0] - self.expected[0]) <= 1 and self.demand_only[1] == 0


def v6a_static(n_drivers: int = 40, rates: tuple[float, float] = (1.5, 0.5)) -> V6aResult:
    share = rates[0] / sum(rates)
    aware = static_market(rates, n_drivers, True)
    naive = static_market(rates, n_drivers, False)
    return V6aResult(
        (int(aware[0]), int(aware[1])),
        (int(naive[0]), int(naive[1])),
        (n_drivers * share, n_drivers * (1 - share)),
    )


# --- V6b ----------------------------------------------------------------------------

TOY = SimConfig(
    grid_size=10, cell_km=1.0, speed_kmh=25.0, n_vehicles=40, horizon_min=360.0, patience_min=10.0
)
TOY_ZONE_KM = 5.0  # 2 × 2 zonas de 5 × 5 nós


def two_zone_requests(cfg: SimConfig, rates_per_min: tuple[float, float], seed: int) -> list[Request]:
    """Pedidos só nas zonas de baixo: zona 0 (x < 5) e zona 1 (x ≥ 5), origem e destino na mesma zona."""
    rng = np.random.default_rng(seed)
    half = cfg.grid_size // 2
    out: list[Request] = []
    for z, rate in enumerate(rates_per_min):
        t = 0.0
        while True:
            t += rng.exponential(1 / rate)
            if t >= cfg.horizon_min:
                break
            x0 = z * half
            o = (int(rng.integers(x0, x0 + half)), int(rng.integers(0, half)))
            d = o
            while d == o:
                d = (int(rng.integers(x0, x0 + half)), int(rng.integers(0, half)))
            out.append(Request(0, t, o, d, cfg.patience_min))
    out.sort(key=lambda r: r.requested_at)
    for i, r in enumerate(out):
        r.id = i
    return out


def mean_free_by_zone(log, zones: ZoneGrid, t0: float) -> np.ndarray:
    """Carros livres (parados ou reposicionando) por zona, na média por minuto de [t0, horizonte)."""
    cfg = log.config
    acc = np.zeros(zones.n)
    times = np.arange(t0, log.horizon, 1.0)
    for leg in log.legs:
        if leg.state not in ("idle", "repositioning"):
            continue
        for t in times[(times >= leg.t_start) & (times < leg.t_end)]:
            x, y = position_at(leg, float(t), cfg["speed_kmh"], cfg["cell_km"])
            acc[zones.zone_of((int(x + 0.5), int(y + 0.5)))] += 1
    return acc / len(times)


LEVELS = ((1.5, 0.5), (0.6, 0.2))  # pedidos por minuto nas zonas 0 e 1: demanda alta e baixa
BEHAVIORS = ("parado", "segue_demanda", "segue_oportunidade")


@dataclass(frozen=True)
class V6bResult:
    rates: tuple[tuple[float, float], ...]
    free: dict[str, tuple[tuple[float, float], ...]]  # comportamento -> livres nas zonas 0 e 1, por nível

    def ratio(self, behavior: str, level: int) -> float:
        a, b = self.free[behavior][level]
        return a / b if b else float("inf")

    @property
    def passed(self) -> bool:
        """Com oferta visível, a razão fica a ±35% de 3 em todos os níveis de demanda."""
        return all(
            abs(self.ratio("segue_oportunidade", i) - RATIO) <= V6B_REL_TOL * RATIO
            for i in range(len(self.rates))
        )


def v6b_simulation(seeds: range = range(5), levels=LEVELS, warmup: float = 60.0) -> V6bResult:
    zones = ZoneGrid(TOY.grid_size, TOY.cell_km, TOY_ZONE_KM)
    free: dict[str, list[tuple[float, float]]] = {b: [] for b in BEHAVIORS}
    for rates in levels:
        for name in BEHAVIORS:
            acc = np.zeros(zones.n)
            for seed in seeds:
                cfg = SimConfig(**{**TOY.__dict__, "seed": seed})
                sim = Simulation(
                    cfg,
                    NearestVehiclePolicy(),
                    requests=two_zone_requests(cfg, rates, seed),
                    drivers=DriversConfig(behavior=name, zone_km=TOY_ZONE_KM, temperature_min=1.0),
                )
                acc += mean_free_by_zone(sim.run().log, zones, warmup)
            acc /= len(seeds)
            free[name].append((float(acc[0]), float(acc[1])))
    return V6bResult(tuple(levels), {k: tuple(v) for k, v in free.items()})
