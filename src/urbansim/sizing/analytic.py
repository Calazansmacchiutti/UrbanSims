"""AnalyticSizer (M1.5): faixa inicial [lo, hi] para a bisseção de N*.

Usa a carga oferecida na janela de medição, como numa fila de servidores (Erlang):
    carga = λ · E[viagem com passageiro]    (veículos ocupados em média, em regime)
- lo = ⌊(1 − abandono máximo) · carga⌋: com menos veículos, nem os passageiros atendidos cabem.
- hi = ⌈λ · (E[viagem] + meta p90) + 3√carga⌉: cada atendimento ocupa no máximo a viagem mais uma
  busca do tamanho da meta, com folga de veículos livres da ordem de √carga (regime de
  Halfin-Whitt).

É uma SIMPLIFICAÇÃO do que ARQUITETURA.md previa (modelo de rede fechada de Benjaafar 2022 e a
escala λ^(2/3) de Besbes 2022): a faixa só serve para começar a bisseção. Quando ela não contém
N*, o FleetSizer alarga e registra o alargamento.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from urbansim.world.demand import generate_requests
from urbansim.world.network import GridNetwork


@dataclass(frozen=True)
class Bracket:
    lo: int
    hi: int
    load: float  # veículos ocupados com passageiro, em média, na janela
    arrival_per_min: float
    mean_ride_min: float


def window_arrival_rate(cfg, window: tuple[float, float]) -> float:
    """Taxa média de pedidos por minuto dentro da janela, pelo perfil horário."""
    t0, t1 = window
    ts = np.linspace(t0, t1, 241)[:-1] + (t1 - t0) / 480
    prof = cfg.demand_profile
    mult = np.array([prof[int(t // 60) % len(prof)] for t in ts])
    return cfg.demand_per_hour * float(mult.mean()) / 60.0


def bracket(scenario, sla, window: tuple[float, float] | None = None) -> Bracket:
    cfg = scenario.to_config()
    if window is None:
        window = scenario.fixed_window() or (0.0, cfg.horizon_min)
    net = GridNetwork(cfg.grid_size, cfg.cell_km, cfg.speed_kmh)
    reqs = generate_requests(cfg, net, np.random.default_rng(12345))
    if cfg.service_mean_min is not None:
        mean_ride = cfg.service_mean_min
    else:
        mean_ride = float(np.mean([net.travel_time(r.origin, r.destination) for r in reqs])) if reqs else 1.0
    lam = window_arrival_rate(cfg, window)
    load = lam * mean_ride
    lo = max(1, math.floor((1 - sla.abandon_max) * load))
    hi = max(lo + 1, math.ceil(lam * (mean_ride + sla.p90_wait_max_min) + 3 * math.sqrt(load)))
    return Bracket(lo, hi, load, lam, mean_ride)
