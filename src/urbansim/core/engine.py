"""Motor de eventos discretos em SimPy.

Processos:
- chegada de pedidos (lidos da demanda pré-gerada);
- paciência de cada pedido (desiste se não for atribuído a tempo);
- viagem de cada veículo atribuído (busca -> embarque -> destino);
- decisões da política, no ritmo definido pelo DecisionScheduler (core/scheduler.py);
- monitor que amostra, a cada minuto, veículos ocupados e pedidos pendentes;
- com motoristas agentes (agents/): a zona mediadora, em rodadas, e o reposicionamento de cada
  carro livre que decide mudar de zona. Com o comportamento ``parado`` nada disso é criado.

Tudo o que acontece é gravado no EventLog (core/eventlog.py), de onde saem os KPIs.
Unidades: minutos e km.
"""

from collections import deque
from dataclasses import asdict, dataclass

import numpy as np
import simpy

from urbansim.agents.mediator import DriversConfig, ZoneMediator
from urbansim.config import SimConfig
from urbansim.core.entities import AVAILABLE, Request, RequestStatus, Vehicle, VehicleStatus
from urbansim.core.eventlog import Event, EventLog, Leg, RequestRecord
from urbansim.core.scheduler import DecisionScheduler
from urbansim.policies.dispatch.base import DispatchPolicy, SystemState
from urbansim.world.demand import generate_requests
from urbansim.world.network import Location, make_network

SAMPLE_EVERY_MIN = 1.0
SUPPLY_STREAM = 4647  # corrente própria da lei de oferta (E46); a montagem da borda da TLC usa 4646


@dataclass
class SimulationResult:
    config: SimConfig
    policy: str
    requests: list[Request]
    vehicles: list[Vehicle]
    log: EventLog


@dataclass
class _OpenLeg:
    state: VehicleStatus
    t_start: float
    planned_end: float  # infinito para trechos livres
    route: tuple[Location, ...]
    km: float
    request_id: int | None


class Simulation:
    def __init__(
        self,
        cfg: SimConfig,
        policy: DispatchPolicy,
        requests: list[Request] | None = None,
        drivers: DriversConfig | None = None,
        boundary=None,
    ) -> None:
        self.cfg = cfg
        self.policy = policy
        self.env = simpy.Environment()
        self.network = make_network(cfg)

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
        self.vehicles = [Vehicle(id=i, location=loc) for i, loc in enumerate(starts)]
        # Modo de teste M/M/c: duração de serviço por pedido, sorteada antes, independente da frota.
        self.service_min: dict[int, float] = {}
        if cfg.service_mean_min is not None:
            draws = np.random.default_rng(service_ss).exponential(cfg.service_mean_min, len(self.requests))
            self.service_min = {r.id: float(d) for r, d in zip(self.requests, draws, strict=True)}

        self.pending: dict[int, Request] = {}
        self._legs: list[Leg] = []
        self._events: list[Event] = []
        self._samples: list[tuple[float, int, int]] = []
        self._open: dict[int, _OpenLeg] = {}
        self.scheduler = DecisionScheduler(
            self.env,
            policy.timing,
            self._dispatch,
            interval=policy.batch_interval,
            first_at=policy.first_decision_at,
        )
        for v in self.vehicles:
            self._start_leg(v, VehicleStatus.IDLE, float("inf"), (v.location,), 0.0, None)
        self.drivers = drivers
        behavior = drivers.make_behavior() if drivers is not None else None
        self.mediator = (
            ZoneMediator(self, drivers, behavior) if behavior is not None and behavior.active else None
        )
        self._repo_steps: dict[int, int] = {}  # passos já começados no reposicionamento de cada carro
        # Região aberta (E45d): nascimentos e saídas pela borda. Desligado: frota fixa, nada novo no log.
        self.boundary = boundary
        self._exits = boundary.exit_requests if boundary is not None else frozenset()
        self._boundary_log: dict | None = None if boundary is None else {"births": [], "exits": []}
        # Lei de oferta (E46): corrente aleatória própria, para não mexer nos sorteios de quem não a usa.
        self.supply = None if boundary is None else boundary.supply
        if self.supply is not None:
            self._supply_rng = np.random.default_rng(
                np.random.SeedSequence(cfg.seed, spawn_key=(SUPPLY_STREAM,))
            )
            self._recent_waits: deque = deque()  # (t do embarque, espera)
            self._recent_origins: deque = deque()  # (t do pedido, origem)
            self._w_bar = self.supply.w_ref_min
            self._boundary_log["supply"] = {"law": self.supply.as_dict(), "w_bar": []}
        # Paradas (E45b): embarque sorteado por local; desembarque fixo. Desligado: nenhum trecho novo.
        self.boarding = None
        if getattr(cfg, "boarding_model", None) is not None:
            from urbansim.world.stops import BoardingModel

            if cfg.boarding_period is None:
                raise ValueError("o modelo de embarque precisa de um período")
            self.boarding = BoardingModel(cfg.boarding_model, cfg.boarding_period, self.network, cfg.seed)
        self.alighting_min = float(getattr(cfg, "alighting_min", 0.0) or 0.0)
        self.accept_delay_min = float(getattr(cfg, "accept_delay_min", 0.0) or 0.0)
        # D2: limite de busca de cada motorista, sorteado em ordem de id (a frota N+1 é a frota N mais um).
        self._forbidden: set[tuple[int, int]] = set()
        self._reject_limit = None
        if drivers is not None and drivers.reject_pickup_min is not None:
            from urbansim.agents.mediator import REJECT_STREAM

            lo, hi = drivers.reject_pickup_min
            rng = np.random.default_rng(np.random.SeedSequence(cfg.seed, spawn_key=(REJECT_STREAM,)))
            self._reject_limit = [float(rng.uniform(lo, hi)) for _ in range(cfg.n_vehicles)]
            self._reject_draw = lambda: float(
                rng.uniform(lo, hi)
            )  # nascidos na borda, na ordem de nascimento

    # --- trechos ---------------------------------------------------------------

    def _start_leg(self, v, state, duration, route, km, request_id) -> None:
        v.status = state
        now = self.env.now
        self._open[v.id] = _OpenLeg(state, now, now + duration, route, km, request_id)

    def _close_leg(self, v: Vehicle, truncate: bool = False) -> None:
        leg = self._open.pop(v.id)
        t_end = self.env.now
        if t_end <= leg.t_start:
            return  # trecho de duração zero (modo de teste): não entra na linha do tempo
        km = leg.km
        if truncate and t_end < leg.planned_end:
            km = leg.km * (t_end - leg.t_start) / (leg.planned_end - leg.t_start) if leg.km else 0.0
        self._legs.append(
            Leg(
                vehicle_id=v.id,
                state=leg.state.value,
                t_start=leg.t_start,
                t_end=t_end,
                route=leg.route,
                km=km,
                request_id=leg.request_id,
                truncated=truncate and t_end < leg.planned_end,
            )
        )

    def _event(self, kind: str, r: Request, v: Vehicle | None = None, n_idle: int | None = None) -> None:
        self._events.append(Event(self.env.now, kind, r.id, None if v is None else v.id, n_idle))

    # --- processos -------------------------------------------------------------

    def _arrivals(self):
        for r in self.requests:
            yield self.env.timeout(r.requested_at - self.env.now)
            self.pending[r.id] = r
            self._event("request_created", r)
            if self.mediator is not None:
                self.mediator.on_request(r.origin)
            if self.supply is not None:
                self._recent_origins.append((self.env.now, r.origin))
            if r.patience is not None:
                self.env.process(self._patience(r))
            self.scheduler.notify()

    def _patience(self, r: Request):
        yield self.env.timeout(r.patience)
        if r.status is RequestStatus.PENDING:
            r.status, r.abandoned_at = RequestStatus.ABANDONED, self.env.now
            self.pending.pop(r.id, None)
            self._event("abandoned", r)

    def _monitor(self):
        while True:
            # Ocupado = buscando ou com passageiro (um carro chamado durante o reposicionamento já conta).
            busy = sum(
                v.status not in AVAILABLE and v.status is not VehicleStatus.EXITED for v in self.vehicles
            )
            self._samples.append((self.env.now, busy, len(self.pending)))
            yield self.env.timeout(SAMPLE_EVERY_MIN)

    def _trip(self, v: Vehicle, r: Request):
        net = self.network
        test_mode = r.id in self.service_min
        # Atraso de aceite (E45c): o carro só começa a andar em t_ready; terminar a quadra corre junto.
        t_ready = self.env.now + (0.0 if test_mode else self.accept_delay_min)

        repositioned = v.free_at is not None
        if repositioned:
            # Chamado durante o reposicionamento: termina a quadra antes de ir buscar.
            if v.free_at > self.env.now:
                yield self.env.timeout(v.free_at - self.env.now)
            v.free_at = v.reposition_target = None
            self._close_reposition(v)
        v.reposition_target = None
        if t_ready > self.env.now:
            if not repositioned:
                self._close_leg(v)
            self._start_leg(v, VehicleStatus.ACCEPTING, t_ready - self.env.now, (v.location,), 0.0, r.id)
            yield self.env.timeout(t_ready - self.env.now)
            self._close_leg(v)
            repositioned = True  # o trecho anterior já foi fechado

        to_pickup = 0.0 if test_mode else net.travel_time(v.location, r.origin)
        pickup_route = (v.location,) if test_mode else net.route(v.location, r.origin)
        pickup_km = 0.0 if test_mode else net.distance_km(v.location, r.origin)
        if not repositioned:
            self._close_leg(v)
        self._start_leg(v, VehicleStatus.TO_PICKUP, to_pickup, pickup_route, pickup_km, r.id)
        yield self.env.timeout(to_pickup)

        v.location = r.origin
        r.status, r.pickup_at = RequestStatus.ONBOARD, self.env.now
        self._event("pickup", r, v)
        if self.supply is not None:
            self._recent_waits.append((self.env.now, self.env.now - r.requested_at))
        if self.boarding is not None and not test_mode:
            dwell = self.boarding.draw(r.origin)
            if dwell > 0:
                self._close_leg(v)
                self._start_leg(v, VehicleStatus.BOARDING, dwell, (r.origin,), 0.0, r.id)
                yield self.env.timeout(dwell)
        # Com atrito aprendido (E45a), o tempo fixo por viagem do 3f entra só aqui, no trecho com passageiro.
        ride = (
            self.service_min[r.id]
            if test_mode
            else net.travel_time(r.origin, r.destination)
            + (0.0 if r.id in self._exits else getattr(net, "ride_overhead_min", 0.0))
        )
        ride_route = (r.origin,) if test_mode else net.route(r.origin, r.destination)
        ride_km = 0.0 if test_mode else net.distance_km(r.origin, r.destination)
        self._close_leg(v)
        self._start_leg(v, VehicleStatus.OCCUPIED, ride, ride_route, ride_km, r.id)
        yield self.env.timeout(ride)

        v.location = r.destination
        v.trips += 1
        r.status, r.dropoff_at = RequestStatus.COMPLETED, self.env.now
        self._event("dropoff", r, v)
        if r.id in self._exits:
            # Chegou ao portão com o passageiro: sai da região. O resto da corrida é lá fora.
            self._close_leg(v)
            v.status = VehicleStatus.EXITED
            self._boundary_log["exits"].append([self.env.now, v.id, r.destination, r.id])
            return
        if self.alighting_min > 0 and not test_mode:
            self._close_leg(v)
            self._start_leg(v, VehicleStatus.ALIGHTING, self.alighting_min, (r.destination,), 0.0, r.id)
            yield self.env.timeout(self.alighting_min)
        self._close_leg(v)
        self._start_leg(v, VehicleStatus.IDLE, float("inf"), (v.location,), 0.0, None)
        if self.mediator is not None:
            self.mediator.flag(v)

        self.scheduler.notify()

    # --- borda (E45d) ------------------------------------------------------------

    def _births(self):
        for b in self.boundary.births:
            if b.t >= self.cfg.horizon_min:
                return
            yield self.env.timeout(b.t - self.env.now)
            self._new_vehicle(b.node, b.kind)

    def _new_vehicle(self, node, kind: str) -> Vehicle:
        v = Vehicle(id=len(self.vehicles), location=node)
        self.vehicles.append(v)
        if self._reject_limit is not None:
            self._reject_limit.append(self._reject_draw())
        self._start_leg(v, VehicleStatus.IDLE, float("inf"), (v.location,), 0.0, None)
        self._boundary_log["births"].append([self.env.now, v.id, node, kind])
        if self.mediator is not None:
            self.mediator.flag(v)
        self.scheduler.notify()
        return v

    # --- lei de oferta (E46) -------------------------------------------------------

    def _update_w_bar(self) -> None:
        # Média dos embarques dos últimos τ_w minutos; sem embarque na janela, fica o último valor.
        cut = self.env.now - self.supply.tau_w_min
        while self._recent_waits and self._recent_waits[0][0] < cut:
            self._recent_waits.popleft()
        if self._recent_waits:
            self._w_bar = float(np.mean([w for _, w in self._recent_waits]))

    def _logon_node(self):
        cut = self.env.now - self.supply.origin_window_min
        while self._recent_origins and self._recent_origins[0][0] < cut:
            self._recent_origins.popleft()
        if not self._recent_origins:
            return self.network.sample(self._supply_rng, 1)[0]
        return self._recent_origins[int(self._supply_rng.integers(len(self._recent_origins)))][1]

    def _supply_on(self):
        law = self.supply
        while True:
            self._update_w_bar()
            self._boundary_log["supply"]["w_bar"].append([self.env.now, self._w_bar])
            for _ in range(int(self._supply_rng.poisson(law.rate(self._w_bar) * law.step_min))):
                self._new_vehicle(self._logon_node(), "logon")
            yield self.env.timeout(law.step_min)

    def _supply_off(self):
        # A cada passo, todo carro livre parado há mais de θ desliga com probabilidade 1 − e^(−μ·passo).
        law = self.supply
        p = 1.0 - float(np.exp(-law.logoff_hazard_per_min * law.step_min))
        while True:
            yield self.env.timeout(law.step_min)
            now = self.env.now
            for v in self.vehicles:
                if v.status is not VehicleStatus.IDLE:
                    continue
                leg = self._open.get(v.id)
                if leg is None or now - leg.t_start < law.idle_theta_min:
                    continue
                if self._supply_rng.random() < p:
                    self._close_leg(v)
                    v.status = VehicleStatus.EXITED
                    self._boundary_log["exits"].append([now, v.id, v.location, None])

    # --- reposicionamento (agents/) ----------------------------------------------

    def start_reposition(self, v: Vehicle, target) -> None:
        """Chamado pela zona mediadora: o carro livre vai, por conta própria, até ``target``."""
        if v.status is not VehicleStatus.IDLE:
            raise ValueError(f"veículo {v.id} não está livre para reposicionar")
        route = self.network.route(v.location, target)
        if len(route) == 1:
            return
        self._close_leg(v)
        net = self.network
        self._start_leg(
            v, VehicleStatus.REPOSITIONING, net.route_time(route), route, net.route_km(route), None
        )
        v.reposition_target = target
        self._repo_steps[v.id] = 0
        self.env.process(self._reposition(v, route))

    def _reposition(self, v: Vehicle, route):
        # Os tempos dos passos vêm da rota inteira: com atrito aprendido, um passo depende do anterior.
        for node, dt in zip(route[1:], self.network.step_times(route), strict=True):
            if v.status is not VehicleStatus.REPOSITIONING:
                return  # chamado pelo despachante: o processo da viagem fecha o trecho
            v.location, v.free_at = node, self.env.now + dt
            self._repo_steps[v.id] += 1
            yield self.env.timeout(dt)
        if v.status is not VehicleStatus.REPOSITIONING:
            return
        v.free_at = v.reposition_target = None
        self._close_leg(v)
        self._start_leg(v, VehicleStatus.IDLE, float("inf"), (v.location,), 0.0, None)
        self.mediator.flag(v)

    def _close_reposition(self, v: Vehicle) -> None:
        """Fecha o reposicionamento no nó em que o carro está agora (rota cortada nas quadras feitas)."""
        leg = self._open.pop(v.id)
        steps = self._repo_steps.pop(v.id, 0)
        if steps == 0:
            return
        done = leg.route[: steps + 1]
        self._legs.append(
            Leg(
                vehicle_id=v.id,
                state=leg.state.value,
                t_start=leg.t_start,
                t_end=self.env.now,
                route=done,
                km=self.network.route_km(done),
                request_id=None,
            )
        )

    # --- decisão ---------------------------------------------------------------

    def _dispatch(self) -> float | None:
        # Com D2, o despachante tenta de novo na mesma decisão, sem os pares recusados, até ninguém recusar.
        # Termina: cada volta com recusa proíbe ao menos um par novo, e os pares são finitos.
        if not self.pending:
            return None  # nada a despachar: não monta a lista de livres (E35, mesma decisão)
        while True:
            idle = [v for v in self.vehicles if v.status in AVAILABLE]
            state = SystemState(
                self.env.now, list(self.pending.values()), idle, self.network, frozenset(self._forbidden)
            )
            pairs, next_at = self.policy.decide(state)
            used_v: set[int] = set()
            n_idle = len(idle)
            rejected = False
            for v, r in pairs:
                if (
                    v.id in used_v
                    or r.id not in self.pending
                    or v.status not in AVAILABLE
                    or (v.id, r.id) in self._forbidden
                ):
                    raise ValueError(
                        f"{self.policy.name}: atribuição inválida (veículo {v.id}, pedido {r.id})"
                    )
                used_v.add(v.id)
                if self._reject_limit is not None:
                    pickup = self.network.travel_time(v.location, r.origin)
                    if pickup > self._reject_limit[v.id]:
                        self._forbidden.add((v.id, r.id))
                        self._event("rejected", r, v, n_idle)
                        rejected = True
                        continue
                del self.pending[r.id]
                r.status, r.assigned_at, r.vehicle_id = RequestStatus.ASSIGNED, self.env.now, v.id
                v.status = VehicleStatus.TO_PICKUP  # reservado já; o trecho abre quando o processo começa
                self._event("assigned", r, v, n_idle)
                self.env.process(self._trip(v, r))
            if not rejected:
                return next_at

    # --- execução --------------------------------------------------------------

    def run(self) -> SimulationResult:
        self.env.process(self._arrivals())
        self.scheduler.start()
        self.env.process(self._monitor())
        if self.mediator is not None:
            self.env.process(self.mediator.process())
        if self.boundary is not None:
            self.env.process(self._births())
        if self.supply is not None:
            self.env.process(self._supply_on())
            self.env.process(self._supply_off())
        self.env.run(until=self.cfg.horizon_min)
        for v in self.vehicles:
            if v.id in self._open:
                self._close_leg(v, truncate=True)
        log = EventLog(
            horizon=self.cfg.horizon_min,
            n_vehicles=len(self.vehicles) if self.boundary is None else self.cfg.n_vehicles,  # frota inicial
            policy=self.policy.name,
            config=_config_dict(self.cfg),
            legs=sorted(self._legs, key=lambda x: (x.vehicle_id, x.t_start)),
            requests=[_record(r) for r in self.requests],
            events=self._events,
            samples=self._samples,
            agents=None
            if self.mediator is None
            else {**self.drivers.as_dict(), "zones": self.mediator.zones.as_dict()},
            decisions=None if self.mediator is None else self.mediator.decisions,
            boundary=self._boundary_log,
        )
        return SimulationResult(self.cfg, self.policy.name, self.requests, self.vehicles, log)


def _config_dict(cfg: SimConfig) -> dict:
    """Configuração gravada no log. Campos novos com valor padrão None ficam de fora, para que os logs de
    referência (test_golden) não mudem quando o campo não é usado."""
    d = asdict(cfg)
    if d.get("center_path") is None:
        d.pop("center_path", None)
    if not d.get("cox_cv"):
        for k in ("cox_cv", "cox_tau_min", "cox_step_min"):
            d.pop(k, None)
    if d.get("road_version") is None:
        for k in ("road_place", "road_version", "road_speed_factor"):
            d.pop(k, None)
    if d.get("road_friction") is None:
        for k in ("road_friction", "road_friction_period"):
            d.pop(k, None)
    if d.get("boarding_model") is None:
        for k in ("boarding_model", "boarding_period"):
            d.pop(k, None)
    if not d.get("alighting_min"):
        d.pop("alighting_min", None)
    if not d.get("accept_delay_min"):
        d.pop("accept_delay_min", None)
    return d


def _record(r: Request) -> RequestRecord:
    return RequestRecord(
        request_id=r.id,
        t_request=r.requested_at,
        origin=r.origin,
        destination=r.destination,
        outcome=r.status.value,
        vehicle_id=r.vehicle_id,
        t_assigned=r.assigned_at,
        t_pickup=r.pickup_at,
        t_dropoff=r.dropoff_at,
        t_abandon=r.abandoned_at,
    )
