"""Interface das políticas de despacho: a peça trocável da plataforma."""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass

from urbansim.core.entities import Request, Vehicle
from urbansim.core.scheduler import DecisionTiming
from urbansim.world.network import GridNetwork

Assignment = tuple[Vehicle, Request]


@dataclass(frozen=True)
class SystemState:
    now: float  # min
    pending: Sequence[Request]
    idle: Sequence[Vehicle]
    network: GridNetwork
    # Pares (veículo, pedido) que o motorista já recusou (D2, PLANO §12.2): o despachante não os repete.
    forbidden: frozenset[tuple[int, int]] = frozenset()


class DispatchPolicy(ABC):
    name: str = "base"
    # None = decide a cada evento (chegada de pedido, veículo livre).
    # Número = decide em lote a cada N minutos.
    batch_interval: float | None = None

    @property
    def timing(self) -> DecisionTiming:
        """Quando a política é chamada. Sobrescreva para SELF_SCHEDULED."""
        return DecisionTiming.ON_EVENT if self.batch_interval is None else DecisionTiming.PERIODIC

    first_decision_at: float = 0.0  # só no modo SELF_SCHEDULED

    def decide(self, state: SystemState) -> tuple[list[Assignment], float | None]:
        """Ações e, no modo SELF_SCHEDULED, o próximo instante de decisão (min)."""
        if not state.pending or not state.idle:
            return [], None
        return (
            self.assign(
                state.now, list(state.pending), list(state.idle), state.network, forbidden=state.forbidden
            ),
            None,
        )

    @abstractmethod
    def assign(
        self,
        now: float,
        requests: Sequence[Request],
        vehicles: Sequence[Vehicle],
        network: GridNetwork,
        forbidden: frozenset[tuple[int, int]] = frozenset(),
    ) -> list[Assignment]:
        """Recebe pedidos pendentes e veículos ociosos; devolve pares (veículo, pedido).

        Cada veículo e cada pedido aparece no máximo uma vez; nenhum par de ``forbidden`` (veículo, pedido).
        """
