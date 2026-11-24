"""Plataforma que reposiciona a frota livre (M2.2, a régua da E15).

Em vez de cada motorista decidir sozinho, a plataforma decide por todos os candidatos da rodada:

1. **Alvo por zona (modelo fluido, Pavone et al. 2012):** os carros livres devem se dividir na
   proporção da demanda recente, alvo_z = livres_total × λ_z / Σλ.
2. **Vagas:** os carros que não estão decidindo nesta rodada continuam onde estão (ou indo para
   onde já iam). As vagas que faltam em cada zona, alvo_z − fixos_z, são distribuídas entre os
   candidatos pelo maior resto, e cada candidato tem sempre a vaga de ficar na própria zona.
3. **Problema de transporte:** quem vai para qual vaga é um emparelhamento de custo mínimo
   (deslocamento em minutos), resolvido exatamente pelo algoritmo húngaro. Ficar custa zero.

Assim a plataforma enxerga o que nenhum motorista vê: a frota inteira, e coordena para que dois
carros não corram para a mesma vaga.

Unidades: minutos.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import linear_sum_assignment

from urbansim.agents.behavior import Action, DriverBehavior, GoTo, Observation, Stay


def allocate_slots(need: np.ndarray, total: int) -> np.ndarray:
    """Divide ``total`` vagas inteiras na proporção das necessidades positivas (maior resto)."""
    need = np.clip(need, 0.0, None)
    if total <= 0 or need.sum() <= 0:
        return np.zeros(len(need), dtype=int)
    share = need / need.sum() * min(total, need.sum())
    slots = np.floor(share).astype(int)
    rest = int(round(min(total, need.sum()))) - slots.sum()
    if rest > 0:
        order = np.argsort(-(share - slots), kind="stable")
        slots[order[:rest]] += 1
    return slots


class Plataforma(DriverBehavior):
    name = "plataforma"
    sees_supply = True

    def on_idle(self, obs: Observation, rng: np.random.Generator) -> Action:  # pragma: no cover
        raise NotImplementedError("a plataforma decide pela rodada inteira (round)")

    def round(self, mediator, candidates) -> None:
        zones = mediator.zones
        demand = mediator.demand_per_min()
        if demand.sum() <= 0:
            for v in candidates:
                mediator.apply(v, Stay("plataforma: nenhum pedido recente"))
            return
        supply = mediator.supply()
        here = np.array([zones.zone_of(v.location) for v in candidates])
        fixed = supply - np.bincount(here, minlength=zones.n)
        target = supply.sum() * demand / demand.sum()
        slots = allocate_slots(target - fixed, len(candidates))
        # Colunas: as S vagas a preencher e C − S vagas 'ficar' (custo zero). Com C colunas para C
        # candidatos, toda vaga é preenchida; quem já está na zona da vaga a preenche sem custo.
        cols = [z for z in range(zones.n) for _ in range(slots[z])]
        n_c, n_s = len(candidates), len(cols)
        cost = np.zeros((n_c, n_c))
        for i, v in enumerate(candidates):
            travel = mediator._travel_from(v.location)
            cost[i, :n_s] = [travel[z] for z in cols]
        rows, picks = linear_sum_assignment(cost)
        for i, j in zip(rows, picks, strict=True):
            v = candidates[i]
            if j >= n_s or cols[j] == here[i]:
                mediator.apply(v, Stay("plataforma: fica"))
            else:
                z = cols[j]
                gap = target[z] - fixed[z]
                mediator.apply(
                    v, GoTo(z, zones.centers[z], f"plataforma: zona {z} com déficit de {gap:.1f} carros")
                )
