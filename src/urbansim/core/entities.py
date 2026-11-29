"""Entidades da simulação: pedidos (passageiros) e veículos."""

from dataclasses import dataclass
from enum import Enum

from urbansim.world.network.grid import Location


class RequestStatus(Enum):
    PENDING = "pending"
    ASSIGNED = "assigned"
    ONBOARD = "onboard"
    COMPLETED = "completed"
    ABANDONED = "abandoned"


class VehicleStatus(Enum):
    IDLE = "idle"
    TO_PICKUP = "to_pickup"
    OCCUPIED = "occupied"
    REPOSITIONING = "repositioning"  # livre, indo por conta própria para outra zona (agents/)
    ACCEPTING = "accepting"  # reservado, parado, antes de começar a busca (E45c)
    BOARDING = "boarding"  # parado no ponto de embarque, depois da chegada (E45b)
    ALIGHTING = "alighting"  # parado no destino, depois do fim da corrida (E45b)
    EXITED = "exited"  # saiu da região por um portão (E45d): não volta, não conta na frota presente


# Veículos que o despachante pode chamar.
AVAILABLE = (VehicleStatus.IDLE, VehicleStatus.REPOSITIONING)


@dataclass
class Request:
    id: int
    requested_at: float
    origin: Location
    destination: Location
    patience: float | None  # min; None = nunca desiste
    status: RequestStatus = RequestStatus.PENDING
    assigned_at: float | None = None
    pickup_at: float | None = None
    dropoff_at: float | None = None
    abandoned_at: float | None = None
    vehicle_id: int | None = None

    @property
    def wait_time(self) -> float | None:
        """Tempo entre o pedido e o embarque."""
        if self.pickup_at is None:
            return None
        return self.pickup_at - self.requested_at


@dataclass
class Vehicle:
    id: int
    location: Location
    status: VehicleStatus = VehicleStatus.IDLE
    trips: int = 0  # km e tempo ocupado ficam no EventLog, não aqui
    # Durante o reposicionamento, ``location`` é o próximo nó da rota e ``free_at`` o instante em que
    # o carro chega nele: chamado no meio da quadra, ele termina a quadra e só então vai buscar.
    free_at: float | None = None
    reposition_target: tuple[int, int] | None = None
