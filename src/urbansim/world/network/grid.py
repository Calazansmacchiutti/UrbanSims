"""Rede viária sintética em grade. Implementa a interface de rede (world/network/base.py)."""

import numpy as np

Location = tuple[int, int]


class GridNetwork:
    kind = "grid"

    def __init__(self, size: int, cell_km: float, speed_kmh: float) -> None:
        self.size = size
        self.cell_km = cell_km
        self.speed_kmh = speed_kmh
        self.nodes: list[Location] = [(x, y) for x in range(size) for y in range(size)]
        self.per_step_min = cell_km / speed_kmh * 60.0  # toda quadra leva o mesmo tempo

    # --- interface de rede: passos de rota, zonas, coordenadas ---------------------------

    def route_time(self, route) -> float:
        """Tempo (min) para percorrer a rota inteira."""
        return (len(route) - 1) * self.per_step_min

    def route_km(self, route) -> float:
        return (len(route) - 1) * self.cell_km

    def step_time(self, a, b) -> float:
        """Tempo (min) de um passo da rota, de ``a`` ao nó seguinte ``b``."""
        return self.per_step_min

    def step_times(self, route) -> list[float]:
        """Tempo (min) de cada passo da rota."""
        return [self.per_step_min] * (len(route) - 1)

    def zones(self, zone_km: float):
        from urbansim.agents.zones import ZoneGrid

        return ZoneGrid(self.size, self.cell_km, zone_km)

    def xy_km(self, node) -> tuple[float, float]:
        return node[0] * self.cell_km, node[1] * self.cell_km

    def pair_times(self, a_nodes, b_nodes) -> np.ndarray:
        """Matriz de tempos (min) de cada nó de ``a_nodes`` para cada nó de ``b_nodes`` (vetorizada)."""
        a = np.array(a_nodes, dtype=float).reshape(-1, 2)
        b = np.array(b_nodes, dtype=float).reshape(-1, 2)
        return (
            np.abs(a[:, None, 0] - b[None, :, 0]) + np.abs(a[:, None, 1] - b[None, :, 1])
        ) * self.per_step_min

    def describe(self) -> str:
        side = (self.size - 1) * self.cell_km
        return (
            f"grade sintética {self.size} × {self.size} nós, quadra de {self.cell_km} km "
            f"({side:.0f} km de lado), {self.speed_kmh} km/h sem congestionamento"
        )

    def distance_km(self, a: Location, b: Location) -> float:
        return (abs(a[0] - b[0]) + abs(a[1] - b[1])) * self.cell_km

    def travel_time(self, a: Location, b: Location) -> float:
        """Tempo de viagem em minutos, velocidade constante (sem congestionamento)."""
        return self.distance_km(a, b) / self.speed_kmh * 60.0

    def route(self, a: Location, b: Location) -> tuple[Location, ...]:
        """Caminho mínimo na grade: anda em x e depois em y. Inclui a origem e o destino."""
        (x0, y0), (x1, y1) = a, b
        sx = 1 if x1 >= x0 else -1
        sy = 1 if y1 >= y0 else -1
        path = [(x, y0) for x in range(x0, x1 + sx, sx)]
        path += [(x1, y) for y in range(y0 + sy, y1 + sy, sy)]
        return tuple(path)

    def center_weights(self, spread: float = 3.0, center: tuple[float, float] | None = None) -> np.ndarray:
        """Pesos de amostragem concentrados num centro (um 'centro comercial'); padrão: o meio da grade."""
        c = (self.size - 1) / 2
        cx, cy = (c, c) if center is None else center
        sigma = self.size / spread
        d2 = np.array([(x - cx) ** 2 + (y - cy) ** 2 for x, y in self.nodes])
        w = np.exp(-d2 / (2 * sigma**2))
        return w / w.sum()

    def sample(self, rng: np.random.Generator, n: int, weights: np.ndarray | None = None) -> list[Location]:
        idx = rng.choice(len(self.nodes), size=n, p=weights)
        return [self.nodes[i] for i in idx]
