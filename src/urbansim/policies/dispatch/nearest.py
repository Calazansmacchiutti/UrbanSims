from collections.abc import Sequence

import numpy as np

from urbansim.core.entities import Request, Vehicle
from urbansim.policies.dispatch.base import Assignment, DispatchPolicy
from urbansim.world.network.grid import GridNetwork


class NearestVehiclePolicy(DispatchPolicy):
    """Guloso: em ordem de chegada, cada pedido leva o veículo ocioso mais próximo.

    ``max_pickup_min`` (E46, PLANO §29.3) é o raio de chamada: um pedido só chama um carro a no máximo esse tempo.
    Sem carro dentro do raio, o pedido fica na fila até a próxima decisão. ``None`` é o guloso sem limite.
    """

    name = "nearest"
    batch_interval = None

    def __init__(self, max_pickup_min: float | None = None) -> None:
        if max_pickup_min is not None and max_pickup_min <= 0:
            raise ValueError("o raio de chamada tem de ser positivo")
        self.max_pickup_min = max_pickup_min

    def assign(
        self,
        now: float,
        requests: Sequence[Request],
        vehicles: Sequence[Vehicle],
        network: GridNetwork,
        forbidden: frozenset[tuple[int, int]] = frozenset(),
    ) -> list[Assignment]:
        # Vetorizado (E35): o tempo de todos os carros até a origem sai de uma conta só. np.argmin devolve o
        # primeiro mínimo, na ordem da lista: o mesmo carro que min() escolheria (mesmo desempate).
        free = list(vehicles)
        if not free:
            return []
        used = np.zeros(len(free), dtype=bool)
        nodes = [v.location for v in free]
        pairs: list[Assignment] = []
        for r in sorted(requests, key=lambda r: r.requested_at):
            if used.all():
                break
            t = network.pair_times(nodes, [r.origin])[:, 0].astype(float)
            t[used] = np.inf
            if forbidden:
                for i, v in enumerate(free):
                    if (v.id, r.id) in forbidden:
                        t[i] = np.inf
            i = int(np.argmin(t))
            if not np.isfinite(t[i]):
                continue
            if self.max_pickup_min is not None and t[i] > self.max_pickup_min:
                continue  # ninguém dentro do raio: o pedido espera
            used[i] = True
            pairs.append((free[i], r))
        return pairs
