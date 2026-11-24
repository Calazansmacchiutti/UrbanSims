"""OfflineBound (M1.6, Vazifeh et al. 2018): frota mínima quando o futuro é conhecido.

As viagens viram nós de um grafo; existe aresta i -> j quando um mesmo veículo consegue fazer j
depois de i. A frota mínima é a cobertura mínima por caminhos desse grafo acíclico, que vale
(viagens − emparelhamento bipartido máximo) (teorema de König/Fulkerson).

Duas versões, com papéis diferentes:

- ``reference_floor``: o piso de referência do cenário, como em Vazifeh 2018. Cada viagem começa
  no instante do pedido e tolera um atraso de conexão de até ``delta`` minutos (a meta de espera
  p90); aresta i -> j se t_i ≤ t_j e t_i + viagem_i + deslocamento(d_i, o_j) ≤ t_j + delta.
  Cobre todos os pedidos da janela. Não é um limite garantido para o N* do simulador (a meta
  permite 5% de desistências e 10% de esperas acima de delta); por isso é reportado, e uma
  violação vira aviso, não erro.

- ``realized_bound``: reencadeia as viagens que o simulador de fato fez, nos instantes reais de
  embarque (aresta i -> j se embarque_i + viagem_i + deslocamento ≤ embarque_j). A solução do
  simulador é um caminho válido nesse grafo, então o resultado é sempre ≤ frota usada. Esta é a
  verificação V4: se falhar, há erro de contabilidade no motor.

Unidades: minutos.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_bipartite_matching

from urbansim.core.eventlog import EventLog
from urbansim.world.network import GridNetwork


@dataclass(frozen=True)
class Trips:
    """Viagens em vetores: início (min), origem e destino (nós da grade)."""

    start: np.ndarray
    ox: np.ndarray
    oy: np.ndarray
    dx: np.ndarray
    dy: np.ndarray

    def __len__(self) -> int:
        return len(self.start)


def _trips(rows: list[tuple[float, tuple[int, int], tuple[int, int]]]) -> Trips:
    if not rows:
        z = np.zeros(0)
        return Trips(z, z, z, z, z)
    start, o, d = zip(*rows, strict=True)
    o, d = np.array(o, dtype=float), np.array(d, dtype=float)
    return Trips(np.array(start, dtype=float), o[:, 0], o[:, 1], d[:, 0], d[:, 1])


def compatibility(trips: Trips, network: GridNetwork, delta: float, time_ordered: bool) -> np.ndarray:
    """Matriz booleana A[i, j] = um veículo consegue fazer j depois de i."""
    per_cell = network.cell_km / network.speed_kmh * 60.0
    ride = (np.abs(trips.dx - trips.ox) + np.abs(trips.dy - trips.oy)) * per_cell
    reposition = (
        np.abs(trips.dx[:, None] - trips.ox[None, :]) + np.abs(trips.dy[:, None] - trips.oy[None, :])
    ) * per_cell
    ready = (trips.start + ride)[:, None] + reposition
    ok = ready <= trips.start[None, :] + delta + 1e-9
    if time_ordered:
        n = len(trips)
        idx = np.arange(n)
        earlier = (trips.start[:, None] < trips.start[None, :]) | (
            (trips.start[:, None] == trips.start[None, :]) & (idx[:, None] < idx[None, :])
        )
        ok &= earlier
    np.fill_diagonal(ok, False)
    return ok


def min_path_cover(adjacency: np.ndarray) -> int:
    """Cobertura mínima por caminhos de um grafo acíclico: n − emparelhamento máximo."""
    n = adjacency.shape[0]
    if n == 0:
        return 0
    match = maximum_bipartite_matching(csr_matrix(adjacency.astype(np.int8)), perm_type="column")
    return int(n - np.count_nonzero(match >= 0))


@dataclass(frozen=True)
class OfflineResult:
    n_vehicles: int
    n_trips: int
    delta_min: float


def reference_floor(
    log: EventLog, network: GridNetwork, window: tuple[float, float], delta: float
) -> OfflineResult:
    t0, t1 = window
    rows = [(r.t_request, r.origin, r.destination) for r in log.requests if t0 <= r.t_request < t1]
    trips = _trips(rows)
    n = min_path_cover(compatibility(trips, network, delta, time_ordered=True))
    return OfflineResult(n, len(trips), delta)


def realized_bound(log: EventLog, network: GridNetwork) -> OfflineResult:
    rows = [(r.t_pickup, r.origin, r.destination) for r in log.requests if r.t_pickup is not None]
    trips = _trips(rows)
    n = min_path_cover(compatibility(trips, network, 0.0, time_ordered=True))
    return OfflineResult(n, len(trips), 0.0)
