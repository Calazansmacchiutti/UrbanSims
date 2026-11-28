"""E44l, passo E (PLANO §24.2): o índice de atividade do OSM transfere? Conferência com o Overture Places (T6).

Para cada cidade: baixa o Overture no retângulo da rede (com cache), aplica a tabela de categorias e os filtros
do §24.2, conta os lugares a até 250 m de cada cruzamento e compara com a mesma contagem do OSM (feições do E42).

- Nova York (Manhattan, Brooklyn, Queens): correlação entre z_OSM e z_Overture nas zonas da TLC (critério ≥ 0,8)
  e a razão de completude k_NY;
- Chicago, Westminster e Cachoeirinha: k de cada uma contra k_NY (critério |k / k_NY − 1| ≤ 0,25).

Só camada 1: nenhuma viagem é lida. Grava docs/resultados/e44/overture_t6.json.

Uso: uv run python scripts/e44_overture.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from urbansim.learn import data as D
from urbansim.world import overture as O
from urbansim.world.network import features as ft
from urbansim.world.network import store

OUT = Path("docs/resultados/e44")
NYC = {"Manhattan": "nyc-manhattan", "Brooklyn": "nyc-brooklyn", "Queens": "nyc-queens"}
DEST = ("chicago-il", "london-westminster", "cachoeirinha-rs")
CATS = O.CATEGORIES


def city_counts(place: str) -> dict:
    ver = store.list_versions()[place][0]["id"]
    net = store.load_version(place, ver)
    fv = ft.load_features(place, ver)
    node_xy = np.column_stack([net.arrays["node_x_km"], net.arrays["node_y_km"]])
    df = O.fetch_places(O.bbox_of(net), place)
    masks = O.classify(df)
    xy = O.to_local_km(net, df["lon"].to_numpy(), df["lat"].to_numpy())
    osm = {c: fv.arrays[f"n_{c}_r250"].astype(float) for c in CATS}
    ovt = {c: O.counts_near(node_xy, xy[masks[c]]).astype(float) for c in CATS}
    osm["total"] = sum(osm[c] for c in CATS)
    ovt["total"] = sum(ovt[c] for c in CATS)
    summary = {
        "n_places_bbox": int(len(df)),
        "n_places_kept": {c: int(masks[c].sum()) for c in CATS},
        "n_nodes": int(len(node_xy)),
        "median_per_node_r250": {"osm": {c: float(np.median(osm[c])) for c in (*CATS, "total")},
                                 "overture": {c: float(np.median(ovt[c])) for c in (*CATS, "total")}},
        "k": O.completeness(osm["total"], ovt["total"]),
        "k_by_category": {c: O.completeness(osm[c], ovt[c]) for c in CATS},
    }
    return {"net": net, "osm": osm, "ovt": ovt, "summary": summary}


def main() -> None:
    res = {"release": O.RELEASE, "attribution": O.ATTRIBUTION, "cities": {}}
    zs_osm, zs_ovt, all_osm, all_ovt, by_borough = [], [], [], [], {}
    for b, place in NYC.items():
        c = city_counts(place)
        zmap = D.zone_nodes(c["net"], D.borough(b))
        zo = np.array([np.log1p(c["osm"]["total"][n].mean()) for n in zmap.values()])
        zv = np.array([np.log1p(c["ovt"]["total"][n].mean()) for n in zmap.values()])
        zs_osm.append(zo)
        zs_ovt.append(zv)
        by_borough[b] = round(float(np.corrcoef(zo, zv)[0, 1]), 3)
        all_osm.append(c["osm"]["total"])
        all_ovt.append(c["ovt"]["total"])
        res["cities"][place] = c["summary"] | {"zone_corr": by_borough[b], "n_zones": int(len(zmap))}
        print(f"{b}: {c['summary']['k']} · corr zonas {by_borough[b]} · mediana/cruz. {c['summary']['median_per_node_r250']}")
    corr = float(np.corrcoef(np.concatenate(zs_osm), np.concatenate(zs_ovt))[0, 1])
    k_ny = O.completeness(np.concatenate(all_osm), np.concatenate(all_ovt))
    res["nyc"] = {"zone_corr_pooled": round(corr, 3), "n_zones": int(sum(len(z) for z in zs_osm)), "k": k_ny,
                  "corr_ok": corr >= 0.8}
    print(f"Nova York: correlação {corr:.3f} (≥ 0,8: {corr >= 0.8}) · k {k_ny}")
    for place in DEST:
        c = city_counts(place)
        ratio = c["summary"]["k"]["k"] / k_ny["k"]
        res["cities"][place] = c["summary"] | {"k_over_k_ny": round(ratio, 3), "pass": abs(ratio - 1) <= 0.25}
        print(f"{place}: {c['summary']['k']} · k/k_NY {ratio:.3f} · passa {abs(ratio - 1) <= 0.25} · "
              f"mediana/cruz. {c['summary']['median_per_node_r250']}")
    (OUT / "overture_t6.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
