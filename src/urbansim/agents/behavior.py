"""Comportamento do motorista: a peça trocável de cada agente (PLANO §6).

O motorista livre recebe uma ``Observation`` (só o que um motorista real veria: pedidos recentes
por zona e, conforme o comportamento, carros livres por zona) e devolve uma ação: ficar onde está
ou ir para o centro de uma zona.

A zona mediadora (agents/mediator.py) chama ``round`` a cada rodada. A implementação padrão pede a
decisão de cada motorista em sequência; um decisor central (a plataforma, E15) sobrescreve
``round`` e decide por todos de uma vez.

Unidades: minutos.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np

from urbansim.world.network import Location


class ZoneView(NamedTuple):  # tupla nomeada: criada milhares de vezes por réplica
    zone: int
    center: Location
    demand_per_min: float  # pedidos por minuto com origem na zona, segundo a demand_view (PLANO §8)
    supply: int | None  # carros livres na zona (ou indo para ela), sem contar o observador; None = não vê
    travel_min: float  # deslocamento do observador até o centro da zona (0 na própria zona)


@dataclass(frozen=True)
class Observation:
    now: float
    vehicle_id: int
    location: Location
    zone: int
    idle_since: float
    zones: tuple[ZoneView, ...]


@dataclass(frozen=True)
class Stay:
    reason: str = ""


@dataclass(frozen=True)
class GoTo:
    zone: int
    target: Location
    reason: str = ""


Action = Stay | GoTo


class DriverBehavior(ABC):
    name: str = "base"
    active: bool = True  # False = o motor nem cria a zona mediadora (comportamento de hoje)
    sees_supply: bool = False  # a observação traz os carros livres por zona?

    @abstractmethod
    def on_idle(self, obs: Observation, rng: np.random.Generator) -> Action:
        """Decisão de um motorista livre."""

    def round(self, mediator, candidates) -> None:
        """Uma rodada da zona: decide, em ordem sorteada, para cada motorista candidato."""
        for v in candidates:
            obs = mediator.observe(v)
            mediator.apply(v, self.on_idle(obs, mediator.rng_of(v)), obs)


class Parado(DriverBehavior):
    """Comportamento de hoje: o motorista livre fica onde deixou o passageiro."""

    name = "parado"
    active = False

    def on_idle(self, obs: Observation, rng: np.random.Generator) -> Action:
        return Stay("parado")
