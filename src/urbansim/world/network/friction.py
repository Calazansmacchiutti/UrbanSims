"""Atrito aprendido no motor (E45a, PLANO §27.2): rede real roteada no grafo de conversões do E44.

O custo de uma conversão (semáforo, cruzamento sem controle, virar cruzando o fluxo) só existe no grafo de
conversões, em que cada trecho dirigido é um nó e cada conversão é uma aresta (``learn.paths``). Aqui:

- o tempo entre dois cruzamentos é o caminho mínimo da fonte do cruzamento de origem ao sumidouro do de destino,
  com os custos ``A · θ`` do período;
- a rota é a sequência de cruzamentos desse caminho;
- o passo que sai de um cruzamento custa o trecho seguinte mais os eventos daquele cruzamento, então o tempo de
  um passo depende do passo anterior; por isso a rede dá os tempos da rota inteira (``step_times``);
- o tempo fixo por viagem do 3f vai para ``ride_overhead_min``: o motor soma só no trecho com passageiro.

Os coeficientes vêm de ``friction_models/<modelo>.json`` (um conjunto por período), copiados do resultado do E44.
"""

from __future__ import annotations

import functools
import json
from importlib import resources

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from urbansim.learn import paths as P
from urbansim.world.network.road import RoadNetwork
from urbansim.world.network.store import NetworkVersion

PERIODS = ("madrugada", "manha", "meio_dia", "tarde", "noite")
ZERO_ARC_MIN = 1e-12  # só as arestas de custo zero (trecho → sumidouro) ganham isto: o scipy descarta zeros
CHUNK = 256


@functools.lru_cache(maxsize=8)
def load_model(name: str) -> dict:
    path = resources.files("urbansim.world.network").joinpath("friction_models", f"{name}.json")
    if not path.is_file():
        raise ValueError(f"modelo de atrito desconhecido: {name}")
    return json.loads(path.read_text(encoding="utf-8"))


def model_theta(name: str, period: str) -> tuple[np.ndarray, float]:
    """θ do roteamento (ordem de ``paths.COLUMNS``, min/km e min por evento) e o tempo fixo (min)."""
    if period not in PERIODS:
        raise ValueError(f"período desconhecido: {period} (use um de {', '.join(PERIODS)})")
    m = load_model(name)["periods"][period]
    return np.asarray(m["theta"], float), float(m["fixed_min"])


class FrictionRoadNetwork(RoadNetwork):
    """Mesma interface da ``RoadNetwork``; os tempos saem do grafo de conversões com ``theta``."""

    def __init__(self, version: NetworkVersion, theta: np.ndarray, fixed_min: float,
                 p_signal: np.ndarray, label: str = "") -> None:
        self._setup(version, speed_factor=1.0)
        a = version.arrays
        self.theta = np.asarray(theta, float)
        self.ride_overhead_min = float(fixed_min)
        self.friction_label = label
        self.tg = P.build_turn_graph(self.xy, a["edge_u"], a["edge_v"], a["edge_km"], a["edge_highway"],
                                     p_signal, left_hand=version.place in P.LEFT_HAND_TRAFFIC)
        w = self.tg.A @ self.theta
        if np.any(w < 0):
            raise ValueError("θ dá custo negativo a alguma conversão")
        self._arc_cost = w
        self._G = csr_matrix((np.where(w > 0, w, ZERO_ARC_MIN), (self.tg.arc_from, self.tg.arc_to)),
                             shape=(self.tg.n_line, self.tg.n_line))
        n = len(self.xy)
        src = self.tg.source(0) + np.arange(n)
        sinks = self.tg.sink(0) + np.arange(n)
        T = np.empty((n, n))
        for c0 in range(0, n, CHUNK):
            T[c0:c0 + CHUNK] = dijkstra(self._G, directed=True, indices=src[c0:c0 + CHUNK])[:, sinks]
        np.fill_diagonal(T, 0.0)
        if not np.isfinite(T).all():
            raise ValueError("a rede não é fortemente conexa no grafo de conversões: há pares sem caminho")
        self.T = T
        self._pred = None  # as rotas vêm de _line_pred, por origem
        u, v = self.tg.arc_from, self.tg.arc_to
        self._arc_of = {(int(i), int(j)): k for k, (i, j) in enumerate(zip(u, v, strict=True))}
        self._eu, self._ev = a["edge_u"].astype(int), a["edge_v"].astype(int)
        self._edges_of: dict[tuple[int, int], list[int]] = {}  # trechos dirigidos (há trechos paralelos)
        for e, (i, j) in enumerate(zip(self._eu, self._ev, strict=True)):
            self._edges_of.setdefault((int(i), int(j)), []).append(e)

    @functools.lru_cache(maxsize=1024)  # noqa: B019 — a rede vive o processo inteiro
    def _line_pred(self, origin: int) -> np.ndarray:
        _, pred = dijkstra(self._G, directed=True, indices=self.tg.source(origin), return_predecessors=True)
        return pred.astype(np.int64)

    @functools.lru_cache(maxsize=200_000)  # noqa: B019
    def _line_path(self, a: int, b: int) -> tuple[tuple[int, ...], tuple[float, ...]]:
        """Trechos dirigidos do caminho de ``a`` a ``b`` e o custo de cada passo (min)."""
        pred = self._line_pred(a)
        s, j = self.tg.source(a), self.tg.sink(b)
        line = []
        while j != s:
            i = int(pred[j])
            if i < 0:
                raise ValueError(f"sem caminho de {a} para {b}")
            line.append((i, j))
            j = i
        line.reverse()  # (fonte → e1), (e1 → e2), ..., (ek → sumidouro)
        edges = tuple(j for _, j in line[:-1])
        costs = tuple(float(self._arc_cost[self._arc_of[arc]]) for arc in line[:-1])
        return edges, costs

    def route(self, a: int, b: int) -> tuple[int, ...]:
        if a == b:
            return (a,)
        edges, _ = self._line_path(int(a), int(b))
        return (int(self._eu[edges[0]]), *(int(self._ev[e]) for e in edges))

    def step_times(self, route) -> list[float]:
        """Tempo (min) de cada passo de uma rota (inteira ou o começo de uma, como no reposicionamento cortado).

        O primeiro passo custa o trecho; cada passo seguinte, a conversão do trecho anterior para o próximo (o
        trecho mais os eventos do cruzamento). Entre trechos paralelos, vale o de menor custo, como no Dijkstra.
        """
        out: list[float] = []
        prev = self.tg.source(int(route[0])) if len(route) > 1 else None
        for a, b in zip(route, route[1:], strict=False):
            cands = self._edges_of.get((int(a), int(b)))
            if not cands:
                raise ValueError(f"não há trecho de {a} para {b}")
            best = None
            for e in cands:
                k = self._arc_of.get((prev, e))
                if k is not None and (best is None or self._arc_cost[k] < best[1]):
                    best = (e, float(self._arc_cost[k]))
            if best is None:
                raise ValueError(f"conversão proibida em {a} (retorno no mesmo trecho)")
            prev = best[0]
            out.append(best[1])
        return out

    def route_time(self, route) -> float:
        return float(sum(self.step_times(route)))

    def step_time(self, a: int, b: int) -> float:
        raise TypeError("com atrito, o tempo de um passo depende do anterior: use step_times(rota)")

    def describe(self) -> str:
        return (
            f"rede real de {self.version.manifest.get('osm_display_name') or self.place} "
            f"(versão {self.version_id}, {len(self.nodes)} cruzamentos), atrito aprendido {self.friction_label} "
            f"(fixo {self.ride_overhead_min:.2f} min por viagem)"
        )


def signal_tags(place: str, version: str) -> np.ndarray:
    """Semáforo por nó pela tag do OSM (camada 1, E42)."""
    from urbansim.world.network.features import load_features

    fv = load_features(place, version)
    return (fv.arrays["n_semaforo"] > 0).astype(float)
