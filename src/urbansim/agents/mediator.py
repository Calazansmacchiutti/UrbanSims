"""Zona mediadora (MULTIAGENTE.md §2): onde os agentes interagem.

A cada ``round_min`` minutos:

1. reúne os motoristas livres que precisam decidir (acabaram de ficar livres, chegaram ao destino
   do reposicionamento, ou estão parados há ``reconsider_min``);
2. sorteia a ordem deles com uma corrente aleatória própria;
3. pede a decisão ao comportamento, um por vez. Cada decisão já enxerga as anteriores da rodada
   (a oferta por zona é atualizada na hora), o que resolve conflitos sem depender da ordem de
   execução do SimPy;
4. grava cada decisão no EventLog, com o que o motorista observou.

A demanda que o motorista vê é a contagem de pedidos com origem em cada zona nos últimos
``memory_min`` minutos (o "mapa de calor" que o app publica).

Unidades: minutos.
"""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass

import numpy as np

from urbansim.agents.behavior import Action, DriverBehavior, GoTo, Observation, ZoneView
from urbansim.agents.zones import ZoneGrid
from urbansim.core.entities import VehicleStatus
from urbansim.core.eventlog import Decision

# Correntes aleatórias derivadas da semente do cenário. As três primeiras (demanda, frota,
# serviço) são as do motor; estas vêm depois e não mexem nelas.
ORDER_STREAM = 3
DRIVER_STREAM = 4


@dataclass(frozen=True)
class DriversConfig:
    behavior: str | DriverBehavior = "parado"
    zone_km: float = 1.5
    memory_min: float = 15.0
    round_min: float = 0.5
    reconsider_min: float = 5.0
    temperature_min: float = 2.0  # logit: escala, em minutos, das diferenças de tempo esperado

    def make_behavior(self) -> DriverBehavior:
        if isinstance(self.behavior, DriverBehavior):
            return self.behavior
        from urbansim.agents import BEHAVIORS

        try:
            factory = BEHAVIORS[self.behavior]
        except KeyError:
            raise ValueError(f"comportamento desconhecido: {self.behavior}") from None
        return factory(self)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["behavior"] = self.make_behavior().name
        return d


class ZoneMediator:
    def __init__(self, sim, cfg: DriversConfig, behavior: DriverBehavior) -> None:
        self.sim = sim
        self.cfg = cfg
        self.behavior = behavior
        net = sim.network
        self.zones = ZoneGrid(net.size, net.cell_km, cfg.zone_km)
        seed = sim.cfg.seed
        self.order_rng = np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(ORDER_STREAM,)))
        self._driver_rngs: dict[int, np.random.Generator] = {}
        self._recent: deque[tuple[float, int]] = deque()
        self._counts = np.zeros(self.zones.n, dtype=int)
        self._flagged: set[int] = {v.id for v in sim.vehicles}
        self._last: dict[int, float] = {}
        self._idle_since: dict[int, float] = {v.id: 0.0 for v in sim.vehicles}
        self._supply = np.zeros(self.zones.n, dtype=int)
        self.decisions: list[Decision] = []
        self._travel: dict = {}

    # --- avisos do motor ---------------------------------------------------------

    def on_request(self, origin) -> None:
        z = self.zones.zone_of(origin)
        self._recent.append((self.sim.env.now, z))
        self._counts[z] += 1

    def flag(self, v) -> None:
        """O veículo acabou de ficar livre (desembarque ou fim do reposicionamento)."""
        self._flagged.add(v.id)
        self._idle_since[v.id] = self.sim.env.now

    # --- rodadas -----------------------------------------------------------------

    def process(self):
        env = self.sim.env
        while True:
            yield env.timeout(self.cfg.round_min)
            self.round()

    def round(self) -> None:
        now = self.sim.env.now
        while self._recent and self._recent[0][0] < now - self.cfg.memory_min:
            _, z = self._recent.popleft()
            self._counts[z] -= 1
        due = [
            v
            for v in self.sim.vehicles
            if v.status is VehicleStatus.IDLE
            and (v.id in self._flagged or now - self._last.get(v.id, 0.0) >= self.cfg.reconsider_min)
        ]
        if not due:
            return
        self._supply = self._count_supply()
        order = self.order_rng.permutation(len(due))
        self.behavior.round(self, [due[i] for i in order])

    def _count_supply(self) -> np.ndarray:
        supply = np.zeros(self.zones.n, dtype=int)
        for v in self.sim.vehicles:
            if v.status is VehicleStatus.IDLE:
                supply[self.zones.zone_of(v.location)] += 1
            elif v.status is VehicleStatus.REPOSITIONING:
                supply[self.zones.zone_of(v.reposition_target)] += 1
        return supply

    # --- usados pelo comportamento ------------------------------------------------

    def rng_of(self, v) -> np.random.Generator:
        if v.id not in self._driver_rngs:
            ss = np.random.SeedSequence(self.sim.cfg.seed, spawn_key=(DRIVER_STREAM, v.id))
            self._driver_rngs[v.id] = np.random.default_rng(ss)
        return self._driver_rngs[v.id]

    def demand_per_min(self) -> np.ndarray:
        return self._counts / self.cfg.memory_min

    def supply(self) -> np.ndarray:
        """Carros livres por zona (parados nela ou indo para ela), já com as decisões da rodada."""
        return self._supply.copy()

    def _travel_from(self, node) -> list[float]:
        """Deslocamento (min) de um nó até o centro de cada zona, calculado uma vez por nó."""
        row = self._travel.get(node)
        if row is None:
            net = self.sim.network
            row = [net.travel_time(node, c) for c in self.zones.centers]
            row[self.zones.zone_of(node)] = 0.0
            self._travel[node] = row
        return row

    def observe(self, v) -> Observation:
        zones = self.zones
        here = zones.zone_of(v.location)
        demand = (self._counts / self.cfg.memory_min).tolist()
        travel = self._travel_from(v.location)
        if self.behavior.sees_supply:
            supply = self._supply.tolist()
            supply[here] -= 1
        else:
            supply = [None] * zones.n
        views = tuple(map(ZoneView, range(zones.n), zones.centers, demand, supply, travel))
        return Observation(self.sim.env.now, v.id, v.location, here, self._idle_since[v.id], views)

    def apply(self, v, action: Action, obs: Observation | None = None) -> None:
        now = self.sim.env.now
        self._flagged.discard(v.id)
        self._last[v.id] = now
        here = self.zones.zone_of(v.location)
        demand = self.demand_per_min()
        sees = self.behavior.sees_supply
        to = here
        target = None
        if isinstance(action, GoTo) and action.target != v.location:
            to, target = action.zone, action.target
        self.decisions.append(
            Decision(
                t=now,
                vehicle_id=v.id,
                action="goto" if target is not None else "stay",
                at=v.location,
                target=target,
                zone_from=here,
                zone_to=to,
                demand_from=float(demand[here]),
                demand_to=float(demand[to]),
                supply_from=int(self._supply[here]) - 1 if sees else None,
                supply_to=int(self._supply[to]) - (1 if to == here else 0) if sees else None,
                reason=action.reason,
            )
        )
        if target is not None:
            self._supply[here] -= 1
            self._supply[to] += 1
            self.sim.start_reposition(v, target)
