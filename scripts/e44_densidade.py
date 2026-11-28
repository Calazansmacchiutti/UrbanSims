"""E44k (PLANO §23): atrito dependente da atividade da zona, deixando um distrito de fora.

Três dobras (Manhattan, Brooklyn, Queens; Manhattan fora é extrapolação, só reportada). Em cada dobra e período:

- 3d: o nível com densidade, ajustado nos dias ímpares dos dois distritos de treino juntos;
- controle 1: o mesmo ajuste conjunto sem densidade (3f conjunto);
- controle 2: fator único sobre o fluxo livre do OSM, com f das células dos distritos de treino;
- referência: o 3f só de Manhattan (atrito.json), nas dobras de Brooklyn e Queens;
- teto: fator único recalibrado nas viagens do distrito deixado de fora.

Teste nos dias pares do distrito deixado de fora. Grava docs/resultados/e44/densidade.json.

Uso: uv run python scripts/e44_densidade.py [--fold Brooklyn] [--periods tarde] [--out ...]
     uv run python scripts/e44_densidade.py --merge outputs/e44/dens   # junta e julga
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import e44_atrito as A  # noqa: E402

from urbansim.learn import data as D  # noqa: E402
from urbansim.learn import density as Dn  # noqa: E402
from urbansim.learn import friction as F  # noqa: E402

OUT = Path("docs/resultados/e44")
BOROUGHS = ("Manhattan", "Brooklyn", "Queens")
DECIDES = ("Brooklyn", "Queens")


def judge(rows: list[dict]) -> dict:
    ok = []
    for r in rows:
        e = r["3d"]["tmean"]
        ok.append(e["median_abs_rel_err"] <= 0.15 and abs(e["short_bias"]) <= 0.10
                  and e["median_abs_rel_err"] < r["controle1_3f_conjunto"]["tmean"]["median_abs_rel_err"]
                  and e["median_abs_rel_err"] < r["controle2_fator_treino"]["tmean"]["median_abs_rel_err"])
    return {"periods_ok": int(sum(ok)), "by_period": ok, "pass": sum(ok) >= 4}


def free_time(city, cells):
    des = city["designs"]["tag"]
    return (des.features(city["theta_osm"]) @ city["theta_osm"])[des.rows(cells)]


def merge(parts_dir: Path, out_path: Path) -> dict:
    """Junta as saídas por dobra e período (rodadas em paralelo) e aplica o critério do §23.4."""
    res = {"folds": {}}
    for f in sorted(parts_dir.glob("*.json")):
        part = json.loads(f.read_text(encoding="utf-8"))
        res.setdefault("activity_zone_p10_p50_p90", part.get("activity_zone_p10_p50_p90"))
        for held, fold in part["folds"].items():
            dst = res["folds"].setdefault(held, {k: v for k, v in fold.items() if k != "periods"} | {"periods": []})
            dst["periods"] += fold["periods"]
    for held, fold in res["folds"].items():
        fold["periods"].sort(key=lambda r: D.PERIOD_NAMES.index(r["period"]))
        if len(fold["periods"]) == len(D.PERIOD_NAMES):
            fold["verdict"] = judge(fold["periods"])
            fold["decides"] = held in DECIDES
    if all("verdict" in res["folds"].get(b, {}) for b in DECIDES):
        res["pass"] = all(res["folds"][b]["verdict"]["pass"] for b in DECIDES)
    out_path.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--merge", default=None, help="pasta com as saídas por dobra e período; só junta e julga")
    ap.add_argument("--fold", default=",".join(BOROUGHS))
    ap.add_argument("--periods", default=",".join(D.PERIOD_NAMES))
    ap.add_argument("--out", default=str(OUT / "densidade.json"))
    a = ap.parse_args()
    if a.merge:
        res = merge(Path(a.merge), Path(a.out))
        for held, fold in res["folds"].items():
            print(held, fold.get("verdict"))
        print("passa:", res.get("pass"))
        return
    folds = a.fold.split(",")
    periods = [D.PERIOD_NAMES.index(p) for p in a.periods.split(",")]
    t_all = time.time()

    cities = {b: A.load_city(b) for b in BOROUGHS}
    z = {b: Dn.zone_activity(c["fv"].arrays, c["zmap"]) for b, c in cities.items()}
    man_model = json.loads((OUT / "atrito.json").read_text(encoding="utf-8"))["periods"]
    out_path = Path(a.out)
    res = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {"folds": {}}
    res["activity_zone_p10_p50_p90"] = {b: [round(float(x), 3) for x in np.percentile(list(v.values()), [10, 50, 90])]
                                        for b, v in z.items()}

    for held in folds:
        train_b = [b for b in BOROUGHS if b != held]
        scale = Dn.Scale.from_values([v for b in train_b for v in z[b].values()])
        u_zone = {b: {k: float(scale.u(v)) for k, v in z[b].items()} for b in BOROUGHS}
        u_route = {b: float(np.mean(list(u_zone[b].values()))) for b in BOROUGHS}
        theta0 = np.mean([cities[b]["theta_osm"] for b in train_b], axis=0)
        fold = {"train": train_b, "scale": {"lo": scale.lo, "hi": scale.hi},
                "u_route": {b: round(u_route[b], 3) for b in BOROUGHS}, "periods": []}
        print(f"\n=== {held} fora · treino {train_b} · escala p10 {scale.lo:.2f}, p90 {scale.hi:.2f} · "
              f"ū médio {fold['u_route']}")
        for p in periods:
            name = D.PERIOD_NAMES[p]
            t0 = time.time()

            def cells_of(b, split, p=p):
                c = cities[b]["cells"]
                return c[(c["split"] == split) & (c["period"] == p)].reset_index(drop=True)

            def grp(b, split, u_zone=u_zone, u_route=u_route):
                c = cells_of(b, split)
                return Dn.Group(cities[b]["designs"]["tag"], c, Dn.cell_u(c, u_zone[b]), u_route[b])

            tr = [grp(b, "treino") for b in train_b]
            te = grp(held, "teste")
            m3d = Dn.fit(tr, theta0, density=True)
            m3f = Dn.fit(tr, theta0, density=False)
            # controle 2: f das células de treino dos dois distritos (mediana de livre / observado)
            ratio = np.concatenate([free_time(cities[b], g.cells) / g.cells["tmean"].to_numpy(float)
                                    for b, g in zip(train_b, tr, strict=True)])
            f_tr = float(np.median(ratio))
            preds = {
                "3d": Dn.predict(te, m3d["coef"]),
                "controle1_3f_conjunto": Dn.predict(te, m3f["coef"]),
                "controle2_fator_treino": free_time(cities[held], te.cells) / f_tr,
            }
            ceil, f_dest = F.single_factor_predict(cities[held]["designs"]["tag"], cities[held]["theta_osm"],
                                                   cells_of(held, "treino"), te.cells)
            preds["teto_fator_destino"] = ceil
            if held != "Manhattan":
                fit = F.fit_from_dict(man_model[name]["levels"]["6"])
                preds["referencia_3f_manhattan"] = F.predict(cities[held]["designs"]["tag"], fit, te.cells)
            row = {"period": name, "n_test_cells": int(len(te.cells)),
                   "n_train_cells": int(sum(len(g.cells) for g in tr)),
                   "f_train": round(f_tr, 4), "f_dest": round(f_dest, 4)}
            row |= {k: F.errors(v, te.cells) for k, v in preds.items()}
            row["3d_params"] = Dn.readable(m3d["coef"]) | {"plausibility": Dn.plausibility(m3d["coef"]),
                                                            "train_mse": round(m3d["train_mse"], 4)}
            row["3f_conjunto_params"] = Dn.readable(m3f["coef"]) | {"train_mse": round(m3f["train_mse"], 4)}
            row["coef_3d"] = [float(x) for x in m3d["coef"]]
            row["coef_3f_conjunto"] = [float(x) for x in m3f["coef"]]
            row["history_3d"] = m3d["history"]
            row["seconds"] = round(time.time() - t0, 1)
            fold["periods"].append(row)
            print(f"[{held} · {name}] " + " · ".join(
                f"{k} {row[k]['tmean']['median_abs_rel_err']:.3f} ({row[k]['tmean']['short_bias']:+.3f})"
                for k in preds) + f" · {row['seconds']} s")
            print(f"   3d: {row['3d_params']}")
        if len(periods) == len(D.PERIOD_NAMES):
            fold["verdict"] = judge(fold["periods"])
            fold["decides"] = held in DECIDES
            print(f"  → {held}: {fold['verdict']}")
        res["folds"][held] = fold
        out_path.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    done = [b for b in DECIDES if "verdict" in res["folds"].get(b, {})]
    if len(done) == len(DECIDES):
        res["pass"] = all(res["folds"][b]["verdict"]["pass"] for b in DECIDES)
        print(f"\nE44k passa: {res['pass']}")
    res["minutes_last_run"] = round((time.time() - t_all) / 60, 1)
    out_path.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    print(f"gravado em {out_path} ({res['minutes_last_run']} min)")


if __name__ == "__main__":
    main()
