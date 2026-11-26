"""Versões da rede viária real (E29, PLANO §14.2).

Uma versão é o **conteúdo** da rede limpa (nós, trechos, comprimentos, velocidades, tempos), identificado
pelo sha256 desse conteúdo. Baixar de novo sem mudança no OSM nem na limpeza dá o mesmo id; qualquer
mudança dá um id novo. O cenário aponta para (município, id), e o carregamento confere o hash.

Estrutura no disco::

    networks/
      index.json                      versões por município
      <município>/<id>/rede.npz       os arrays (np.savez_compressed, sem pickle)
      <município>/<id>/manifesto.json de onde veio, como foi limpo, contagens, hash, atribuição ODbL

O conteúdo só depende de numpy para carregar; o osmnx só é preciso para baixar (``fetch_place``).
Unidades: km, km/h, minutos.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

ARRAYS = (
    "node_x_km",
    "node_y_km",
    "node_osmid",
    "edge_u",
    "edge_v",
    "edge_km",
    "edge_speed_kmh",
    "edge_highway",
)
ATTRIBUTION = "© colaboradores do OpenStreetMap, dados sob a licença ODbL (openstreetmap.org/copyright)"
ID_LEN = 12


class NetworkVersionError(Exception):
    """Versão inexistente ou conteúdo que não bate com o hash."""


def networks_dir() -> Path:
    env = os.environ.get("URBANSIM_NETWORKS")
    return Path(env) if env else Path(__file__).resolve().parents[4] / "networks"


def slugify(name: str) -> str:
    """'Cachoeirinha, RS' -> 'cachoeirinha-rs'."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def content_hash(arrays: dict[str, np.ndarray]) -> str:
    """sha256 do conteúdo: nome, tipo, forma e bytes de cada array, em ordem fixa (não do arquivo zip)."""
    h = hashlib.sha256()
    for name in ARRAYS:
        a = np.ascontiguousarray(arrays[name])
        h.update(f"{name}|{a.dtype.str}|{a.shape}|".encode())
        h.update(a.tobytes())
    return h.hexdigest()


@dataclass(frozen=True)
class NetworkVersion:
    place: str  # slug do município
    id: str
    arrays: dict[str, np.ndarray]
    manifest: dict

    @property
    def n_nodes(self) -> int:
        return len(self.arrays["node_x_km"])

    @property
    def n_edges(self) -> int:
        return len(self.arrays["edge_u"])


def _validate(arrays: dict[str, np.ndarray]) -> None:
    missing = [a for a in ARRAYS if a not in arrays]
    if missing:
        raise NetworkVersionError(f"faltam arrays: {missing}")
    n = len(arrays["node_x_km"])
    u, v = arrays["edge_u"], arrays["edge_v"]
    if len(u) and (u.min() < 0 or v.min() < 0 or u.max() >= n or v.max() >= n):
        raise NetworkVersionError("trecho aponta para nó inexistente")
    if (arrays["edge_km"] <= 0).any() or (arrays["edge_speed_kmh"] <= 0).any():
        raise NetworkVersionError("trecho com comprimento ou velocidade não positivos")


def save_version(
    place: str, arrays: dict[str, np.ndarray], manifest: dict, root: Path | None = None
) -> NetworkVersion:
    """Grava a versão (se ainda não existe) e atualiza o índice. Devolve a versão com o id do conteúdo."""
    _validate(arrays)
    root = root or networks_dir()
    slug = slugify(place)
    digest = content_hash(arrays)
    vid = digest[:ID_LEN]
    folder = root / slug / vid
    manifest = {
        **manifest,
        "place": slug,
        "id": vid,
        "sha256": digest,
        "n_nodes": int(len(arrays["node_x_km"])),
        "n_edges": int(len(arrays["edge_u"])),
        "km_total": round(float(arrays["edge_km"].sum()), 3),
        "attribution": ATTRIBUTION,
    }
    if not (folder / "manifesto.json").exists():
        folder.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(folder / "rede.npz", **{k: arrays[k] for k in ARRAYS})
        (folder / "manifesto.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    else:
        manifest = json.loads((folder / "manifesto.json").read_text(encoding="utf-8"))
    _update_index(root, slug, manifest)
    return NetworkVersion(slug, vid, arrays, manifest)


def _update_index(root: Path, slug: str, manifest: dict) -> None:
    path = root / "index.json"
    index = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    entries = index.setdefault(slug, [])
    if not any(e["id"] == manifest["id"] for e in entries):
        entries.append(
            {
                "id": manifest["id"],
                "created_at": manifest.get("created_at"),
                "n_nodes": manifest["n_nodes"],
                "n_edges": manifest["n_edges"],
                "km_total": manifest["km_total"],
                "query": manifest.get("query"),
            }
        )
    path.write_text(json.dumps(index, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")


def load_version(place: str, version: str, root: Path | None = None) -> NetworkVersion:
    """Carrega e confere o hash. Recusa se o conteúdo não bater com o id."""
    root = root or networks_dir()
    slug = slugify(place)
    folder = root / slug / version
    if not (folder / "manifesto.json").exists():
        known = [e["id"] for e in list_versions(root).get(slug, [])]
        raise NetworkVersionError(
            f"versão {version} de '{slug}' não existe em {root}; versões conhecidas: {known or 'nenhuma'}"
        )
    manifest = json.loads((folder / "manifesto.json").read_text(encoding="utf-8"))
    with np.load(folder / "rede.npz", allow_pickle=False) as z:
        arrays = {k: z[k] for k in ARRAYS}
    digest = content_hash(arrays)
    if digest[:ID_LEN] != version or digest != manifest.get("sha256"):
        raise NetworkVersionError(
            f"o conteúdo de {slug}/{version} não bate com o hash (esperado {version}, calculado {digest[:ID_LEN]}): "
            "a rede foi alterada depois de versionada"
        )
    _validate(arrays)
    return NetworkVersion(slug, version, arrays, manifest)


def list_versions(root: Path | None = None) -> dict[str, list[dict]]:
    path = (root or networks_dir()) / "index.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


# --- download e limpeza (precisa do extra geo: osmnx) --------------------------------------------


def arrays_from_graph(G, consolidate_m: float | None = 15.0) -> tuple[dict[str, np.ndarray], dict]:
    """Limpa um grafo do osmnx (não projetado) e o converte nos arrays da versão.

    Passos, registrados no manifesto: maior componente fortemente conexo; velocidades e tempos por trecho
    (osmnx: ``maxspeed`` ou o padrão do tipo de via); projeção UTM; cruzamentos a menos de ``consolidate_m``
    juntos; maior componente forte de novo; trechos paralelos viram o mais rápido.
    """
    import osmnx as ox

    G = ox.truncate.largest_component(G, strongly=True)
    # Ao simplificar, o osmnx guarda atributos de vários trechos como lista montada de um conjunto, e a ordem
    # de um conjunto de textos muda a cada execução do Python. A velocidade é imputada pelo primeiro tipo de via
    # da lista; sem ordenar, a mesma rede daria versões diferentes.
    _sort_list_attributes(G)
    G = ox.add_edge_speeds(G)
    G = ox.add_edge_travel_times(G)
    centroid_lonlat = None
    Gp = ox.project_graph(G)
    if consolidate_m:
        Gp = ox.consolidate_intersections(Gp, tolerance=consolidate_m, rebuild_graph=True, dead_ends=False)
        Gp = ox.truncate.largest_component(Gp, strongly=True)
    nodes = sorted(Gp.nodes)
    pos = {n: i for i, n in enumerate(nodes)}
    xs = np.array([Gp.nodes[n]["x"] for n in nodes]) / 1000.0
    ys = np.array([Gp.nodes[n]["y"] for n in nodes]) / 1000.0
    x0, y0 = float(xs.min()), float(ys.min())
    best: dict[tuple[int, int], tuple[float, float, str]] = {}
    for u, v, d in Gp.edges(data=True):
        if u == v:
            continue
        km = float(d["length"]) / 1000.0
        speed = float(d["speed_kph"])
        hw = d.get("highway", "")
        hw = sorted(hw, key=str)[0] if isinstance(hw, list) else str(hw)
        key = (pos[u], pos[v])
        if km <= 0:
            km = 0.001  # trecho degenerado da consolidação: 1 m
        if key not in best or km / speed < best[key][0] / best[key][1]:
            best[key] = (km, speed, hw)
    keys = sorted(best)
    # id do OSM do cruzamento; −1 quando a consolidação juntou vários (o osmnx guarda a lista).
    osmid = np.array([_single_osmid(Gp.nodes[n], n, consolidate_m) for n in nodes], dtype=np.int64)
    arrays = {
        "node_x_km": xs - x0,
        "node_y_km": ys - y0,
        "node_osmid": osmid,
        "edge_u": np.array([k[0] for k in keys], dtype=np.int32),
        "edge_v": np.array([k[1] for k in keys], dtype=np.int32),
        "edge_km": np.array([best[k][0] for k in keys]),
        "edge_speed_kmh": np.array([best[k][1] for k in keys]),
        "edge_highway": np.array([best[k][2] for k in keys], dtype="U32"),
    }
    info = {
        "crs": str(Gp.graph.get("crs")),
        "origin_utm_km": [x0, y0],
        "cleaning": {
            "network_type": "drive",
            "largest_strong_component": True,
            "consolidate_intersections_m": consolidate_m,
            "speeds": "osmnx add_edge_speeds (maxspeed ou padrão do tipo de via)",
            "parallel_edges": "o mais rápido",
        },
        "centroid_lonlat": centroid_lonlat,
    }
    return arrays, info


def _sort_list_attributes(G) -> None:
    """Ordena os atributos em lista dos trechos (tipo de via, velocidade máxima, nomes...), em texto."""
    for _, _, d in G.edges(data=True):
        for k, val in d.items():
            if isinstance(val, list):
                d[k] = sorted(val, key=str)


def _single_osmid(data: dict, node, consolidated: float | None) -> int:
    if not consolidated:
        return int(node)
    orig = data.get("osmid_original")
    return int(orig) if isinstance(orig, (int, np.integer)) else -1


def fetch_place(
    query: str, place: str, consolidate_m: float | None = 15.0, root: Path | None = None
) -> NetworkVersion:
    """Baixa a rede de carro do município pelo nome (OSM, via osmnx), limpa e grava a versão ``place``."""
    import networkx as nx
    import osmnx as ox

    # O cache bruto do osmnx fica fora do repositório (só a versão limpa vai para o git).
    ox.settings.use_cache = True
    ox.settings.cache_folder = os.environ.get(
        "URBANSIM_OSM_CACHE", str(Path.home() / ".cache" / "urbansim" / "osmnx")
    )
    # Servidor do Overpass: o público (overpass-api.de) às vezes não responde; dá para trocar por um espelho.
    if os.environ.get("URBANSIM_OVERPASS_URL"):
        ox.settings.overpass_url = os.environ["URBANSIM_OVERPASS_URL"]
    gdf = ox.geocode_to_gdf(query)
    row = gdf.iloc[0]
    G = ox.graph_from_place(query, network_type="drive", simplify=True)
    arrays, info = arrays_from_graph(G, consolidate_m)
    proj = ox.projection.project_gdf(gdf)
    c = proj.geometry.iloc[0].centroid
    x0, y0 = info["origin_utm_km"]
    manifest = {
        "query": query,
        "osm_display_name": str(row.get("display_name", "")),
        "area_km2": round(float(proj.area.iloc[0]) / 1e6, 3),
        "centroid_km": [round(c.x / 1000.0 - x0, 4), round(c.y / 1000.0 - y0, 4)],
        "created_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "software": {"osmnx": ox.__version__, "networkx": nx.__version__, "numpy": np.__version__},
        **info,
    }
    return save_version(place, arrays, manifest, root)
