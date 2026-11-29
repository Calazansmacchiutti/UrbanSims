"""Rede viária real (E30, PLANO §14.3): uma versão do OSM com a mesma interface da grade.

Os nós são inteiros (índices da versão). Os tempos entre todos os pares vêm de um Dijkstra de todos os nós
(scipy), feito uma vez por processo e guardado na memória: o despacho consulta a tabela, como na grade
consulta Manhattan. As rotas saem dos predecessores do mesmo Dijkstra, então o tempo da rota é o da tabela.

A demanda usa o mesmo gerador da grade: gaussiano em volta de um centro, com σ = lado equivalente / 3
(a regra da grade: lado / 3), agora em km. O centro padrão é o centroide do município.

Unidades: km, km/h, minutos.
"""

from __future__ import annotations

import functools
import math

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from urbansim.world.network.store import NetworkVersion, load_version


class SquareZones:
    """Zonas quadradas de ``zone_km`` sobre as coordenadas projetadas; só os quadrados com nós contam.

    O centro de cada zona é o nó mais próximo do meio do quadrado (a mediadora manda os carros para ele).
    """

    def __init__(self, xy: np.ndarray, zone_km: float) -> None:
        if zone_km <= 0:
            raise ValueError("zone_km precisa ser positivo")
        self.zone_km = zone_km
        cells = np.floor(xy / zone_km).astype(int)
        keys = sorted({(int(cx), int(cy)) for cx, cy in cells})
        self._index = {k: i for i, k in enumerate(keys)}
        self._node_zone = np.array([self._index[(int(cx), int(cy))] for cx, cy in cells])
        self.n = len(keys)
        self.cells = keys
        self.centers: list[int] = []
        for i, (cx, cy) in enumerate(keys):
            members = np.flatnonzero(self._node_zone == i)
            mid = np.array([(cx + 0.5) * zone_km, (cy + 0.5) * zone_km])
            self.centers.append(int(members[np.argmin(((xy[members] - mid) ** 2).sum(axis=1))]))

    def zone_of(self, node: int) -> int:
        return int(self._node_zone[node])

    def as_dict(self) -> dict:
        return {"kind": "square", "zone_km": self.zone_km, "n": self.n}


class RoadNetwork:
    kind = "osm"

    ride_overhead_min = 0.0  # tempo fixo somado ao trecho com passageiro (só o atrito aprendido usa, E45a)

    def __init__(self, version: NetworkVersion, speed_factor: float = 1.0) -> None:
        u, v, minutes = self._setup(version, speed_factor)
        n = len(self.xy)
        graph = csr_matrix((minutes, (u, v)), shape=(n, n))
        self.T, self._pred = dijkstra(graph, directed=True, return_predecessors=True)
        if not np.isfinite(self.T).all():
            raise ValueError("a rede não é fortemente conexa: há pares sem caminho")

    def _setup(self, version: NetworkVersion, speed_factor: float):
        """Geometria, arestas e descrição; comum à rede com o fator único e à com atrito aprendido."""
        if speed_factor <= 0:
            raise ValueError("speed_factor precisa ser positivo")
        a = version.arrays
        self.version = version
        self.place, self.version_id = version.place, version.id
        self.speed_factor = speed_factor
        self.xy = np.column_stack([a["node_x_km"], a["node_y_km"]])
        self.nodes: list[int] = list(range(len(self.xy)))
        u, v = a["edge_u"].astype(int), a["edge_v"].astype(int)
        km = a["edge_km"].astype(float)
        minutes = km / (a["edge_speed_kmh"] * speed_factor) * 60.0
        self._edge = {
            (int(i), int(j)): (float(t), float(d)) for i, j, t, d in zip(u, v, minutes, km, strict=True)
        }
        self.speed_kmh = float(np.median(a["edge_speed_kmh"]) * speed_factor)  # só para descrever
        m = version.manifest
        self.area_km2 = float(m.get("area_km2") or _hull_area(self.xy))
        self.center_km = tuple(m.get("centroid_km") or self.xy.mean(axis=0))
        return u, v, minutes

    # --- tempos, distâncias e rotas ----------------------------------------------------------

    def travel_time(self, a: int, b: int) -> float:
        return float(self.T[a, b])

    def route(self, a: int, b: int) -> tuple[int, ...]:
        if a == b:
            return (a,)
        path = [b]
        pred = self._pred[a]
        while path[-1] != a:
            p = int(pred[path[-1]])
            if p < 0:
                raise ValueError(f"sem caminho de {a} para {b}")
            path.append(p)
        return tuple(reversed(path))

    @functools.lru_cache(maxsize=200_000)  # noqa: B019 — a rede vive o processo inteiro
    def distance_km(self, a: int, b: int) -> float:
        return self.route_km(self.route(a, b))

    def step_time(self, a: int, b: int) -> float:
        return self._edge[(a, b)][0]

    def step_times(self, route) -> list[float]:
        """Tempo (min) de cada passo da rota."""
        return [self._edge[(a, b)][0] for a, b in zip(route, route[1:], strict=False)]

    def route_time(self, route) -> float:
        return float(sum(self._edge[(a, b)][0] for a, b in zip(route, route[1:], strict=False)))

    def route_km(self, route) -> float:
        return float(sum(self._edge[(a, b)][1] for a, b in zip(route, route[1:], strict=False)))

    def pair_times(self, a_nodes, b_nodes) -> np.ndarray:
        return self.T[np.ix_(np.asarray(a_nodes, dtype=int), np.asarray(b_nodes, dtype=int))]

    # --- demanda, zonas, coordenadas -----------------------------------------------------------

    def center_weights(self, spread: float = 3.0, center: tuple[float, float] | None = None) -> np.ndarray:
        """Gaussiano em volta de ``center`` (km; padrão: o centroide), σ = √área / ``spread``."""
        cx, cy = self.center_km if center is None else center
        sigma = math.sqrt(self.area_km2) / spread
        d2 = (self.xy[:, 0] - cx) ** 2 + (self.xy[:, 1] - cy) ** 2
        w = np.exp(-d2 / (2 * sigma**2))
        return w / w.sum()

    def sample(self, rng: np.random.Generator, n: int, weights: np.ndarray | None = None) -> list[int]:
        idx = rng.choice(len(self.nodes), size=n, p=weights)
        return [int(i) for i in idx]

    def zones(self, zone_km: float) -> SquareZones:
        return SquareZones(self.xy, zone_km)

    def xy_km(self, node: int) -> tuple[float, float]:
        return float(self.xy[node, 0]), float(self.xy[node, 1])

    def describe(self) -> str:
        return (
            f"rede real de {self.version.manifest.get('osm_display_name') or self.place} "
            f"(versão {self.version_id}, {len(self.nodes)} cruzamentos, "
            f"{self.version.manifest.get('km_total', 0):.0f} km de ruas, velocidade do OSM × {self.speed_factor})"
        )


def _hull_area(xy: np.ndarray) -> float:
    from scipy.spatial import ConvexHull

    return float(ConvexHull(xy).volume) if len(xy) >= 3 else 1.0


@functools.lru_cache(maxsize=8)
def load_road_network(
    place: str, version: str, speed_factor: float = 1.0, friction: str | None = None, period: str | None = None
) -> RoadNetwork:
    """Uma vez por processo: o Dijkstra de todos os nós leva alguns segundos e cerca de 50 MB.

    Com ``friction`` (nome de um modelo em ``friction_models/``) e ``period``, os tempos saem do atrito aprendido
    (E45a); nesse caso ``speed_factor`` tem de ser 1, porque o modelo já carrega a escala.
    """
    ver = load_version(place, version)
    if friction is None:
        return RoadNetwork(ver, speed_factor)
    from urbansim.world.network import friction as Fr

    if speed_factor != 1.0:
        raise ValueError("com atrito aprendido, speed_factor tem de ser 1 (o modelo já carrega a escala)")
    if period is None:
        raise ValueError("o atrito aprendido precisa de um período")
    theta, fixed = Fr.model_theta(friction, period)
    return Fr.FrictionRoadNetwork(ver, theta, fixed, Fr.signal_tags(place, version), label=f"{friction}/{period}")
