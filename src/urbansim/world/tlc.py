"""Dados reais da TLC de Nova York: viagens de Uber e Lyft (FHVHV), para a validação da F1 (PLANO §16).

O que sai daqui:

- ``load_trips``: as viagens do mês com embarque e desembarque num borough, só as colunas usadas, com a espera
  real (``on_scene − request``, em min) e o tempo de viagem (``trip_time``, em min);
- ``zone_nodes``: os cruzamentos da rede versionada que caem dentro de cada zona da TLC (polígonos oficiais);
- ``trace_requests``: os pedidos reais de uma janela, como ``Request`` do motor, cada um num cruzamento sorteado
  dentro da zona de origem e da de destino;
- ``fit_speed_factor``: o fator que leva o tempo de fluxo livre da rede ao ``trip_time`` observado.

O dado bruto (Parquet e polígonos) fica fora do repositório, em ``~/.cache/urbansim/tlc`` (ou
``URBANSIM_TLC``). Precisa dos extras ``data`` (pyarrow, pandas) e ``geo`` (geopandas, via osmnx).
Unidades: minutos, km.
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np

from urbansim.core.entities import Request

COLUMNS = (
    "request_datetime",
    "on_scene_datetime",
    "pickup_datetime",
    "PULocationID",
    "DOLocationID",
    "trip_miles",
    "trip_time",
)
BASE_URL = "https://d37ci6vzurychx.cloudfront.net"


def tlc_dir() -> Path:
    return Path(os.environ.get("URBANSIM_TLC") or Path.home() / ".cache" / "urbansim" / "tlc")


def borough_zones(lookup_csv: Path, borough: str = "Manhattan") -> set[int]:
    import pandas as pd

    z = pd.read_csv(lookup_csv)
    return set(int(i) for i in z.loc[z["Borough"] == borough, "LocationID"])


def load_trips(parquet: Path, zones: set[int]):
    """Viagens com embarque e desembarque em ``zones``. Colunas: as de COLUMNS + ``wait_min`` e ``trip_min``."""
    import pyarrow.parquet as pq

    df = pq.read_table(parquet, columns=list(COLUMNS)).to_pandas()
    df = df[df["PULocationID"].isin(zones) & df["DOLocationID"].isin(zones)].copy()
    df["wait_min"] = (df["on_scene_datetime"] - df["request_datetime"]).dt.total_seconds() / 60.0
    df["trip_min"] = df["trip_time"] / 60.0
    return df.reset_index(drop=True)


def window(df, day: str, h0: int, h1: int, column: str = "request_datetime"):
    """Linhas do dia ``day`` (AAAA-MM-DD) com ``column`` em [h0, h1) horas."""
    import pandas as pd

    t0 = pd.Timestamp(day) + pd.Timedelta(hours=h0)
    t1 = pd.Timestamp(day) + pd.Timedelta(hours=h1)
    c = df[column]
    return df[(c >= t0) & (c < t1)]


def zone_nodes(net, zones_shp: Path, zones: set[int]) -> dict[int, np.ndarray]:
    """Cruzamentos de ``net`` dentro de cada zona (ponto no polígono, no CRS da versão). Ordenados: determinístico."""
    import geopandas as gpd
    from shapely.geometry import Point

    m = net.version.manifest
    crs = m.get("crs")
    x0, y0 = m["origin_utm_km"]
    zones_shp = Path(zones_shp)
    if zones_shp.suffix == ".zip":  # o zip oficial traz taxi_zones/taxi_zones.shp: extrai uma vez ao lado
        import zipfile

        folder = zones_shp.with_suffix("")
        if not folder.exists():
            with zipfile.ZipFile(zones_shp) as z:
                z.extractall(folder)
        zones_shp = next(folder.rglob("*.shp"))
    gdf = gpd.read_file(zones_shp)
    gdf = gdf[gdf["LocationID"].astype(int).isin(zones)].to_crs(crs)
    pts = gpd.GeoDataFrame(
        {"node": np.arange(len(net.nodes))},
        geometry=[Point((x + x0) * 1000.0, (y + y0) * 1000.0) for x, y in net.xy],
        crs=crs,
    )
    joined = gpd.sjoin(pts, gdf[["LocationID", "geometry"]], predicate="within", how="inner")
    out: dict[int, np.ndarray] = {}
    for zid, grp in joined.groupby("LocationID"):
        out[int(zid)] = np.sort(grp["node"].to_numpy())
    return out


def trace_requests(
    trips, t0, zone_nodes_map: dict[int, np.ndarray], rng: np.random.Generator, shuffle_origins: bool = False
) -> tuple[list[Request], dict[int, int], int]:
    """Pedidos do traço. ``t0``: o instante (Timestamp) que vira o minuto 0 da simulação.

    Devolve os pedidos, a zona de origem de cada pedido (por id) e quantos ficaram de fora (zona sem cruzamento).
    Com ``shuffle_origins``, as zonas de origem são permutadas entre os pedidos (controle negativo do teste A).
    """
    trips = trips.sort_values("request_datetime", kind="stable")
    pu = trips["PULocationID"].to_numpy().astype(int)
    if shuffle_origins:
        pu = rng.permutation(pu)
    do = trips["DOLocationID"].to_numpy().astype(int)
    tmin = ((trips["request_datetime"] - t0).dt.total_seconds() / 60.0).to_numpy()
    reqs: list[Request] = []
    origin_zone: dict[int, int] = {}
    dropped = 0
    for t, a, b in zip(tmin, pu, do, strict=True):
        na, nb = zone_nodes_map.get(int(a)), zone_nodes_map.get(int(b))
        if na is None or nb is None or len(na) == 0 or len(nb) == 0:
            dropped += 1
            continue
        o = int(na[rng.integers(len(na))])
        d = int(nb[rng.integers(len(nb))])
        if o == d:
            dropped += 1  # mesma zona e mesmo cruzamento sorteado: viagem de comprimento zero
            continue
        rid = len(reqs)
        reqs.append(Request(id=rid, requested_at=float(t), origin=o, destination=d, patience=None))
        origin_zone[rid] = int(a)
    return reqs, origin_zone, dropped


def free_flow_times(
    trips, net, zone_nodes_map, rng: np.random.Generator, max_trips: int = 200_000
) -> tuple[np.ndarray, np.ndarray]:
    """Tempo de fluxo livre da rede (min) e ``trip_min`` observado, para uma amostra das viagens."""
    if len(trips) > max_trips:
        trips = trips.sample(max_trips, random_state=int(rng.integers(2**31)))
    free, obs = [], []
    for a, b, tm in zip(trips["PULocationID"], trips["DOLocationID"], trips["trip_min"], strict=True):
        na, nb = zone_nodes_map.get(int(a)), zone_nodes_map.get(int(b))
        if na is None or nb is None or tm <= 1:
            continue
        o, d = int(na[rng.integers(len(na))]), int(nb[rng.integers(len(nb))])
        if o == d:
            continue
        free.append(net.travel_time(o, d))
        obs.append(tm)
    return np.array(free), np.array(obs)


def fit_speed_factor(free: np.ndarray, obs: np.ndarray) -> float:
    """O fator f com mediana de (fluxo livre / f) / observado = 1: f = mediana(fluxo livre / observado)."""
    return float(np.median(free / obs))
