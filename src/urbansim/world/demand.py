"""Gerador de demanda sintética: Poisson não homogêneo no tempo, origens concentradas no centro.

Opcionalmente um processo de Cox log-gaussiano (PLANO §18): a taxa λ(t) ganha um multiplicador M(t) de média 1,
o mesmo para a cidade inteira, que muda a cada ``cox_step_min`` e tem memória de ``cox_tau_min``:

    λ_efetiva(t) = λ(t) · M(t),  M = exp(σ·X − σ²/2),  X um AR(1) gaussiano estacionário,
    corr(X_k, X_{k+j}) = exp(−j · passo / τ),  CV de M = √(e^{σ²} − 1).

A média dos pedidos não muda; a variância das contagens cresce (as rajadas que o dado da TLC mostrou).
"""

import math

import numpy as np

from urbansim.config import SimConfig
from urbansim.core.entities import Request
from urbansim.world.network.grid import GridNetwork


def rate_per_min(cfg: SimConfig, t: float) -> float:
    hour = int(t // 60) % len(cfg.demand_profile)
    return cfg.demand_per_hour * cfg.demand_profile[hour] / 60.0


def center_at(cfg: SimConfig, t: float) -> tuple[float, float] | None:
    """Centro da demanda no instante ``t`` (min): interpolação linear do ``center_path`` entre as horas."""
    path = cfg.center_path
    if path is None:
        return None
    h = t / 60.0
    i = int(h)
    if i >= len(path) - 1:
        return tuple(path[-1])
    f = h - i
    (x0, y0), (x1, y1) = path[i], path[i + 1]
    return (x0 + f * (x1 - x0), y0 + f * (y1 - y0))


def origin_weights(cfg: SimConfig, network: GridNetwork, t: float) -> np.ndarray:
    """Probabilidade de cada nó ser a origem de um pedido feito em ``t``."""
    return network.center_weights(center=center_at(cfg, t))


COX_STREAM = 8  # corrente aleatória própria do multiplicador (as do motor e dos agentes vêm antes)


def cox_multiplier(cfg: SimConfig) -> np.ndarray | None:
    """M de cada passo do horizonte (média 1), ou None sem Cox. Determinístico pela semente do cenário."""
    if cfg.cox_cv <= 0:
        return None
    steps = int(math.ceil(cfg.horizon_min / cfg.cox_step_min)) + 1
    sigma = math.sqrt(math.log1p(cfg.cox_cv**2))
    rho = math.exp(-cfg.cox_step_min / cfg.cox_tau_min) if cfg.cox_tau_min > 0 else 0.0
    rng = np.random.default_rng(np.random.SeedSequence(cfg.seed, spawn_key=(COX_STREAM,)))
    eps = rng.standard_normal(steps)
    x = np.empty(steps)
    x[0] = eps[0]
    k = math.sqrt(1 - rho**2)
    for i in range(1, steps):
        x[i] = rho * x[i - 1] + k * eps[i]
    return np.exp(sigma * x - sigma**2 / 2)


def cox_vmr(mean_per_step: float, cv: float, tau_min: float, step_min: float, m: int) -> float:
    """VMR teórico das contagens numa janela de m passos (fórmula da PLANO §18)."""
    s2 = math.log1p(cv**2)
    rho = math.exp(-step_min / tau_min) if tau_min > 0 else 0.0
    acc = sum((m - abs(j)) * (math.exp(s2 * rho ** abs(j)) - 1) for j in range(-(m - 1), m))
    return 1 + mean_per_step * acc / m


def fit_cox(
    mean_per_step: float, vmr_1: float, vmr_m: float, m: int, step_min: float = 1.0
) -> tuple[float, float]:
    """(cv, τ em min) que reproduzem o VMR de 1 passo e o de m passos. Fórmula da PLANO §18."""
    from scipy.optimize import brentq

    cv = math.sqrt((vmr_1 - 1) / mean_per_step)  # 1 passo: VMR = 1 + μ (e^{σ²} − 1) = 1 + μ · cv²
    if vmr_m <= cox_vmr(mean_per_step, cv, 0.0, step_min, m) + 1e-12:
        return cv, 0.0
    tau = brentq(lambda t: cox_vmr(mean_per_step, cv, t, step_min, m) - vmr_m, 1e-6, 1e4)
    return cv, float(tau)


def generate_requests(cfg: SimConfig, network: GridNetwork, rng: np.random.Generator) -> list[Request]:
    """Gera todos os pedidos do horizonte antes da simulação.

    Usa thinning (Lewis-Shedler): amostra na taxa máxima e aceita cada chegada
    com probabilidade taxa(t) / taxa_max. Gerar antes permite usar a mesma
    demanda para todas as políticas (números aleatórios comuns).
    """
    lam_max = cfg.demand_per_hour * max(cfg.demand_profile) / 60.0
    mult = cox_multiplier(cfg)
    if mult is not None:
        lam_max *= float(mult.max())  # o thinning precisa de um teto para a taxa efetiva
    origin_w = network.center_weights()
    requests: list[Request] = []
    t = 0.0
    while True:
        t += rng.exponential(1.0 / lam_max)
        if t >= cfg.horizon_min:
            break
        rate = rate_per_min(cfg, t)
        if mult is not None:
            rate *= mult[int(t // cfg.cox_step_min)]
        if rng.random() > rate / lam_max:
            continue
        w = origin_w if cfg.center_path is None else origin_weights(cfg, network, t)
        (origin,) = network.sample(rng, 1, w)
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
