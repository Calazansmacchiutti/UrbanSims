"""Motoristas que escolhem a zona pelo tempo esperado até a próxima corrida (MULTIAGENTE.md §3).

Para cada zona z, o motorista estima

    T_z = deslocamento até z + (livres_z + 1) / λ_z

em minutos: ele entra no fim da fila dos carros livres da zona, que é atendida à taxa λ_z
(pedidos por minuto observados no mapa de calor). Quem não vê a oferta usa livres_z = 0.

A escolha é logit: P(z) ∝ exp(−(T_z − T_min) / temperatura). Com temperatura baixa, é a melhor
resposta; com temperatura alta, o motorista erra mais. Se a zona escolhida for a dele, ele fica.

- ``SegueDemanda``: vê só os pedidos. Todos tendem a correr para a zona mais quente (manada).
- ``SegueOportunidade``: vê pedidos e carros livres. Os livres se dividem até T_z se igualar
  (equilíbrio de Wardrop): sem deslocamento, livres_1 / livres_2 ≈ λ_1 / λ_2 (V6).
"""

from __future__ import annotations

import math

import numpy as np

from urbansim.agents.behavior import Action, DriverBehavior, GoTo, Observation, Stay


def expected_times(obs: Observation) -> np.ndarray:
    """T_z para cada zona (min); infinito onde não houve pedidos na memória."""
    out = np.full(len(obs.zones), math.inf)
    for i, z in enumerate(obs.zones):
        if z.demand_per_min > 0:
            queue = (z.supply if z.supply is not None else 0) + 1
            out[i] = z.travel_min + queue / z.demand_per_min
    return out


def logit_choice(times: np.ndarray, temperature: float, rng: np.random.Generator) -> int | None:
    """Índice sorteado com P ∝ exp(−(T − T_min)/temperatura); None se nenhuma zona tem pedidos."""
    finite = np.isfinite(times)
    if not finite.any():
        return None
    t_min = times[finite].min()
    w = np.where(finite, np.exp(-(np.where(finite, times, t_min) - t_min) / temperature), 0.0)
    return int(rng.choice(len(times), p=w / w.sum()))


class _ExpectedTime(DriverBehavior):
    def __init__(self, temperature_min: float = 2.0) -> None:
        if temperature_min <= 0:
            raise ValueError("a temperatura precisa ser positiva")
        self.temperature = temperature_min

    def on_idle(self, obs: Observation, rng: np.random.Generator) -> Action:
        times = expected_times(obs)
        i = logit_choice(times, self.temperature, rng)
        if i is None:
            return Stay("nenhum pedido recente no mapa")
        here = obs.zone
        if i == here:
            return Stay(f"T aqui {times[here]:.1f} min")
        z = obs.zones[i]
        return GoTo(z.zone, z.center, f"T lá {times[i]:.1f} min contra {times[here]:.1f} aqui")


class SegueDemanda(_ExpectedTime):
    name = "segue_demanda"
    sees_supply = False


class SegueOportunidade(_ExpectedTime):
    name = "segue_oportunidade"
    sees_supply = True
