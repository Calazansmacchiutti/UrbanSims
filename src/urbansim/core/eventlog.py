"""EventLog: fonte única dos KPIs e do replay (M0.3).

Três tabelas:
- ``legs``: linha do tempo de cada veículo, em trechos contíguos de 0 ao horizonte.
  Cada trecho traz estado, início, fim, rota (sequência de nós) e km. O replay interpola
  a posição ao longo da rota; os KPIs de frota saem daqui.
- ``requests``: o destino final de cada pedido, com todos os instantes.
- ``events``: o fluxo de eventos na ordem em que ocorreram (chegada, atribuição, embarque,
  desembarque, desistência), usado pela verificação (Lei de Little) e por depuração.

Também guarda ``samples``: uma amostra por minuto de (t, veículos ocupados, pedidos pendentes),
série usada pelo MSER-5 e como verificação cruzada da utilização.

Unidades: minutos e km.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from urbansim.world.network import Location

IDLE, TO_PICKUP, OCCUPIED, REPOSITIONING = "idle", "to_pickup", "occupied", "repositioning"


@dataclass(frozen=True)
class Leg:
    vehicle_id: int
    state: str
    t_start: float
    t_end: float
    route: tuple[Location, ...]
    km: float
    request_id: int | None = None
    truncated: bool = False  # interrompido pelo horizonte; km proporcional ao tempo decorrido

    @property
    def duration(self) -> float:
        return self.t_end - self.t_start


@dataclass(frozen=True)
class RequestRecord:
    request_id: int
    t_request: float
    origin: Location
    destination: Location
    outcome: str  # completed, abandoned, onboard, assigned, pending (os três últimos: em curso no horizonte)
    vehicle_id: int | None = None
    t_assigned: float | None = None
    t_pickup: float | None = None
    t_dropoff: float | None = None
    t_abandon: float | None = None

    @property
    def wait(self) -> float | None:
        return None if self.t_pickup is None else self.t_pickup - self.t_request


@dataclass(frozen=True)
class Event:
    t: float
    kind: str  # request_created, assigned, pickup, dropoff, abandoned
    request_id: int
    vehicle_id: int | None = None
    n_idle: int | None = None  # veículos livres no momento da decisão (só em 'assigned')


@dataclass(frozen=True)
class Decision:
    """Decisão de um motorista livre (agents/), com o que ele observou."""

    t: float
    vehicle_id: int
    action: str  # stay ou goto
    at: Location
    target: Location | None
    zone_from: int
    zone_to: int
    demand_from: float  # pedidos por minuto observados na zona de origem
    demand_to: float
    supply_from: int | None = None  # carros livres vistos (None = o comportamento não vê a oferta)
    supply_to: int | None = None
    reason: str = ""


@dataclass
class EventLog:
    horizon: float
    n_vehicles: int
    policy: str
    config: dict
    legs: list[Leg] = field(default_factory=list)
    requests: list[RequestRecord] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    samples: list[tuple[float, int, int]] = field(default_factory=list)
    # Só com motoristas agentes (agents/). Sem eles ficam None e não entram no JSON: o log e o
    # hash continuam idênticos aos de antes da E11.
    agents: dict | None = None
    decisions: list[Decision] | None = None
    # Só com a região aberta (E45d): nascimentos [t, veículo, nó, tipo] e saídas [t, veículo, portão, pedido].
    boundary: dict | None = None

    # --- consultas -----------------------------------------------------------

    def legs_of(self, vehicle_id: int) -> list[Leg]:
        return [leg for leg in self.legs if leg.vehicle_id == vehicle_id]

    def present(self, t: float) -> int:
        """Carros dentro da região no instante t (frota fixa: sempre n_vehicles)."""
        if self.boundary is None:
            return self.n_vehicles
        born = sum(b[0] <= t for b in self.boundary["births"])
        out = sum(e[0] <= t for e in self.boundary["exits"])
        return self.n_vehicles + born - out

    # --- serialização --------------------------------------------------------

    def to_dict(self) -> dict:
        return (
            {
                "horizon": self.horizon,
                "n_vehicles": self.n_vehicles,
                "policy": self.policy,
                "config": self.config,
                "legs": [asdict(x) for x in self.legs],
                "requests": [asdict(x) for x in self.requests],
                "events": [asdict(x) for x in self.events],
                "samples": [list(s) for s in self.samples],
            }
            | (
                {}
                if self.agents is None
                else {"agents": self.agents, "decisions": [asdict(x) for x in self.decisions or []]}
            )
            | ({} if self.boundary is None else {"boundary": self.boundary})
        )

    @classmethod
    def from_dict(cls, d: dict) -> EventLog:
        def loc(x):
            return tuple(x)

        legs = [Leg(**{**x, "route": tuple(loc(n) for n in x["route"])}) for x in d["legs"]]
        reqs = [
            RequestRecord(**{**x, "origin": loc(x["origin"]), "destination": loc(x["destination"])})
            for x in d["requests"]
        ]
        return cls(
            horizon=d["horizon"],
            n_vehicles=d["n_vehicles"],
            policy=d["policy"],
            config=d["config"],
            legs=legs,
            requests=reqs,
            events=[Event(**x) for x in d["events"]],
            samples=[tuple(s) for s in d["samples"]],
            agents=d.get("agents"),
            decisions=None
            if "decisions" not in d
            else [
                Decision(
                    **{**x, "at": loc(x["at"]), "target": None if x["target"] is None else loc(x["target"])}
                )
                for x in d["decisions"]
            ],
            boundary=d.get("boundary"),
        )

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json(), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: str | Path) -> EventLog:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def digest(self) -> str:
        """Impressão digital do log: muda se qualquer trecho, pedido ou evento mudar."""
        return hashlib.sha256(self.to_json().encode()).hexdigest()
