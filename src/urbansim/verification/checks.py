"""Verificações V1, V3 e V5 (V2 e V4 dependem do dimensionamento e entram na E9).

- V1 Erlang C: sem espaço (busca de duração zero, serviço exponencial, ninguém desiste), a frota
  vira uma fila M/M/c e a espera média tem fórmula fechada.
- V3 Lei de Little: L = λW para a fila de pedidos pendentes, com L medido pelo fluxo de eventos
  (média no tempo) e W pelo registro de cada pedido. Os dois caminhos são independentes no código.
- V5 Sementes comuns: os mesmos pedidos para qualquer frota e política; a frota N+1 contém a N.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from urbansim import tolerances as tol
from urbansim.config import SimConfig
from urbansim.core.engine import Simulation
from urbansim.core.eventlog import EventLog
from urbansim.core.kpis import compute_kpis
from urbansim.experiments.replications import Estimate, confidence_interval
from urbansim.policies.dispatch import BatchHungarianPolicy, NearestVehiclePolicy

# --- V1 ------------------------------------------------------------------------


def erlang_c_wait(c: int, arrival_rate: float, service_rate: float) -> float:
    """Espera média na fila M/M/c (Erlang C), na unidade de tempo das taxas."""
    a = arrival_rate / service_rate
    rho = a / c
    if rho >= 1:
        return math.inf
    head = sum(a**k / math.factorial(k) for k in range(c))
    tail = a**c / math.factorial(c) / (1 - rho)
    p_wait = tail / (head + tail)
    return p_wait / (c * service_rate - arrival_rate)


@dataclass(frozen=True)
class V1Result:
    rho: float
    theory_min: float
    simulated: Estimate

    @property
    def passed(self) -> bool:
        return abs(self.simulated.mean - self.theory_min) <= self.simulated.half_width


def v1_erlang_c(
    rho: float,
    c: int = 10,
    mean_service_min: float = 10.0,
    horizon_min: float = 3000.0,
    warmup_min: float = 300.0,
    replicas: int = 20,
) -> V1Result:
    arrival_per_min = rho * c / mean_service_min
    cfg = SimConfig(
        n_vehicles=c,
        horizon_min=horizon_min,
        demand_per_hour=arrival_per_min * 60,
        demand_profile=(1.0,),
        patience_min=None,
        service_mean_min=mean_service_min,
    )
    waits = []
    for seed in range(replicas):
        log = Simulation(SimConfig(**{**cfg.__dict__, "seed": seed}), NearestVehiclePolicy()).run().log
        waits.append(compute_kpis(log, (warmup_min, horizon_min)).mean_wait_min)
    theory = erlang_c_wait(c, arrival_per_min, 1 / mean_service_min)
    return V1Result(rho, theory, confidence_interval(waits))


# --- V3 ------------------------------------------------------------------------


@dataclass(frozen=True)
class V3Result:
    L: float  # pedidos pendentes em média no tempo
    lam: float  # chegadas por minuto
    W: float  # tempo médio pendente (min)

    @property
    def rel_error(self) -> float:
        return abs(self.L - self.lam * self.W) / self.L if self.L else math.inf

    @property
    def passed(self) -> bool:
        return self.rel_error <= tol.LITTLE_REL_ERROR


def little(log: EventLog, window: tuple[float, float]) -> V3Result:
    t0, t1 = window
    # L pelo fluxo de eventos: integra o tamanho da fila pendente no tempo.
    area, q, last = 0.0, 0, 0.0
    for e in log.events:
        if e.kind not in ("request_created", "assigned", "abandoned"):
            continue
        a, b = max(last, t0), min(e.t, t1)
        if b > a:
            area += q * (b - a)
        last = e.t
        q += 1 if e.kind == "request_created" else -1
    if t1 > max(last, t0):
        area += q * (t1 - max(last, t0))
    L = area / (t1 - t0)
    # λ e W pelo registro dos pedidos que chegaram na janela.
    arrived = [r for r in log.requests if t0 <= r.t_request < t1]
    lam = len(arrived) / (t1 - t0)
    left = [
        (
            r.t_assigned
            if r.t_assigned is not None
            else r.t_abandon
            if r.t_abandon is not None
            else log.horizon
        )
        for r in arrived
    ]
    W = sum(end - r.t_request for end, r in zip(left, arrived, strict=True)) / len(arrived)
    return V3Result(L, lam, W)


# --- V5 ------------------------------------------------------------------------


def v5_common_random_numbers(cfg: SimConfig, sizes: tuple[int, ...] = (10, 11, 30)) -> list[str]:
    """Lista de violações (vazia quando passa)."""
    problems = []
    sims = {
        n: Simulation(SimConfig(**{**cfg.__dict__, "n_vehicles": n}), NearestVehiclePolicy()) for n in sizes
    }
    batch = Simulation(SimConfig(**{**cfg.__dict__, "n_vehicles": sizes[0]}), BatchHungarianPolicy())
    ref = [(r.requested_at, r.origin, r.destination) for r in sims[sizes[0]].requests]
    for name, sim in [*((f"N={n}", s) for n, s in sims.items()), ("batch", batch)]:
        if [(r.requested_at, r.origin, r.destination) for r in sim.requests] != ref:
            problems.append(f"pedidos diferentes em {name}")
    ordered = sorted(sizes)
    for small, big in zip(ordered, ordered[1:], strict=False):
        a = [v.location for v in sims[small].vehicles]
        b = [v.location for v in sims[big].vehicles]
        if b[: len(a)] != a:
            problems.append(f"frota {big} não contém a frota {small}")
    return problems
