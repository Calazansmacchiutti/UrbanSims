"""KPIs de um resultado de simulação."""

from dataclasses import asdict, dataclass

import numpy as np

from urbansim.core.engine import SimulationResult
from urbansim.core.entities import RequestStatus


@dataclass(frozen=True)
class KPIs:
    n_requests: int
    served_rate: float  # embarcaram / total
    abandon_rate: float  # desistiram / total
    mean_wait_min: float  # pedido -> embarque, só quem embarcou
    p90_wait_min: float
    empty_km_share: float  # km sem passageiro / km totais
    utilization: float  # tempo ocupado ou buscando / (frota x horizonte)

    def as_dict(self) -> dict[str, float]:
        return asdict(self)


def compute_kpis(result: SimulationResult) -> KPIs:
    reqs = result.requests
    n = len(reqs)
    waits = np.array([r.wait_time for r in reqs if r.wait_time is not None])
    abandoned = sum(r.status is RequestStatus.ABANDONED for r in reqs)
    empty = sum(v.empty_km for v in result.vehicles)
    loaded = sum(v.loaded_km for v in result.vehicles)
    busy = sum(v.busy_min for v in result.vehicles)
    capacity = len(result.vehicles) * result.config.horizon_min
    return KPIs(
        n_requests=n,
        served_rate=len(waits) / n if n else 0.0,
        abandon_rate=abandoned / n if n else 0.0,
        mean_wait_min=float(waits.mean()) if len(waits) else float("nan"),
        p90_wait_min=float(np.percentile(waits, 90)) if len(waits) else float("nan"),
        empty_km_share=empty / (empty + loaded) if empty + loaded else 0.0,
        # busy_min só soma viagens concluídas: viagens em curso no fim do horizonte ficam de fora.
        utilization=min(busy / capacity, 1.0) if capacity else 0.0,
    )
