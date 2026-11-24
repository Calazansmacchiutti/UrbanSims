from collections.abc import Sequence

import numpy as np
from scipy.optimize import linear_sum_assignment

from urbansim.core.entities import Request, Vehicle
from urbansim.policies.dispatch.base import Assignment, DispatchPolicy
from urbansim.world.network.grid import GridNetwork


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
    ) -> list[Assignment]:
        if not requests or not vehicles:
            return []
        cost = np.array([[network.travel_time(v.location, r.origin) for r in requests] for v in vehicles])
        rows, cols = linear_sum_assignment(cost)
        return [
            (vehicles[i], requests[j])
            for i, j in zip(rows, cols, strict=True)
            if self.max_pickup_min is None or cost[i, j] <= self.max_pickup_min
        ]
