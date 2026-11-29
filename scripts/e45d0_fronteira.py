"""E45d0 (PLANO §28.7): a fronteira de Manhattan medida, sem mexer no motor. Só relatório.

    uv run python scripts/e45d0_fronteira.py --gates     # portões: onde as vias principais do OSM cruzam a divisa
    uv run python scripts/e45d0_fronteira.py --balance   # saldo por hora e por dia, ρ, atrasos de retorno, perfil latente
    uv run python scripts/e45d0_fronteira.py --merge     # junta → docs/resultados/e45/e45d0.json

Portões (camada 1, vale para qualquer cidade): onde as pontes e os túneis de via motorway, trunk, primary e
secondary do OSM cruzam a divisa administrativa do município. Cruzamentos a menos de 400 m uns dos outros (as duas mãos de uma ponte) viram um
portão só, ligado ao nó de via principal da rede versionada mais perto (até 2,5 km: a divisa fica no meio do rio, às vezes perto da outra margem). A rede versionada não guarda as
pontes até a divisa (o maior componente fortemente conexo corta os fins de via), por isso o cruzamento vem do OSM.

Saldo (camada 2): viagens da TLC (FHVHV, set/2026) com uma ponta dentro da ilha e a outra fora. "Entram" pela hora do
desembarque, "saem" pela hora do embarque. ρ = (saem − entram) / saem no mês inteiro: a fração dos que saem ocupados
que tem de voltar vazia para o estoque se repetir.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

OUT = Path("docs/resultados/e45")
WORK = Path("outputs/e45d")
PLACE, VERSION = "nyc-manhattan", "f7eb4337a746"
QUERY = "Manhattan, New York County, New York, United States"
MAJOR = ["motorway", "trunk", "primary", "secondary", "motorway_link", "trunk_link", "primary_link"]
MERGE_M, SNAP_M = 400.0, 2500.0
EXCLUDE = "Roosevelt Island Bridge"
# Baixado com curl de um espelho público do Overpass (o principal estava cheio em 29/11/2026), salvo em WORK:
OSM_QUERY = ('[out:json];(way["highway"~"^(motorway|trunk|primary|secondary)(_link)?$"]["bridge"](40.68,-74.06,40.89,-73.89);'
             'way["highway"~"^(motorway|trunk|primary|secondary)(_link)?$"]["tunnel"](40.68,-74.06,40.89,-73.89););out geom tags;')


def _version():
    from urbansim.world.network.store import load_version

    return load_version(PLACE, VERSION)


def gates(osm_json: str) -> dict:
    """Onde as pontes e os túneis de via principal do OSM cruzam a divisa do município."""
    import geopandas as gpd
    import osmnx as ox
    from shapely.geometry import LineString, MultiPoint, Point

    v = _version()
    a = v.arrays
    crs, (x0, y0) = v.manifest["crs"], v.manifest["origin_utm_km"]
    poly = ox.geocode_to_gdf(QUERY).to_crs(crs).geometry.iloc[0]
    ring = poly.boundary
    els = json.loads(Path(osm_json).read_text("utf-8"))["elements"]
    lines = [LineString([(q["lon"], q["lat"]) for q in e["geometry"]]) for e in els if e["type"] == "way"]
    tags = [e.get("tags", {}) for e in els if e["type"] == "way"]
    geo = gpd.GeoSeries(lines, crs=4326).to_crs(crs)
    pts, names, kinds = [], [], []
    for w, t in zip(geo, tags, strict=True):
        x = w.intersection(ring)
        for p in getattr(x, "geoms", [x]):
            if isinstance(p, Point):
                pts.append(p)
                names.append(t.get("name", t.get("highway", "?")))
                kinds.append("tunnel" if "tunnel" in t else "bridge")
    groups: list[list[int]] = []
    for i, p in enumerate(pts):
        for g in groups:
            if min(p.distance(pts[j]) for j in g) < MERGE_M:
                g.append(i)
                break
        else:
            groups.append([i])
    xy = np.column_stack([a["node_x_km"], a["node_y_km"]]) * 1000.0
    major = np.isin(a["edge_highway"], MAJOR)
    on_major = np.zeros(len(xy), bool)
    on_major[a["edge_u"][major]] = True
    on_major[a["edge_v"][major]] = True
    out = []
    for g in groups:
        c = MultiPoint([pts[j] for j in g]).centroid
        cx, cy = c.x - x0 * 1000.0, c.y - y0 * 1000.0
        d = np.hypot(xy[:, 0] - cx, xy[:, 1] - cy)
        d_major = np.where(on_major, d, np.inf)
        node = int(np.argmin(d_major))  # o portão é um nó de via principal da rede
        out.append({"node": node, "x_km": round(cx / 1000, 3), "y_km": round(cy / 1000, 3),
                    "snap_m": round(float(d_major[node]), 1), "crossings": len(g),
                    "kind": sorted(set(kinds[j] for j in g)), "names": sorted(set(names[j] for j in g))[:5]})
    # Roosevelt Island é Manhattan, mas só se liga à rede pela ponte para o Queens: fica fora do maior componente
    # conexo, e o nó mais perto no continente não tem ligação viária com ela.
    out = [q for q in out if q["snap_m"] <= SNAP_M and EXCLUDE not in q["names"]]
    out.sort(key=lambda q: q["y_km"])
    res = {"query": QUERY, "classes": MAJOR, "merge_m": MERGE_M, "snap_m_max": SNAP_M, "n_crossings": len(pts),
           "osm_source": OSM_QUERY, "gates": out}
    print(f"{len(pts)} cruzamentos de via principal com a divisa → {len(out)} portões")
    for q in out:
        print(f"  nó {q['node']:5d} ({q['x_km']:.2f}, {q['y_km']:.2f}) a {q['snap_m']:.0f} m {q['kind']} {q['names']}")
    return res


def _zone_centroids(crs, x0, y0) -> dict[int, tuple[float, float]]:
    import geopandas as gpd

    from urbansim.world import tlc

    folder = tlc.tlc_dir() / "taxi_zones"
    gdf = gpd.read_file(next(folder.rglob("*.shp"))).to_crs(crs)
    c = gdf.geometry.centroid
    return {int(z): (p.x / 1000 - x0, p.y / 1000 - y0) for z, p in zip(gdf["LocationID"], c, strict=True)}


def balance(g: dict) -> dict:
    import pandas as pd
    import pyarrow.dataset as ds

    from urbansim.world import tlc

    D = tlc.tlc_dir()
    lookup = pd.read_csv(D / "taxi_zone_lookup.csv")
    man = set(int(i) for i in lookup.loc[lookup["Borough"] == "Manhattan", "LocationID"])
    boro = dict(zip(lookup["LocationID"].astype(int), lookup["Borough"], strict=True))
    cols = ["request_datetime", "pickup_datetime", "dropoff_datetime", "PULocationID", "DOLocationID", "trip_time"]
    dset = ds.dataset(D / "fhvhv_tripdata_2026-09.parquet")
    f = ds.field("PULocationID").isin(sorted(man)) | ds.field("DOLocationID").isin(sorted(man))
    df = dset.to_table(columns=cols, filter=f).to_pandas()
    pu, do = df["PULocationID"].isin(man), df["DOLocationID"].isin(man)
    arr, dep = df[~pu & do], df[pu & ~do]
    arr = arr[arr["dropoff_datetime"].dt.month == 9]
    dep = dep[dep["pickup_datetime"].dt.month == 9]

    # 1. saldo por dia (todos os dias do mês) e acumulado
    a_d = arr.groupby(arr["dropoff_datetime"].dt.normalize()).size()
    s_d = dep.groupby(dep["pickup_datetime"].dt.normalize()).size()
    days = sorted(set(a_d.index) | set(s_d.index))
    by_day = [{"day": str(d.date()), "weekday": int(d.day_of_week), "enter": int(a_d.get(d, 0)),
               "leave": int(s_d.get(d, 0)), "net": int(a_d.get(d, 0) - s_d.get(d, 0))} for d in days]
    nets = np.array([r["net"] for r in by_day])
    rho = float(-nets.sum() / sum(r["leave"] for r in by_day))
    wk = [r for r in by_day if r["weekday"] < 5 and r["day"] != "2026-09-07"]
    rho_wk = float(-sum(r["net"] for r in wk) / sum(r["leave"] for r in wk))

    # 2. o atraso de retorno: a corrida lá fora mais a volta. A volta da zona z é a duração mediana das corridas que
    # entram na ilha vindas de z (dado, sem supor velocidade; inclui o trecho dentro da ilha, então sobra um pouco).
    v = _version()
    x0, y0 = v.manifest["origin_utm_km"]
    cen = _zone_centroids(v.manifest["crs"], x0, y0)
    gxy = np.array([[q["x_km"], q["y_km"]] for q in g["gates"]])
    dep = dep.assign(boro=dep["DOLocationID"].map(boro))
    back = (arr.groupby("PULocationID")["trip_time"].median() / 60.0).to_dict()
    back_all = float(arr["trip_time"].median() / 60.0)
    back_min = dep["DOLocationID"].map(lambda z: back.get(z, back_all))
    lag = dep["trip_time"] / 60.0 + back_min

    def nearest_gate(z):  # a zona de fora vai ao portão mais perto do seu centróide; sem centróide, sem portão
        if z not in cen:
            return -1
        return int(np.argmin(np.hypot(gxy[:, 0] - cen[z][0], gxy[:, 1] - cen[z][1])))

    gate_of = dep["DOLocationID"].map({z: nearest_gate(z) for z in dep["DOLocationID"].unique()})
    by_boro = {}
    for bname, grp in dep.groupby("boro"):
        lg = lag[grp.index]
        by_boro[bname] = {"share": round(len(grp) / len(dep), 4), "lag_p10": round(float(lg.quantile(0.1)), 1),
                          "lag_p50": round(float(lg.quantile(0.5)), 1), "lag_p90": round(float(lg.quantile(0.9)), 1)}
    gs = gate_of.value_counts(normalize=True).sort_index()
    gate_share = {(g["gates"][k]["names"][0] if k >= 0 else "sem portão (fora de NYC ou zona desconhecida)"): round(float(x), 4)
                  for k, x in gs.items()}

    # 3. perfil latente por hora (dias úteis): retorno com atraso contra o constante, os dois com o mesmo total, que
    # é o que fecha o estoque do dia útil médio
    wkd = lambda t: (t.dt.day_of_week < 5) & (t.dt.normalize() != pd.Timestamp("2026-09-07"))  # noqa: E731
    dw, aw = dep[wkd(dep["pickup_datetime"])], arr[wkd(arr["dropoff_datetime"])]
    n_wk = dw["pickup_datetime"].dt.normalize().nunique()
    enter_h = (aw["dropoff_datetime"].dt.hour.value_counts() / n_wk).reindex(range(24), fill_value=0.0)
    leave_h = (dw["pickup_datetime"].dt.hour.value_counts() / n_wk).reindex(range(24), fill_value=0.0)
    deficit = float(leave_h.sum() - enter_h.sum())
    rho_h = deficit / float(leave_h.sum())
    t_back = dw["pickup_datetime"] + pd.to_timedelta(lag[dw.index], unit="min")
    hour_back = ((t_back - t_back.dt.normalize()).dt.total_seconds() // 3600).astype(int) % 24
    shape = hour_back.value_counts().reindex(range(24), fill_value=0).astype(float)
    prof = shape / shape.sum() * deficit
    const = deficit / 24.0
    hourly = [{"hour": h, "enter_occupied": round(float(enter_h[h]), 1), "leave_occupied": round(float(leave_h[h]), 1),
               "latent_return": round(float(prof[h]), 1), "latent_constant": round(const, 1)} for h in range(24)]
    for key in ("latent_return", "latent_constant"):  # estoque relativo à meia-noite; volta a zero em 24 h
        acc = 0.0
        for r in hourly:
            acc += r["enter_occupied"] + r[key] - r["leave_occupied"]
            r[f"stock_{key}"] = round(acc, 1)
    w16 = [r for r in hourly if 16 <= r["hour"] < 20]
    res = {"month": "2026-09", "rho_month": round(rho, 4), "rho_weekdays_by_day": round(rho_wk, 4),
           "rho_weekday_mean_day": round(rho_h, 4), "weekdays": n_wk, "deficit_per_weekday": round(deficit, 1),
           "return_back_median_min": round(back_all, 1), "by_day": by_day, "by_borough": by_boro,
           "gate_share_leave": gate_share, "hourly_weekday": hourly,
           "window_16_20": {k: round(sum(r[k] for r in w16), 1) for k in
                            ("enter_occupied", "leave_occupied", "latent_return", "latent_constant")}}
    print(f"ρ no mês {rho:.3f}; dias úteis {rho_wk:.3f} (por dia) e {rho_h:.3f} (dia útil médio); déficit {deficit:.0f}/dia")
    print("16h–20h:", res["window_16_20"])
    print(json.dumps(gate_share, indent=1, ensure_ascii=False))
    for r in by_day:
        print(f"  {r['day']} ({r['weekday']}): entram {r['enter']:6d}  saem {r['leave']:6d}  saldo {r['net']:7d}")
    print(json.dumps(by_boro, indent=1, ensure_ascii=False))
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gates", action="store_true")
    ap.add_argument("--balance", action="store_true")
    ap.add_argument("--merge", action="store_true")
    ap.add_argument("--osm-json", default=str(WORK / "osm_crossings.json"), help="resposta do Overpass (OSM_QUERY)")
    a = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    if a.gates:
        (WORK / "gates.json").write_text(json.dumps(gates(a.osm_json), indent=1, ensure_ascii=False), "utf-8")
    if a.balance:
        g = json.loads((WORK / "gates.json").read_text("utf-8"))
        (WORK / "balance.json").write_text(json.dumps(balance(g), indent=1, ensure_ascii=False), "utf-8")
    if a.merge:
        OUT.mkdir(parents=True, exist_ok=True)
        res = {k: json.loads((WORK / f"{k}.json").read_text("utf-8")) for k in ("gates", "balance")}
        (OUT / "e45d0.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), "utf-8")


if __name__ == "__main__":
    main()
