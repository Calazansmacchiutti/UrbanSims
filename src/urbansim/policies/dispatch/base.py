"""Interface das políticas de despacho: a peça trocável da plataforma."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from urbansim.core.entities import Request, Vehicle
from urbansim.world.network.grid import GridNetwork

Assignment = tuple[Vehicle, Request]


class DispatchPolicy(ABC):
    name: str = "base"
    # None = decide a cada evento (chegada de pedido, veículo livre).
    # Número = decide em lote a cada N minutos.
    batch_interval: float | None = None

    @abstractmethod
    def assign(
        self,
        now: float,
        requests: Sequence[Request],
        vehicles: Sequence[Vehicle],
        network: GridNetwork,
    ) -> list[Assignment]:
        """Recebe pedidos pendentes e veículos ociosos; devolve pares (veículo, pedido).

        Cada veículo e cada pedido aparece no máximo uma vez.
        """
