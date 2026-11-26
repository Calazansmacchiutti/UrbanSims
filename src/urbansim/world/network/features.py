"""Camada 1 do PLANO §20: feições coletáveis em qualquer cidade, por cruzamento (E42).

Regra da metodologia: o grafo de qualquer cidade, inclusive a de teste, só usa dado que se consegue coletar em
qualquer lugar. Aqui esse dado é o OpenStreetMap, baixado com **as mesmas tags e o mesmo código** em todas as
cidades: controle de tráfego (semáforo, pare, preferencial, faixa de pedestre), estacionamento, trilhos, ônibus e
pontos que geram viagem (comércio, alimentação, escritórios, ensino, saúde, hotéis).

As feições ficam versionadas **à parte** da rede: a rede e o id dela não mudam. Estrutura::

    networks/<município>/<id da rede>/feicoes/<id das feições>/feicoes.npz     pontos e contagens por cruzamento
    networks/<município>/<id da rede>/feicoes/<id das feições>/manifesto.json  tags, raios, contagens, hash

O id das feições é o sha256 do conteúdo, como o da rede. Unidades: km, no mesmo referencial da rede (UTM do
manifesto da rede, menos a origem).
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from urbansim.world.network.store import ATTRIBUTION, ID_LEN, NetworkVersion, networks_dir

# Cada feição é um conjunto de tags do OSM (chave -> True para qualquer valor, ou lista de valores aceitos).
# Os grupos são a unidade da ablação do §20 ("quais dados vale a pena coletar").
GROUPS: dict[str, dict[str, dict[str, bool | list[str]]]] = {
    "controle": {
        "semaforo": {"highway": ["traffic_signals"]},
        "pare": {"highway": ["stop"]},
        "preferencial": {"highway": ["give_way"]},
        "faixa_pedestre": {"highway": ["crossing"]},
    },
    "estacionamento": {
        "estacionamento": {"amenity": ["parking"]},
        "entrada_estacionamento": {"amenity": ["parking_entrance"]},
        "meio_fio": {
            "parking:both": True,
            "parking:left": True,
            "parking:right": True,
            "parking:lane:both": True,
            "parking:lane:left": True,
            "parking:lane:right": True,
        },
    },
    "trilhos": {
        "estacao_trilhos": {
            "railway": ["station", "halt", "subway_entrance", "tram_stop"],
            "public_transport": ["station"],
        },
    },
    "onibus": {"ponto_onibus": {"highway": ["bus_stop"]}},
    "comercio": {
        "comercio": {"shop": True},
        "alimentacao": {"amenity": ["restaurant", "cafe", "bar", "fast_food", "pub"]},
    },
    "servicos": {
        "escritorio": {"office": True},
        "ensino": {"amenity": ["school", "university", "college"]},
        "saude": {"amenity": ["hospital", "clinic"]},
        "hotel": {"tourism": ["hotel", "hostel", "motel"]},
    },
}
FEATURES = [f for g in GROUPS.values() for f in g]
CONTROL = set(GROUPS["controle"])
RADIUS_CONTROL_KM = 0.03  # o controle de tráfego pertence ao cruzamento (a consolidação junta nós a 15 m)
RADII_KM = (0.25, 0.5)  # os demais: quantos há em volta do cruzamento
BUFFER_KM = 0.5  # baixa também um pouco além do limite, para os cruzamentos da borda não perderem vizinhos


class FeatureVersionError(Exception):
    """Feições inexistentes ou com conteúdo que não bate com o hash."""


@dataclass(frozen=True)
class FeatureVersion:
    place: str
    network: str
    id: str
    arrays: dict[str, np.ndarray]
    manifest: dict

    def node(self, feature: str, radius_km: float | None = None) -> np.ndarray:
        """Contagem por cruzamento: no raio do controle para as de controle, senão no raio pedido."""
        if feature in CONTROL:
            return self.arrays[f"n_{feature}"]
        return self.arrays[f"n_{feature}_r{int(round((radius_km or RADII_KM[0]) * 1000))}"]


# --- montagem (sem rede: só numpy e scipy) --------------------------------------------------------


def union_tags() -> dict[str, bool | list[str]]:
    """Todas as tags numa consulta só (True vence uma lista)."""
    out: dict[str, bool | list[str]] = {}
    for g in GROUPS.values():
        for tags in g.values():
            for k, v in tags.items():
                if v is True or out.get(k) is True:
                    out[k] = True
                else:
                    out[k] = sorted(set(out.get(k, [])) | set(v))
    return out


def matches(row: dict, tags: dict[str, bool | list[str]]) -> bool:
    """A linha do OSM (tag -> valor) tem alguma das tags da feição?"""
    for k, v in tags.items():
        val = row.get(k)
        if val is None or (isinstance(val, float) and np.isnan(val)):
            continue
        if v is True or str(val) in v:
            return True
    return False


def node_counts(node_xy: np.ndarray, points: dict[str, np.ndarray], inside_xy=None) -> dict[str, np.ndarray]:
    """Contagens por cruzamento: ``n_<feição>`` (controle) e ``n_<feição>_r<metros>`` (as demais)."""
    from scipy.spatial import cKDTree

    tree = cKDTree(node_xy)
    out = {}
    n = len(node_xy)
    for f in FEATURES:
        pts = points[f]
        radii = (RADIUS_CONTROL_KM,) if f in CONTROL else RADII_KM
        for r in radii:
            counts = np.zeros(n, dtype=np.int32)
            if len(pts):
                if f in CONTROL:
                    # cada sinal conta para o cruzamento mais próximo, se estiver a até r dele
                    d, j = tree.query(pts, k=1, distance_upper_bound=r)
                    ok = np.isfinite(d)
                    np.add.at(counts, j[ok], 1)
                else:
                    pt_tree = cKDTree(pts)
                    counts = np.array([len(x) for x in pt_tree.query_ball_point(node_xy, r)], dtype=np.int32)
            key = f"n_{f}" if f in CONTROL else f"n_{f}_r{int(round(r * 1000))}"
            out[key] = counts
    return out


def content_hash(arrays: dict[str, np.ndarray]) -> str:
    h = hashlib.sha256()
    for name in sorted(arrays):
        a = np.ascontiguousarray(arrays[name])
        h.update(f"{name}|{a.dtype.str}|{a.shape}|".encode())
        h.update(a.tobytes())
    return h.hexdigest()


def build_arrays(
    node_xy: np.ndarray,
    points: dict[str, np.ndarray],
    dist_boundary_km: np.ndarray,
    inside: dict | None = None,
) -> dict:
    """``inside[f]``: quais pontos estão dentro do limite (os outros são da folga); sem ela, todos."""
    arrays = {f"pt_{f}": np.asarray(points[f], dtype=np.float64).reshape(-1, 2) for f in FEATURES}
    for f in FEATURES:
        n = len(arrays[f"pt_{f}"])
        arrays[f"in_{f}"] = np.ones(n, dtype=bool) if inside is None else np.asarray(inside[f], dtype=bool)
    arrays.update(node_counts(node_xy, {f: arrays[f"pt_{f}"] for f in FEATURES}))
    arrays["dist_fronteira_km"] = np.asarray(dist_boundary_km, dtype=np.float64)
    return arrays


def save_features(
    net: NetworkVersion, arrays: dict, manifest: dict, root: Path | None = None
) -> FeatureVersion:
    root = root or networks_dir()
    digest = content_hash(arrays)
    fid = digest[:ID_LEN]
    folder = root / net.place / net.id / "feicoes" / fid
    manifest = {
        **manifest,
        "place": net.place,
        "network": net.id,
        "id": fid,
        "sha256": digest,
        "groups": GROUPS,
        "radius_control_km": RADIUS_CONTROL_KM,
        "radii_km": list(RADII_KM),
        "buffer_km": BUFFER_KM,
        "counts_inside": {f: int(arrays[f"in_{f}"].sum()) for f in FEATURES},
        "attribution": ATTRIBUTION,
    }
    if not (folder / "manifesto.json").exists():
        folder.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(folder / "feicoes.npz", **arrays)
        (folder / "manifesto.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    else:
        manifest = json.loads((folder / "manifesto.json").read_text(encoding="utf-8"))
    return FeatureVersion(net.place, net.id, fid, arrays, manifest)


def list_features(place: str, network: str, root: Path | None = None) -> list[str]:
    folder = (root or networks_dir()) / place / network / "feicoes"
    return (
        sorted(p.name for p in folder.iterdir() if (p / "manifesto.json").exists()) if folder.exists() else []
    )


def load_features(
    place: str, network: str, fid: str | None = None, root: Path | None = None
) -> FeatureVersion:
    """Carrega e confere o hash. Sem ``fid``, usa a única versão existente (recusa se houver mais de uma)."""
    root = root or networks_dir()
    known = list_features(place, network, root)
    if fid is None:
        if len(known) != 1:
            raise FeatureVersionError(
                f"{place}/{network}: escolha a versão das feições entre {known or 'nenhuma'}"
            )
        fid = known[0]
    folder = root / place / network / "feicoes" / fid
    if not (folder / "manifesto.json").exists():
        raise FeatureVersionError(
            f"feições {fid} de {place}/{network} não existem; conhecidas: {known or 'nenhuma'}"
        )
    manifest = json.loads((folder / "manifesto.json").read_text(encoding="utf-8"))
    with np.load(folder / "feicoes.npz", allow_pickle=False) as z:
        arrays = {k: z[k] for k in z.files}
    digest = content_hash(arrays)
    if digest[:ID_LEN] != fid or digest != manifest.get("sha256"):
        raise FeatureVersionError(f"o conteúdo das feições {place}/{network}/{fid} não bate com o hash")
    return FeatureVersion(place, network, fid, arrays, manifest)


# --- download (precisa do extra geo: osmnx) --------------------------------------------------------


def fetch_features(net: NetworkVersion, root: Path | None = None) -> FeatureVersion:
    """Baixa as feições da área do município da rede (com folga de ``BUFFER_KM``) e grava a versão."""
    import geopandas as gpd
    import osmnx as ox

    ox.settings.use_cache = True
    ox.settings.cache_folder = os.environ.get(
        "URBANSIM_OSM_CACHE", str(Path.home() / ".cache" / "urbansim" / "osmnx")
    )
    if os.environ.get("URBANSIM_OVERPASS_URL"):
        ox.settings.overpass_url = os.environ["URBANSIM_OVERPASS_URL"]
    m = net.manifest
    crs = m["crs"]
    x0, y0 = m["origin_utm_km"]
    area = ox.geocode_to_gdf(m["query"]).to_crs(crs)
    poly = area.geometry.iloc[0]
    # A área de busca é o limite com folga, simplificado a 100 m: o polígono cheio tem vértices demais para o
    # Overpass (erro 413). A folga e a simplificação só afetam a busca; o que fica dentro do limite é
    # decidido depois, com o polígono exato.
    search_m = poly.buffer(BUFFER_KM * 1000).simplify(100)
    search = gpd.GeoSeries([search_m], crs=crs).to_crs("EPSG:4326").iloc[0]
    rows_total = 0
    points = {}
    # Uma consulta por feição: consultas menores e a classificação sai da própria consulta.
    for g in GROUPS.values():
        for f, tags in g.items():
            try:
                gdf = ox.features_from_polygon(search, tags).to_crs(crs)
            except ox._errors.InsufficientResponseError:
                points[f] = np.zeros((0, 2))
                continue
            rows = gdf.drop(columns="geometry").to_dict("records")
            sel = np.array([matches(r, tags) for r in rows], dtype=bool)
            pts = gdf.geometry.representative_point()[sel]
            points[f] = np.column_stack([pts.x.to_numpy() / 1000.0 - x0, pts.y.to_numpy() / 1000.0 - y0])
            rows_total += int(sel.sum())
    # ordem fixa dos pontos (a ordem do Overpass não é garantida) para o hash não mudar à toa
    points = {f: p[np.lexsort((p[:, 1], p[:, 0]))] if len(p) else p for f, p in points.items()}
    node_xy = np.column_stack([net.arrays["node_x_km"], net.arrays["node_y_km"]])
    from shapely import contains
    from shapely import points as shp_points

    inside = {
        f: contains(poly, shp_points((p[:, 0] + x0) * 1000.0, (p[:, 1] + y0) * 1000.0))
        if len(p)
        else np.zeros(0, bool)
        for f, p in points.items()
    }
    nodes_geo = shp_points((node_xy[:, 0] + x0) * 1000.0, (node_xy[:, 1] + y0) * 1000.0)
    dist = np.asarray(poly.boundary.distance(nodes_geo), dtype=np.float64) / 1000.0
    arrays = build_arrays(node_xy, points, dist, inside)
    manifest = {
        "query": m["query"],
        "created_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "area_km2": round(float(area.area.iloc[0]) / 1e6, 3),
        "software": {"osmnx": ox.__version__, "numpy": np.__version__},
        "osm_rows": rows_total,
    }
    return save_features(net, arrays, manifest, root)


# --- relatório de cobertura -------------------------------------------------------------------------


def coverage(net: NetworkVersion, fv: FeatureVersion) -> dict:
    """Quanto de cada feição existe na cidade: total, por km² e fração de cruzamentos que a têm.

    Para o controle, a fração é sobre os cruzamentos de verdade (3 ou mais vias), não sobre as curvas.
    """
    a, area = fv.arrays, float(fv.manifest["area_km2"])
    u, v = net.arrays["edge_u"], net.arrays["edge_v"]
    n = net.n_nodes
    neighbors = [set() for _ in range(n)]
    for i, j in zip(u.tolist(), v.tolist(), strict=True):
        neighbors[i].add(j)
        neighbors[j].add(i)
    junction = np.array([len(s) >= 3 for s in neighbors])
    out = {
        "place": fv.place,
        "network": fv.network,
        "features": fv.id,
        "area_km2": area,
        "n_nodes": n,
        "n_junctions": int(junction.sum()),
        "rows": {},
    }
    for group, feats in GROUPS.items():
        for f in feats:
            cnt = fv.node(f)
            share = cnt[junction] > 0 if f in CONTROL else cnt > 0
            total = int(a[f"in_{f}"].sum())
            out["rows"][f] = {
                "group": group,
                "total": total,
                "per_km2": round(total / area, 2) if area else None,
                "share_nodes": round(float(share.mean()), 4) if share.size else 0.0,
            }
    return out


def coverage_markdown(rows: list[dict]) -> str:
    """Tabela feição × cidade: total no limite, por km² e fração de cruzamentos que a têm."""
    cities = [r["place"] for r in rows]
    lines = [
        "# Cobertura da camada 1 (feições do OSM) por cidade",
        "",
        "Gerado por `urbansim network coverage` (PLANO §20, E42). Mesmas tags e mesmo código em todas as cidades.",
        "Cada célula: total dentro do limite do município · por km² · fração de cruzamentos que têm a feição",
        "(controle: cruzamento com a feição a até 30 m, entre os cruzamentos de 3 ou mais vias; demais: ao menos",
        "uma a até 250 m do cruzamento).",
        "",
        "| Feição | Grupo | " + " | ".join(cities) + " |",
        "| --- | --- | " + " | ".join("---" for _ in cities) + " |",
        "| área (km²) · cruzamentos | | "
        + " | ".join(
            f"{r['area_km2']:.0f} · {r['n_nodes']:,} ({r['n_junctions']:,} de 3+ vias)" for r in rows
        )
        + " |",
    ]
    for f in FEATURES:
        cells = []
        for r in rows:
            x = r["rows"][f]
            cells.append(f"{x['total']:,} · {x['per_km2']:.1f} · {x['share_nodes'] * 100:.0f}%")
        lines.append(f"| {f} | {rows[0]['rows'][f]['group']} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"
