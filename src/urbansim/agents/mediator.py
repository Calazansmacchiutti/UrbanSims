"""Zona mediadora (MULTIAGENTE.md §2): onde os agentes interagem.

A cada ``round_min`` minutos:

1. reúne os motoristas livres que precisam decidir (acabaram de ficar livres, chegaram ao destino
   do reposicionamento, ou estão parados há ``reconsider_min``);
2. sorteia a ordem deles com uma corrente aleatória própria;
3. pede a decisão ao comportamento, um por vez. Cada decisão já enxerga as anteriores da rodada
   (a oferta por zona é atualizada na hora), o que resolve conflitos sem depender da ordem de
   execução do SimPy;
4. grava cada decisão no EventLog, com o que o motorista observou.

A demanda que o motorista vê (``demand_view``, PLANO §8) é calculada uma vez por rodada:

- ``memoria``: pedidos com origem em cada zona nos últimos ``memory_min`` minutos (o "mapa de
  calor" que o app publica);
- ``historico``: o total vem da memória recente, mas a divisão entre zonas vem de todos os pedidos
  vistos desde o início (a plataforma aprende o padrão espacial da cidade);
- ``modelo``: a intensidade verdadeira da demanda (perfil horário × pesos do centro), média dos
  próximos ``horizon_min`` minutos. Previsão perfeita da média, não dos pedidos: um limite otimista.

- ``recente``: como o ``historico``, mas a divisão entre zonas é uma média móvel exponencial: cada
  pedido pesa exp(−Δt / ``recency_tau_min``). Esquece onde a demanda estava (PLANO §12.1).

Controles negativos do ``historico`` (PLANO §10.3):

- ``uniforme``: o total recente dividido igualmente entre as zonas (nenhum padrão espacial);
- ``embaralhado``: as frações do ``historico`` com as zonas permutadas por uma permutação fixa por
  réplica (o padrão existe, mas no lugar errado).

Unidades: minutos.
"""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, field

import numpy as np

from urbansim.agents.behavior import Action, DriverBehavior, GoTo, Observation, ZoneView
from urbansim.core.entities import VehicleStatus
from urbansim.core.eventlog import Decision
from urbansim.world.demand import origin_weights, rate_per_min

# Correntes aleatórias derivadas da semente do cenário. As três primeiras (demanda, frota,
# serviço) são as do motor; estas vêm depois e não mexem nelas.
ORDER_STREAM = 3
DRIVER_STREAM = 4
SHUFFLE_STREAM = 5  # permutação do controle embaralhado
REJECT_STREAM = 6  # limites de busca de cada motorista (D2)

DEMAND_VIEWS = ("memoria", "historico", "modelo", "uniforme", "embaralhado", "recente")


@dataclass(frozen=True)
class PlatformConfig:
    """Componentes da plataforma v2 (PLANO §8). Os padrões reproduzem a plataforma da E15."""

    count_incoming: bool = False  # B: conta os carros que desembarcam em até horizon_min
    target_exponent: float = 1.0  # C: alvo s_z ∝ λ_z^expoente (2/3 minimiza a busca)
    max_travel_min: float | None = None  # D: vaga mais longe que isso não é oferecida


@dataclass(frozen=True)
class DriversConfig:
    behavior: str | DriverBehavior = "parado"
    zone_km: float = 1.5
    memory_min: float = 15.0
    round_min: float = 0.5
    reconsider_min: float = 5.0
    temperature_min: float = 2.0  # logit: escala, em minutos, das diferenças de tempo esperado
    demand_view: str = "memoria"  # memoria | historico | modelo (A, PLANO §8)
    horizon_min: float = 10.0  # horizonte da previsão (modelo) e dos carros que vão chegar (B)
    recency_tau_min: float = (
        15.0  # recente: decaimento da divisão espacial; 15 escolhido no piloto (PLANO §12.1)
    )
    platform: PlatformConfig = field(default_factory=PlatformConfig)
    # D2 (PLANO §12.2): cada motorista recusa a corrida se a busca passar do limite dele, sorteado uma vez,
    # uniforme em [lo, hi] min. None = todos aceitam (o de antes).
    reject_pickup_min: tuple[float, float] | None = None

    def __post_init__(self) -> None:
        if self.reject_pickup_min is not None:
            lo, hi = self.reject_pickup_min
            if not 0 <= lo <= hi:
                raise ValueError("reject_pickup_min precisa de 0 <= lo <= hi")
        if self.demand_view not in DEMAND_VIEWS:
            raise ValueError(
                f"demand_view desconhecida: {self.demand_view}; opções: {', '.join(DEMAND_VIEWS)}"
            )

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
        self.zones = net.zones(cfg.zone_km)
        seed = sim.cfg.seed
        self.order_rng = np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(ORDER_STREAM,)))
        self._driver_rngs: dict[int, np.random.Generator] = {}
        self._recent: deque[tuple[float, int]] = deque()
        self._counts = np.zeros(self.zones.n, dtype=int)
        self._seen = np.zeros(self.zones.n, dtype=int)  # todos os pedidos desde o início (historico)
        self._recent_w = np.zeros(self.zones.n)  # pesos com decaimento exponencial (recente)
        self._recent_t = 0.0
        self._demand = np.zeros(self.zones.n)
        self._node_zone = np.array([self.zones.zone_of(node) for node in net.nodes])
        self._zone_w = self._zone_weights() if cfg.demand_view == "modelo" else None
        self._perm = (
            np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(SHUFFLE_STREAM,))).permutation(
                self.zones.n
            )
            if cfg.demand_view == "embaralhado"
            else None
        )
        self._by_id: dict | None = None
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
        self._seen[z] += 1
        if self.cfg.demand_view == "recente":
            self._decay_to(self.sim.env.now)
            self._recent_w[z] += 1.0

    def _decay_to(self, now: float) -> None:
        """Leva os pesos do ``recente`` até ``now``: o decaimento só depende do tempo, não de quantas vezes é chamado."""
        if now > self._recent_t:
            self._recent_w *= np.exp(-(now - self._recent_t) / self.cfg.recency_tau_min)
            self._recent_t = now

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
        self._demand = self._estimate_demand(now)
        self._supply = self._count_supply()
        order = self.order_rng.permutation(len(due))
        self.behavior.round(self, [due[i] for i in order])

    def _zone_weights(self, t: float | None = None) -> np.ndarray:
        """Fração da demanda que nasce em cada zona em ``t``, pelos pesos do gerador (world/demand.py)."""
        net = self.sim.network
        node_w = net.center_weights() if t is None else origin_weights(self.sim.cfg, net, t)
        w = np.bincount(self._node_zone, weights=node_w, minlength=self.zones.n)
        return w / w.sum()

    def _estimate_demand(self, now: float) -> np.ndarray:
        """Pedidos por minuto em cada zona, segundo a ``demand_view`` (PLANO §8, componente A)."""
        view = self.cfg.demand_view
        if view == "memoria":
            return self._counts / self.cfg.memory_min
        total = self._counts.sum() / self.cfg.memory_min
        n = self.zones.n
        if view == "uniforme":
            return np.full(n, total / n)
        if view in ("historico", "embaralhado"):
            share = (self._seen + 1.0 / n) / (self._seen.sum() + 1.0)  # um pedido a priori, uniforme
            return total * (share if self._perm is None else share[self._perm])
        if view == "recente":
            self._decay_to(now)
            share = (self._recent_w + 1.0 / n) / (self._recent_w.sum() + 1.0)
            return total * share
        h = self.cfg.horizon_min
        steps = np.linspace(now, now + h, 11)
        rate = float(np.mean([rate_per_min(self.sim.cfg, t) for t in steps]))
        if self.sim.cfg.center_path is None:
            return rate * self._zone_w
        return rate * np.mean([self._zone_weights(t) for t in steps], axis=0)

    def incoming(self, horizon: float) -> np.ndarray:
        """Carros que vão desembarcar em até ``horizon`` min, por zona do destino (componente B).

        Só a plataforma usa: ela sabe o destino de cada corrida. Um carro indo buscar conta se a busca
        mais a viagem terminam dentro do horizonte.
        """
        from urbansim.core.entities import VehicleStatus as S

        sim, now = self.sim, self.sim.env.now
        if self._by_id is None:
            self._by_id = {r.id: r for r in sim.requests}
        out = np.zeros(self.zones.n, dtype=int)
        for v in sim.vehicles:
            leg = sim._open.get(v.id)
            if leg is None or leg.state is not v.status:
                continue  # acabou de ser chamado: o trecho de busca ainda não abriu
            if leg.request_id is not None and leg.request_id in sim._exits:
                continue  # vai sair pela borda: não fica livre na região
            if v.status in (S.OCCUPIED, S.ALIGHTING):
                t_free, dest = leg.planned_end, leg.route[-1]
            elif v.status is S.ACCEPTING:
                r = self._by_id[leg.request_id]
                net = sim.network
                t_free = (
                    leg.planned_end
                    + net.travel_time(leg.route[0], r.origin)
                    + net.travel_time(r.origin, r.destination)
                )
                dest = r.destination
            elif v.status in (S.TO_PICKUP, S.BOARDING):
                r = self._by_id[leg.request_id]
                t_free = leg.planned_end + sim.network.travel_time(r.origin, r.destination)
                dest = r.destination
            else:
                continue
            if t_free - now <= horizon:
                out[self.zones.zone_of(dest)] += 1
        return out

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
        """A demanda vista nesta rodada (``demand_view``), em pedidos por minuto por zona."""
        return self._demand.copy()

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
        demand = self._demand.tolist()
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
        demand = self._demand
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
