"""Gerador de demanda sintética: Poisson não homogêneo no tempo, origens concentradas no centro."""

import numpy as np

from urbansim.config import SimConfig
from urbansim.core.entities import Request
from urbansim.world.network.grid import GridNetwork


def rate_per_min(cfg: SimConfig, t: float) -> float:
    hour = int(t // 60) % len(cfg.demand_profile)
    return cfg.demand_per_hour * cfg.demand_profile[hour] / 60.0


def generate_requests(cfg: SimConfig, network: GridNetwork, rng: np.random.Generator) -> list[Request]:
    """Gera todos os pedidos do horizonte antes da simulação.

    Usa thinning (Lewis-Shedler): amostra na taxa máxima e aceita cada chegada
    com probabilidade taxa(t) / taxa_max. Gerar antes permite usar a mesma
    demanda para todas as políticas (números aleatórios comuns).
    """
    lam_max = cfg.demand_per_hour * max(cfg.demand_profile) / 60.0
    origin_w = network.center_weights()
    requests: list[Request] = []
    t = 0.0
    while True:
        t += rng.exponential(1.0 / lam_max)
        if t >= cfg.horizon_min:
            break
        if rng.random() > rate_per_min(cfg, t) / lam_max:
            continue
        (origin,) = network.sample(rng, 1, origin_w)
        destination = origin
        while destination == origin:
            (destination,) = network.sample(rng, 1)
        requests.append(
            Request(
                id=len(requests),
                requested_at=t,
                origin=origin,
                destination=destination,
                patience=cfg.patience_min,
            )
        )
    return requests
