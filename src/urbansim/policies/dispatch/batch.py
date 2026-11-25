from collections.abc import Sequence

import numpy as np
from scipy.optimize import linear_sum_assignment

from urbansim.core.entities import Request, Vehicle
from urbansim.policies.dispatch.base import Assignment, DispatchPolicy
from urbansim.world.network.grid import GridNetwork

FORBIDDEN_COST = 1e6  # par já recusado: o húngaro só o usa se não houver outro jeito, e aí ele é descartado


class BatchHungarianPolicy(DispatchPolicy):
    """Acumula pedidos por batch_interval minutos e resolve a atribuição ótima
    (menor soma de tempos de busca) com o algoritmo húngaro."""

    name = "batch"

    def __init__(self, batch_interval: float = 1.0, max_pickup_min: float | None = None) -> None:
        self.batch_interval = batch_interval
        self.max_pickup_min = max_pickup_min

    def assign(
        self,
        now: float,
        requests: Sequence[Request],
        vehicles: Sequence[Vehicle],
        network: GridNetwork,
        forbidden: frozenset[tuple[int, int]] = frozenset(),
    ) -> list[Assignment]:
        if not requests or not vehicles:
            return []
        cost = np.array([[network.travel_time(v.location, r.origin) for r in requests] for v in vehicles])
        blocked = np.zeros_like(cost, dtype=bool)
        if forbidden:
            for i, v in enumerate(vehicles):
                for j, r in enumerate(requests):
                    blocked[i, j] = (v.id, r.id) in forbidden
            cost = np.where(blocked, FORBIDDEN_COST, cost)
        rows, cols = linear_sum_assignment(cost)
        return [
            (vehicles[i], requests[j])
            for i, j in zip(rows, cols, strict=True)
            if not blocked[i, j] and (self.max_pickup_min is None or cost[i, j] <= self.max_pickup_min)
        ]
