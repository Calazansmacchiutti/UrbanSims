"""KPIs calculados só a partir do EventLog, numa janela de medição.

Pedidos entram se foram feitos dentro da janela [t0, t1); trechos de veículo contam a parte
que cai dentro dela (km proporcional ao tempo). Unidades: minutos e km.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from urbansim.core.eventlog import IDLE, REPOSITIONING, EventLog

Window = tuple[float, float]


@dataclass(frozen=True)
class KPIs:
    n_requests: int
    served_rate: float  # embarcaram / pedidos da janela
    abandon_rate: float  # desistiram / pedidos da janela
    mean_wait_min: float  # pedido -> embarque, só quem embarcou
    p90_wait_min: float
    empty_km_share: float  # km sem passageiro / km rodados na janela
    utilization: float  # tempo buscando ou ocupado / (frota x duração da janela)
    reposition_km_share: float = 0.0  # km reposicionando por conta própria / km rodados (agents/)

    def as_dict(self) -> dict[str, float]:
        return asdict(self)


def compute_kpis(source, window: Window | None = None) -> KPIs:
    """Aceita um EventLog ou um SimulationResult (usa o log dele)."""
    log: EventLog = source if isinstance(source, EventLog) else source.log
    t0, t1 = window if window is not None else (0.0, log.horizon)
    if not 0 <= t0 < t1 <= log.horizon:
        raise ValueError(f"janela inválida {window} para horizonte {log.horizon}")

    reqs = [r for r in log.requests if t0 <= r.t_request < t1]
    n = len(reqs)
    waits = np.array([r.wait for r in reqs if r.wait is not None])
    abandoned = sum(r.outcome == "abandoned" for r in reqs)

    empty = loaded = busy = repos = 0.0
    for leg in log.legs:
        overlap = min(leg.t_end, t1) - max(leg.t_start, t0)
        if overlap <= 0:
            continue
        km = leg.km * overlap / leg.duration
        if leg.state == IDLE:
            continue
        if leg.state == REPOSITIONING:  # livre, rodando sem passageiro: km vazio, mas não ocupado
            empty += km
            repos += km
            continue
        busy += overlap
        if leg.state == "to_pickup":
            empty += km
        else:
            loaded += km
    capacity = log.n_vehicles * (t1 - t0)
    if log.boundary is not None:  # região aberta: o tempo em que cada carro esteve presente na janela
        capacity = sum(max(0.0, min(leg.t_end, t1) - max(leg.t_start, t0)) for leg in log.legs)
    return KPIs(
        n_requests=n,
        served_rate=len(waits) / n if n else 0.0,
        abandon_rate=abandoned / n if n else 0.0,
        mean_wait_min=float(waits.mean()) if len(waits) else float("nan"),
        p90_wait_min=float(np.percentile(waits, 90)) if len(waits) else float("nan"),
        empty_km_share=empty / (empty + loaded) if empty + loaded else 0.0,
        utilization=busy / capacity if capacity else 0.0,
        reposition_km_share=repos / (empty + loaded) if empty + loaded else 0.0,
    )
