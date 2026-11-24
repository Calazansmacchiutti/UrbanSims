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
