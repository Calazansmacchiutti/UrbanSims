"""Paradas no embarque e no desembarque (E45b, PLANO §27.5).

O embarque é o intervalo entre o carro chegar ao passageiro e a corrida começar (``pickup − on_scene`` na TLC). A
mediana depende do local, pela regressão quantílica do T4b da Lyft: feições do OSM a 250 m, em média sobre os
cruzamentos num raio de 650 m, mais a fração desses cruzamentos em arterial e o período. A forma e a cauda são as da
Lyft em Manhattan, globais: o sorteio é ``max(0, Q(u) + m_local − Q(0,5))``.

Numa rede sem feições (a grade), a mediana é a global, Q(0,5).
"""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources

import numpy as np


@lru_cache(maxsize=8)
def load_model(name: str) -> dict:
    path = resources.files("urbansim.world").joinpath("stops_models", f"{name}.json")
    if not path.is_file():
        raise ValueError(f"modelo de embarque desconhecido: {name}")
    return json.loads(path.read_text(encoding="utf-8"))


def local_design(version, radius_km: float, cols) -> np.ndarray:
    """Por cruzamento: log(1 + média das feições a 250 m) na vizinhança de ``radius_km``, e a fração de arteriais."""
    from scipy.spatial import cKDTree

    from urbansim.learn import signals as S
    from urbansim.world.network.features import load_features

    a = version.arrays
    xy = np.column_stack([a["node_x_km"], a["node_y_km"]])
    fv = load_features(version.place, version.id).arrays
    F = np.column_stack([np.asarray(fv[c], float) for c in cols])
    art = (S.structure_features(version)[:, 1] >= 3).astype(float)
    W = cKDTree(xy).sparse_distance_matrix(cKDTree(xy), radius_km, output_type="coo_matrix").tocsr()
    W.data[:] = 1.0
    W.setdiag(1.0)
    k = np.asarray(W.sum(axis=1)).ravel()
    return np.column_stack([np.log1p((W @ F) / k[:, None]), (W @ art) / k])


def accept_delay(period: str) -> float:
    """Atraso de aceite estimado para o período (E45c, PLANO §27.7)."""
    m = load_model("accept")
    if period not in m["periods"]:
        raise ValueError(f"sem atraso de aceite estimado para o período {period} (há: {', '.join(m['periods'])})")
    return float(m["periods"][period]["delay_min"])


class BoardingModel:
    """Sorteia a duração do embarque (min) num cruzamento da rede."""

    def __init__(self, name: str, period: str, network, seed: int) -> None:
        m = load_model(name)
        if period not in m["periods"]:
            raise ValueError(f"período desconhecido: {period}")
        self.name, self.period = name, period
        self.u = np.asarray(m["u"], float)
        self.q = np.asarray(m["quantiles_min"][period], float)
        self.q50 = float(np.interp(0.5, self.u, self.q))
        version = getattr(network, "version", None)
        if version is None or not hasattr(version, "arrays"):
            self.median = None  # grade: mediana global
        else:
            X = local_design(version, float(m["radius_km"]), m["feature_cols"])
            per = np.zeros(len(m["periods"]) - 1)
            i = m["periods"].index(period)
            if i > 0:
                per[i - 1] = 1.0
            coef = np.asarray(m["coef"], float)
            nf = X.shape[1]
            self.median = X @ coef[:nf] + float(per @ coef[nf:]) + float(m["intercept"])
        # Fluxo próprio: ligar o embarque não muda os outros sorteios do cenário.
        self.rng = np.random.default_rng(np.random.SeedSequence([seed, 4545]))

    def median_at(self, node) -> float:
        return self.q50 if self.median is None else float(self.median[node])

    def shift_at(self, node) -> float:
        return self.median_at(node) - self.q50

    def draw(self, node) -> float:
        u = self.rng.random()
        return max(0.0, float(np.interp(u, self.u, self.q)) + self.shift_at(node))
