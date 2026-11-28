"""E44o (PLANO §25.3): etapa b, o tempo fixo pela distância de cada viagem, e o §23 refeito com ele preso (3e).

Dois modos:

    uv run python scripts/e44o_fixo.py --stage1          # interceptos por célula dos três distritos (dias ímpares)
    uv run python scripts/e44o_fixo.py --fold Brooklyn --periods tarde --out outputs/e44o/parts/Brooklyn_tarde.json
    uv run python scripts/e44o_fixo.py --merge outputs/e44o/parts   # junta e aplica o critério do §25.3

Em cada dobra e período: a(ū) sai dos interceptos das células dos dois distritos de treino, corrigidos pelas
conversões da rota (c do 3f conjunto da mesma dobra e período, em densidade.json). O estágio 2 ajusta o resto com
a(ū) preso e prevê o distrito deixado de fora (dias pares). Só Nova York.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import e44_atrito as A  # noqa: E402

from urbansim.learn import data as D  # noqa: E402
from urbansim.learn import density as Dn  # noqa: E402
from urbansim.learn import fixed_time as Ft  # noqa: E402
from urbansim.learn import friction as F  # noqa: E402
from urbansim.learn import paths as P  # noqa: E402

OUT = Path("docs/resultados/e44")
CACHE = Path("outputs/e44o")
BOROUGHS = ("Manhattan", "Brooklyn", "Queens")
DECIDES = ("Brooklyn", "Queens")
_CNV = P.COLUMNS.index("conv_cruzando")


def stage1() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    for b in BOROUGHS:
        path = CACHE / f"intercepts_{A.NETS[b]}.parquet"
        if path.exists():
            print(f"{b}: já existe")
            continue
        t0 = time.time()
        trips = Ft.clean_trips(D.load_trips(D.borough(b)))
        cells = Ft.cell_intercepts(trips)
        cells.to_parquet(path)
        print(f"{b}: {len(trips):,} viagens de treino → {len(cells):,} células válidas ({time.time() - t0:.0f} s)",
              flush=True)


def run(folds, periods, out: Path) -> None:
    dens = json.loads((OUT / "densidade.json").read_text(encoding="utf-8"))["folds"]
    cities = {b: A.load_city(b) for b in BOROUGHS}
    icpt = {b: pd.read_parquet(CACHE / f"intercepts_{A.NETS[b]}.parquet") for b in BOROUGHS}
    z = {b: Dn.zone_activity(c["fv"].arrays, c["zmap"]) for b, c in cities.items()}
    res = {"folds": {}}
    for held in folds:
        train_b = [b for b in BOROUGHS if b != held]
        scale = Dn.Scale.from_values([v for b in train_b for v in z[b].values()])
        u_zone = {b: {k: float(scale.u(v)) for k, v in z[b].items()} for b in BOROUGHS}
        u_route = {b: float(np.mean(list(u_zone[b].values()))) for b in BOROUGHS}
        theta0 = np.mean([cities[b]["theta_osm"] for b in train_b], axis=0)
        fold = {"train": train_b, "periods": []}
        for p in periods:
            name = D.PERIOD_NAMES[p]
            t0 = time.time()
            rd = next(r for r in dens[held]["periods"] if r["period"] == name)
            coef3f = np.array(rd["coef_3f_conjunto"], float)
            c_conv = float(coef3f[8])

            def grp(b, split, p=p, u_zone=u_zone, u_route=u_route):
                c = cities[b]["cells"]
                c = c[(c["split"] == split) & (c["period"] == p)].reset_index(drop=True)
                return Dn.Group(cities[b]["designs"]["tag"], c, Dn.cell_u(c, u_zone[b]), u_route[b])

            # estágio 1: interceptos das células de treino, corrigidos pelas conversões da rota do 3f conjunto
            parts = []
            for b in train_b:
                des = cities[b]["designs"]["tag"]
                ic = icpt[b][icpt[b]["period"] == p]
                ic = ic[[(int(x), int(y)) in des.index for x, y in zip(ic["pu"], ic["do"], strict=True)]]
                ic = ic.reset_index(drop=True)
                X = des.features(Dn.route_theta(coef3f, u_route[b]))[des.rows(ic)]
                ic = ic.assign(n_conv=X[:, _CNV], u=Dn.cell_u(ic, u_zone[b]), borough=b)
                parts.append(ic)
            ic = pd.concat(parts, ignore_index=True)
            ic["a_cell"] = ic["alpha"] - ic["n_conv"] * c_conv
            ic["a_cell_rev"] = ic["alpha_rev"] - ic["n_conv"] * c_conv
            a0, a1 = Ft.fit_a_line(ic, ic["u"].to_numpy())
            ok_rev = np.isfinite(ic["a_cell_rev"])
            a0r, a1r = Ft.fit_a_line(ic[ok_rev], ic.loc[ok_rev, "u"].to_numpy(), value="a_cell_rev")

            # estágio 2
            tr = [grp(b, "treino") for b in train_b]
            te = grp(held, "teste")
            m = Ft.fit_fixed_a(tr, theta0, a0, a1)
            pred = Dn.predict(te, m["coef"])
            row = {"period": name, "n_icpt_cells": int(len(ic)),
                   "n_icpt_by_borough": ic.groupby("borough").size().to_dict(),
                   "stage1": {"a0": a0, "a1": a1, "a0_rev": a0r, "a1_rev": a1r, "c_conv_s": c_conv * 60,
                              "median_beta_min_per_km": float(ic["beta"].median()),
                              "median_beta_rev_min_per_km": float(ic["beta_rev"].median())},
                   "3e": F.errors(pred, te.cells),
                   "3e_params": Dn.readable(m["coef"]) | {"plausibility": Dn.plausibility(m["coef"]),
                                                          "train_mse": round(m["train_mse"], 4)},
                   "coef_3e": [float(x) for x in m["coef"]], "history": m["history"]}
            for k in ("3d", "controle1_3f_conjunto", "controle2_fator_treino", "teto_fator_destino"):
                row[k] = rd[k]
            row["3d_params"] = rd["3d_params"]
            row["seconds"] = round(time.time() - t0, 1)
            fold["periods"].append(row)
            e = row["3e"]["tmean"]
            print(f"[{held} · {name}] a0 {a0:.2f} a1 {a1:.2f} (inversa {a0r:.2f} {a1r:.2f}) · "
                  f"3e {e['median_abs_rel_err']:.3f} ({e['short_bias']:+.3f}) · 3d "
                  f"{rd['3d']['tmean']['median_abs_rel_err']:.3f} · {row['3e_params']} · {row['seconds']} s",
                  flush=True)
        res["folds"][held] = fold
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")


def judge(folds: dict) -> dict:
    """Critério de desenvolvimento do §25.3: consistência entre as dobras e não piorar em Brooklyn e Queens."""
    by_period = []
    for name in D.PERIOD_NAMES:
        rows = [next(r for r in folds[b]["periods"] if r["period"] == name) for b in BOROUGHS]
        diff = [r["stage1"]["a1"] - r["stage1"]["a0"] for r in rows]
        a1 = [r["stage1"]["a1"] for r in rows]
        s_ok = all(10 <= r["3e_params"][k] <= 40 for r in rows for k in ("semaforo_s_u0", "semaforo_s_u1"))
        same_sign = len({np.sign(d) for d in diff}) == 1
        by_period.append({"period": name, "same_sign": same_sign, "a1_spread_min": max(a1) - min(a1),
                          "s_plausible": s_ok,
                          "ok": same_sign and max(a1) - min(a1) <= 1.0 and s_ok})
    consist = sum(p["ok"] for p in by_period) >= 4
    worse = {}
    for b in DECIDES:
        worse[b] = sum(r["3e"]["tmean"]["median_abs_rel_err"] > r["3d"]["tmean"]["median_abs_rel_err"] + 0.01
                       for r in folds[b]["periods"])
    not_worse = all(v <= 1 for v in worse.values())
    return {"consistency_by_period": by_period, "consistency": consist, "periods_worse_than_3d": worse,
            "not_worse": not_worse, "pass": consist and not_worse}


def merge(parts: Path, out: Path) -> dict:
    folds: dict = {}
    for f in sorted(parts.glob("*.json")):
        for held, fold in json.loads(f.read_text(encoding="utf-8"))["folds"].items():
            dst = folds.setdefault(held, {"train": fold["train"], "periods": []})
            dst["periods"] += fold["periods"]
    for fold in folds.values():
        fold["periods"].sort(key=lambda r: D.PERIOD_NAMES.index(r["period"]))
    res = {"folds": folds}
    if all(len(folds.get(b, {}).get("periods", [])) == 5 for b in BOROUGHS):
        res["verdict"] = judge(folds)
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage1", action="store_true")
    ap.add_argument("--merge", default=None)
    ap.add_argument("--fold", default=",".join(BOROUGHS))
    ap.add_argument("--periods", default=",".join(D.PERIOD_NAMES))
    ap.add_argument("--out", default=str(OUT / "fixo.json"))
    a = ap.parse_args()
    if a.stage1:
        stage1()
    elif a.merge:
        res = merge(Path(a.merge), Path(a.out))
        print(json.dumps(res.get("verdict"), indent=1, ensure_ascii=False))
    else:
        run(a.fold.split(","), [D.PERIOD_NAMES.index(p) for p in a.periods.split(",")], Path(a.out))


if __name__ == "__main__":
    main()
