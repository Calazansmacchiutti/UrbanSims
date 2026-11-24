from collections.abc import Sequence

from urbansim.core.entities import Request, Vehicle
from urbansim.policies.dispatch.base import Assignment, DispatchPolicy
from urbansim.world.network.grid import GridNetwork


class NearestVehiclePolicy(DispatchPolicy):
    """Guloso: em ordem de chegada, cada pedido leva o veículo ocioso mais próximo."""

    name = "nearest"
    batch_interval = None

    def assign(
        self,
        now: float,
        requests: Sequence[Request],
        vehicles: Sequence[Vehicle],
        network: GridNetwork,
    ) -> list[Assignment]:
        free = list(vehicles)
        pairs: list[Assignment] = []
        for r in sorted(requests, key=lambda r: r.requested_at):
            if not free:
                break
            v = min(free, key=lambda v: network.travel_time(v.location, r.origin))
            free.remove(v)
            pairs.append((v, r))
        return pairs
