"""Overture Maps Places: lugares de fontes que não são o OSM (Meta, Microsoft, Foursquare), camada 1 (PLANO §24.2).

Serve para conferir a completude dos POIs do OSM entre cidades. Lê o Parquet público no S3 (sem conta) e só os
blocos (row groups) cujo retângulo cruza o da cidade, pelas estatísticas de ``bbox`` no rodapé de cada arquivo.
O que se guarda é o mínimo para contar: id, coordenadas, confiança, situação e a taxonomia.

Licença: Overture Places sob CDLA-Permissive-2.0 e Apache-2.0, conforme a fonte de cada registro. O projeto
grava só contagens agregadas no relatório.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

RELEASE = "2026-11-18.0"
BUCKET = "overturemaps-us-west-2"
PREFIX = f"release/{RELEASE}/theme=places/type=place/"
CACHE = Path("data/cache/overture")
ATTRIBUTION = f"Overture Maps Foundation, Places {RELEASE} (CDLA-Permissive-2.0 / Apache-2.0)"
MIN_CONFIDENCE = 0.5  # registrado no §24.2
CATEGORIES = ("comercio", "alimentacao", "escritorio")


def _fs():
    import pyarrow.fs as fs

    return fs.S3FileSystem(anonymous=True, region="us-west-2")


def _row_groups(pf, bbox) -> list[int]:
    """Blocos cujo retângulo [xmin, xmax] × [ymin, ymax] cruza ``bbox`` = (lon0, lat0, lon1, lat1)."""
    md = pf.metadata
    names = [md.row_group(0).column(i).path_in_schema for i in range(md.num_columns)]
    ix = {k: names.index(f"bbox.{k}") for k in ("xmin", "xmax", "ymin", "ymax")}
    lon0, lat0, lon1, lat1 = bbox
    keep = []
    for g in range(md.num_row_groups):
        rg = md.row_group(g)
        st = {k: rg.column(i).statistics for k, i in ix.items()}
        if any(s is None or not s.has_min_max for s in st.values()):
            keep.append(g)
            continue
        if st["xmin"].min <= lon1 and st["xmax"].max >= lon0 and st["ymin"].min <= lat1 and st["ymax"].max >= lat0:
            keep.append(g)
    return keep


def fetch_places(bbox, name: str, cache: Path | None = None):
    """Lugares dentro de ``bbox`` (lon0, lat0, lon1, lat1), com cache em Parquet local. Devolve um DataFrame."""
    import pandas as pd
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    cache = cache or CACHE
    path = cache / f"{name}_{RELEASE}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    import pyarrow.fs as pafs

    fs = _fs()
    files = sorted(f.path for f in fs.get_file_info(pafs.FileSelector(f"{BUCKET}/{PREFIX}"))
                   if f.path.endswith(".parquet"))
    cols = ["id", "bbox", "confidence", "operating_status", "basic_category", "taxonomy"]
    parts = []
    lon0, lat0, lon1, lat1 = bbox
    for f in files:
        pf = pq.ParquetFile(f, filesystem=fs)
        rgs = _row_groups(pf, bbox)
        if not rgs:
            continue
        t = pf.read_row_groups(rgs, columns=cols)
        x = pc.struct_field(t["bbox"], "xmin")
        y = pc.struct_field(t["bbox"], "ymin")
        m = pc.and_(pc.and_(pc.greater_equal(x, lon0), pc.less_equal(x, lon1)),
                    pc.and_(pc.greater_equal(y, lat0), pc.less_equal(y, lat1)))
        t = t.filter(m)
        if t.num_rows:
            parts.append(t)

    t = pa.concat_tables(parts) if parts else None
    if t is None:
        df = pd.DataFrame(columns=["id", "lon", "lat", "confidence", "operating_status", "basic_category",
                                   "primary", "h0", "h1"])
    else:
        tax = t["taxonomy"]
        hier = pc.struct_field(tax, "hierarchy").to_pylist()
        df = pd.DataFrame({
            "id": t["id"].to_pylist(),
            "lon": pc.struct_field(t["bbox"], "xmin").to_numpy(),
            "lat": pc.struct_field(t["bbox"], "ymin").to_numpy(),
            "confidence": t["confidence"].to_numpy(zero_copy_only=False),
            "operating_status": t["operating_status"].to_pylist(),
            "basic_category": t["basic_category"].to_pylist(),
            "primary": pc.struct_field(tax, "primary").to_pylist(),
            "h0": [h[0] if h else None for h in hier],
            "h1": [h[1] if h and len(h) > 1 else None for h in hier],
        })
    df = df.sort_values("id").reset_index(drop=True)
    cache.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path)
    return df


def bbox_of(net, buffer_km: float = 0.5):
    """Retângulo lon/lat dos cruzamentos da rede, com folga (a mesma das feições do OSM)."""
    from pyproj import Transformer

    m = net.manifest
    x0, y0 = m["origin_utm_km"]
    a = net.arrays
    xs = (np.array([a["node_x_km"].min() - buffer_km, a["node_x_km"].max() + buffer_km]) + x0) * 1000
    ys = (np.array([a["node_y_km"].min() - buffer_km, a["node_y_km"].max() + buffer_km]) + y0) * 1000
    tr = Transformer.from_crs(m["crs"], "EPSG:4326", always_xy=True)
    lon, lat = tr.transform(np.array([xs[0], xs[1], xs[0], xs[1]]), np.array([ys[0], ys[0], ys[1], ys[1]]))
    return float(min(lon)), float(min(lat)), float(max(lon)), float(max(lat))


def to_local_km(net, lon, lat) -> np.ndarray:
    from pyproj import Transformer

    m = net.manifest
    x0, y0 = m["origin_utm_km"]
    tr = Transformer.from_crs("EPSG:4326", m["crs"], always_xy=True)
    x, y = tr.transform(np.asarray(lon, float), np.asarray(lat, float))
    return np.column_stack([np.asarray(x) / 1000.0 - x0, np.asarray(y) / 1000.0 - y0])


# Tabela de categorias do §24.2 (taxonomy.hierarchy nível 1 / nível 2), espelhando as tags do OSM no E42.
COMERCIO_EXTRA = {("lifestyle_services", "personal_or_beauty_service")}
ESCRITORIO_H1 = {
    "corporate_or_business_office", "financial_service", "legal_service", "professional_service",
    "real_estate_service", "media_service", "design_service", "technical_service", "b2b_service",
    "telecommunications_service",
}


def classify(df) -> dict[str, np.ndarray]:
    """Máscaras por categoria do índice, já com os filtros do §24.2 (confiança ≥ 0,5; aberto ou sem situação)."""
    h0 = df["h0"].to_numpy(object)
    h1 = df["h1"].to_numpy(object)

    status = df["operating_status"]
    ok = (df["confidence"].to_numpy(float) >= MIN_CONFIDENCE) & (status.isna() | (status == "open")).to_numpy(bool)
    pair = list(zip(h0, h1, strict=True))
    return {
        "comercio": ok & ((h0 == "shopping") | np.array([p in COMERCIO_EXTRA for p in pair])),
        "alimentacao": ok & (h0 == "food_and_drink"),
        "escritorio": ok & (((h0 == "services_and_business") & np.isin(h1.astype(str), list(ESCRITORIO_H1)))
                            | (h0 == "real_estate_service")),
    }


def counts_near(node_xy: np.ndarray, pts: np.ndarray, radius_km: float = 0.25) -> np.ndarray:
    """Quantos pontos há a até ``radius_km`` de cada cruzamento (a mesma contagem das feições do OSM)."""
    from scipy.spatial import cKDTree

    if not len(pts):
        return np.zeros(len(node_xy), dtype=np.int32)
    return np.array([len(x) for x in cKDTree(pts).query_ball_point(node_xy, radius_km)], dtype=np.int32)


def completeness(osm: np.ndarray, ovt: np.ndarray, min_ovt: int = 10) -> dict:
    """k = mediana de OSM / Overture nos cruzamentos com pelo menos ``min_ovt`` lugares do Overture (§24.2)."""
    m = ovt >= min_ovt
    k = float(np.median(osm[m] / ovt[m])) if m.any() else float("nan")
    return {"k": k, "n_nodes": int(m.sum())}
