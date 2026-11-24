"""Motor de eventos discretos em SimPy.

Processos:
- chegada de pedidos (lidos da demanda pré-gerada);
- paciência de cada pedido (desiste se não for atribuído a tempo);
- viagem de cada veículo atribuído (busca -> embarque -> destino);
- laço de despacho em lote, quando a política usa batch_interval.
"""

from dataclasses import dataclass

import numpy as np
import simpy

from urbansim.config import SimConfig
from urbansim.core.entities import Request, RequestStatus, Vehicle, VehicleStatus
from urbansim.policies.dispatch.base import DispatchPolicy
from urbansim.world.demand import generate_requests
from urbansim.world.network.grid import GridNetwork


@dataclass
class SimulationResult:
    config: SimConfig
    policy: str
    requests: list[Request]
    vehicles: list[Vehicle]


class Simulation:
    def __init__(self, cfg: SimConfig, policy: DispatchPolicy, requests: list[Request] | None = None) -> None:
        self.cfg = cfg
        self.policy = policy
        self.env = simpy.Environment()
        self.network = GridNetwork(cfg.grid_size, cfg.cell_km, cfg.speed_kmh)

        # Fluxos aleatórios separados: demanda e frota iniciais dependem só da semente,
        # não da política, então políticas diferentes enfrentam o mesmo cenário.
        demand_ss, fleet_ss, service_ss = np.random.SeedSequence(cfg.seed).spawn(3)
        self.requests = (
            requests
            if requests is not None
            else generate_requests(cfg, self.network, np.random.default_rng(demand_ss))
        )
        # Posições iniciais sorteadas uma a uma: a frota N+1 é a frota N mais um veículo
        # (sementes comuns entre tamanhos de frota, V5).
        fleet_rng = np.random.default_rng(fleet_ss)
        starts = [self.network.sample(fleet_rng, 1)[0] for _ in range(cfg.n_vehicles)]
        # Modo de teste M/M/c: duração de serviço por pedido, sorteada antes, independente da frota.
        self.service_min: dict[int, float] = {}
        if cfg.service_mean_min is not None:
            draws = np.random.default_rng(service_ss).exponential(cfg.service_mean_min, len(self.requests))
            self.service_min = {r.id: float(d) for r, d in zip(self.requests, draws, strict=True)}
        self.vehicles = [Vehicle(id=i, location=loc) for i, loc in enumerate(starts)]
        self.pending: dict[int, Request] = {}

    # --- processos -------------------------------------------------------

    def _arrivals(self):
        for r in self.requests:
            yield self.env.timeout(r.requested_at - self.env.now)
            self.pending[r.id] = r
            if r.patience is not None:
                self.env.process(self._patience(r))
            if self.policy.batch_interval is None:
                self._dispatch()

    def _patience(self, r: Request):
        yield self.env.timeout(r.patience)
        if r.status is RequestStatus.PENDING:
            r.status = RequestStatus.ABANDONED
            self.pending.pop(r.id, None)

    def _batch_loop(self):
        while True:
            yield self.env.timeout(self.policy.batch_interval)
            self._dispatch()

    def _trip(self, v: Vehicle, r: Request):
        net = self.network
        test_mode = r.id in self.service_min
        to_pickup = 0.0 if test_mode else net.travel_time(v.location, r.origin)
        v.empty_km += 0.0 if test_mode else net.distance_km(v.location, r.origin)
        yield self.env.timeout(to_pickup)
        v.location = r.origin
        v.status = VehicleStatus.OCCUPIED
        r.status, r.pickup_at = RequestStatus.ONBOARD, self.env.now

        ride = self.service_min[r.id] if test_mode else net.travel_time(r.origin, r.destination)
        v.loaded_km += 0.0 if test_mode else net.distance_km(r.origin, r.destination)
        yield self.env.timeout(ride)
        v.location = r.destination
        v.status = VehicleStatus.IDLE
        v.busy_min += to_pickup + ride
        v.trips += 1
        r.status, r.dropoff_at = RequestStatus.COMPLETED, self.env.now

        if self.policy.batch_interval is None:
            self._dispatch()

    # --- decisão -----------------------------------------------------------

    def _dispatch(self) -> None:
        idle = [v for v in self.vehicles if v.status is VehicleStatus.IDLE]
        if not self.pending or not idle:
            return
        pairs = self.policy.assign(self.env.now, list(self.pending.values()), idle, self.network)
        used_v: set[int] = set()
        for v, r in pairs:
            if v.id in used_v or r.id not in self.pending or v.status is not VehicleStatus.IDLE:
                raise ValueError(f"{self.policy.name}: atribuição inválida (veículo {v.id}, pedido {r.id})")
            used_v.add(v.id)
            del self.pending[r.id]
            r.status, r.assigned_at, r.vehicle_id = RequestStatus.ASSIGNED, self.env.now, v.id
            v.status = VehicleStatus.TO_PICKUP
            self.env.process(self._trip(v, r))

    def run(self) -> SimulationResult:
        self.env.process(self._arrivals())
        if self.policy.batch_interval is not None:
            self.env.process(self._batch_loop())
        self.env.run(until=self.cfg.horizon_min)
        return SimulationResult(self.cfg, self.policy.name, self.requests, self.vehicles)
