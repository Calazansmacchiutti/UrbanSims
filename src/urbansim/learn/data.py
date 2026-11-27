"""Dados do E44: viagens da TLC agregadas por par de zonas e período, e a amostra de cruzamentos por zona.

Camada 2 (rótulos), só nas cidades de treino (Nova York). Recorte igual ao do E43: FHVHV de set/2026, dias
úteis sem o feriado de 07/09. Dias ímpares são treino e pares são teste (T1 do §20).

A unidade da regressão é a **célula** (zona de embarque, zona de desembarque, período): a TLC dá zonas, não
coordenadas. Viagens dentro de uma mesma zona ficam de fora (o caminho não é definido).
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np

from urbansim.world import tlc

KM_PER_MILE = 1.609344
HOLIDAYS = ("2026-09-07",)
MONTH_FILE = "fhvhv_tripdata_2026-09.parquet"
PERIODS = {
    "madrugada": (0, 6),
    "manha": (6, 10),
    "meio_dia": (10, 16),
    "tarde": (16, 20),
    "noite": (20, 24),
}
PERIOD_NAMES = tuple(PERIODS)
COLS = (
    "hvfhs_license_num",
    "request_datetime",
    "on_scene_datetime",
    "pickup_datetime",
    "PULocationID",
    "DOLocationID",
    "trip_miles",
    "trip_time",
)


def period_index(hours: np.ndarray) -> np.ndarray:
    hours = np.asarray(hours)
    out = np.full(hours.shape, -1, dtype=int)
    for i, (h0, h1) in enumerate(PERIODS.values()):
        out[(hours >= h0) & (hours < h1)] = i
    return out


def borough(name: str) -> set[int]:
    return tlc.borough_zones(tlc.tlc_dir() / "taxi_zone_lookup.csv", name)


def load_trips(zones_pu: set[int], zones_do: set[int] | None = None, parquet: Path | None = None):
    """Viagens com embarque em ``zones_pu`` e desembarque em ``zones_do`` (padrão: as mesmas), dias úteis.

    Colunas extras: ``trip_min``, ``trip_km``, ``board_min`` (pickup − on_scene), ``hour``, ``period``, ``odd``.
    """
    import pandas as pd
    import pyarrow.dataset as ds

    zones_do = zones_pu if zones_do is None else zones_do
    parquet = parquet or tlc.tlc_dir() / MONTH_FILE
    f = ds.field("PULocationID").isin(sorted(zones_pu)) & ds.field("DOLocationID").isin(sorted(zones_do))
    df = ds.dataset(parquet).to_table(columns=list(COLS), filter=f).to_pandas()
    day = df["pickup_datetime"].dt.normalize()
    keep = (df["pickup_datetime"].dt.day_of_week < 5) & ~day.isin([pd.Timestamp(h) for h in HOLIDAYS])
    df = df[keep].copy()
    df["trip_min"] = df["trip_time"] / 60.0
    df["trip_km"] = df["trip_miles"] * KM_PER_MILE
    df["board_min"] = (df["pickup_datetime"] - df["on_scene_datetime"]).dt.total_seconds() / 60.0
    df["hour"] = df["pickup_datetime"].dt.hour
    df["period"] = period_index(df["hour"].to_numpy())
    df["odd"] = (df["pickup_datetime"].dt.day % 2) == 1
    return df.reset_index(drop=True)


def trimmed_mean(x: np.ndarray, trim: float = 0.05) -> float:
    x = np.sort(np.asarray(x, dtype=float))
    k = int(len(x) * trim)
    return float(x[k : len(x) - k].mean()) if len(x) > 2 * k else float(x.mean())


def build_cells(trips, min_trips: int = 20, trim: float = 0.05):
    """Células (pu, do, period, split) com n, média aparada, mediana e km mediano da viagem.

    Filtro de sanidade antes de agregar: 1 < trip_min < 120 e 0 < trip_km < 30; pu ≠ do.
    """
    import pandas as pd

    t = trips[
        (trips["trip_min"] > 1)
        & (trips["trip_min"] < 120)
        & (trips["trip_km"] > 0)
        & (trips["trip_km"] < 30)
        & (trips["PULocationID"] != trips["DOLocationID"])
    ]
    t = t.assign(split=np.where(t["odd"], "treino", "teste"))
    g = t.groupby(["PULocationID", "DOLocationID", "period", "split"])
    cells = pd.DataFrame(
        {
            "n": g.size(),
            "tmean": g["trip_min"].agg(lambda s: trimmed_mean(s.to_numpy(), trim)),
            "tmed": g["trip_min"].median(),
            "km_med": g["trip_km"].median(),
        }
    ).reset_index()
    cells = cells.rename(columns={"PULocationID": "pu", "DOLocationID": "do"})
    return cells[cells["n"] >= min_trips].reset_index(drop=True)


def net_view(version):
    """O mínimo que ``tlc.zone_nodes`` precisa, sem montar a tabela de tempos inteira da ``RoadNetwork``."""
    a = version.arrays
    xy = np.column_stack([a["node_x_km"], a["node_y_km"]])
    return SimpleNamespace(version=version, xy=xy, nodes=list(range(len(xy))))


def zone_nodes(version, zones: set[int]) -> dict[int, np.ndarray]:
    return tlc.zone_nodes(net_view(version), tlc.tlc_dir() / "taxi_zones.zip", zones)


def sample_zone_nodes(zmap: dict[int, np.ndarray], k: int = 20, seed: int = 0) -> dict[int, np.ndarray]:
    """``k`` cruzamentos por zona (com reposição se a zona tiver menos), semente fixa: determinístico."""
    rng = np.random.default_rng(seed)
    out = {}
    for z in sorted(zmap):
        nodes = zmap[z]
        out[z] = rng.choice(nodes, size=k, replace=len(nodes) < k)
    return out


def zone_means(arrays: dict[str, np.ndarray], zmap: dict[int, np.ndarray], names) -> dict[int, np.ndarray]:
    """Média, por zona, de arrays por nó (ex.: ``n_comercio_r250`` das feições)."""
    return {z: np.array([float(arrays[c][nodes].mean()) for c in names]) for z, nodes in zmap.items()}
