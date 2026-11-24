"""Zonas da grade: a unidade de interação entre agentes (MULTIAGENTE.md §2).

A grade de ``size`` × ``size`` nós é dividida em quadrados de ``k`` × ``k`` nós, com
k = round(zone_km / cell_km). No cenário base (21 nós, quadra de 0,5 km, zona de 1,5 km) são
7 × 7 zonas de 3 × 3 nós. O centro de cada zona é o nó do meio do quadrado.

Unidades: km.
"""

from __future__ import annotations

import math

from urbansim.world.network import Location


class ZoneGrid:
    def __init__(self, size: int, cell_km: float, zone_km: float) -> None:
        if zone_km <= 0:
            raise ValueError("zone_km precisa ser positivo")
        self.size = size
        self.k = max(1, round(zone_km / cell_km))
        self.per_side = math.ceil(size / self.k)
        self.n = self.per_side**2
        self.centers: list[Location] = []
        for z in range(self.n):
            zx, zy = z % self.per_side, z // self.per_side
            x0, y0 = zx * self.k, zy * self.k
            x1, y1 = min(x0 + self.k, size) - 1, min(y0 + self.k, size) - 1
            self.centers.append(((x0 + x1) // 2, (y0 + y1) // 2))

    def zone_of(self, node: Location) -> int:
        return node[0] // self.k + self.per_side * (node[1] // self.k)

    def as_dict(self) -> dict:
        return {"k": self.k, "per_side": self.per_side}
