"""E44n (PLANO §25.2): etapa a, perfil de verossimilhança do 3d e diagnóstico de rota.

Para cada dobra e período do §23: uma rota com os coeficientes finais do 3d (sem refazer o ponto fixo), a matriz
de projeto do treino, e sobre ela

- o perfil de a₀, a₁, s₀ e s₁ (faixa de 1% e quanto cobre da faixa plausível);
- a crista (combinação menos determinada do bloco s₀, s₁, a₀, a₁);
- o erro no distrito deixado de fora ao longo de cada perfil (só reportado);
- a razão de desvio (distância da TLC / distância da rota) das células de treino, com o ū de cada uma.

Só camada 1 e viagens de Nova York (camada 2). Uso:

    uv run python scripts/e44n_perfil.py --fold Brooklyn --periods tarde --out outputs/e44n/Brooklyn_tarde.json
    uv run python scripts/e44n_perfil.py --merge outputs/e44n/parts   # junta, aplica o critério, grava perfil.json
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
from urbansim.learn import profile as Pr  # noqa: E402

OUT = Path("docs/resultados/e44")
BOROUGHS = ("Manhattan", "Brooklyn", "Queens")


def run(folds: list[str], periods: list[int], out: Path) -> None:
    dens = json.loads((OUT / "densidade.json").read_text(encoding="utf-8"))["folds"]
    cities = {b: A.load_city(b) for b in BOROUGHS}
    z = {b: Dn.zone_activity(c["fv"].arrays, c["zmap"]) for b, c in cities.items()}
    res = {"folds": {}}
    for held in folds:
        train_b = [b for b in BOROUGHS if b != held]
        scale = Dn.Scale.from_values([v for b in train_b for v in z[b].values()])
        u_zone = {b: {k: float(scale.u(v)) for k, v in z[b].items()} for b in BOROUGHS}
        u_route = {b: float(np.mean(list(u_zone[b].values()))) for b in BOROUGHS}
        fold = {"train": train_b, "periods": []}
        for p in periods:
            name = D.PERIOD_NAMES[p]
            t0 = time.time()
            row_dens = next(r for r in dens[held]["periods"] if r["period"] == name)
            coef = np.array(row_dens["coef_3d"], float)

            def grp(b, split, p=p, u_zone=u_zone, u_route=u_route):
                c = cities[b]["cells"]
                c = c[(c["split"] == split) & (c["period"] == p)].reset_index(drop=True)
                return Dn.Group(cities[b]["designs"]["tag"], c, Dn.cell_u(c, u_zone[b]), u_route[b])

            tr = [grp(b, "treino") for b in train_b]
            te = grp(held, "teste")
            Z = np.vstack([g.stack(coef, True) for g in tr])
            y = np.concatenate([g.cells["tmean"].to_numpy(float) for g in tr])
            w = np.concatenate([np.minimum(g.cells["n"].to_numpy(float), F.W_CAP) for g in tr])
            Zte = te.stack(coef, True)

            opt = Pr.solve_fixed(Z, y, w)
            m0 = Pr.wmse(Z, y, w, opt)
            row = {"period": name, "n_train_cells": int(len(y)), "n_test_cells": int(len(te.cells)),
                   "mse_opt": m0, "coef_opt": [float(x) for x in opt],
                   "readable_opt": Dn.readable(opt),
                   "test_err_opt": F.errors(Zte @ opt, te.cells)["tmean"]["median_abs_rel_err"],
                   "profiles": {}, "ridge": Pr.ridge(Z, w)}
            for k, j in Pr.IDX.items():
                grid = Pr.GRID[k]
                mse, coefs = Pr.profile(Z, y, w, j, grid)
                b = Pr.band(grid, mse, m0)
                test_err = [F.errors(Zte @ c, te.cells)["tmean"]["median_abs_rel_err"] for c in coefs]
                inside = [e for e, m in zip(test_err, mse, strict=True) if m <= 1.01 * m0]
                row["profiles"][k] = {
                    "grid": [float(v) for v in grid], "mse_rel": [float(m / m0) for m in mse],
                    "band": b, "coverage": round(Pr.coverage(b, Pr.PLAUSIBLE[k]), 3),
                    "not_identified": Pr.coverage(b, Pr.PLAUSIBLE[k]) > 0.5,
                    "test_err": test_err,
                    "test_err_in_band": [min(inside), max(inside)] if inside else None,
                }
            det_u, det_r = [], []
            for g in tr:
                X = g.design.features(Dn.route_theta(coef, g.u_route))[g.design.rows(g.cells)]
                det_u += [float(x) for x in g.u]
                det_r += [float(x) for x in g.cells["km_med"].to_numpy(float) / X[:, :4].sum(axis=1)]
            row["detour"] = {"u": det_u, "ratio": det_r}
            row["seconds"] = round(time.time() - t0, 1)
            fold["periods"].append(row)
            print(f"[{held} · {name}] " + " · ".join(
                f"{k} faixa {v['band']} cob {v['coverage']}" for k, v in row["profiles"].items())
                + f" · crista {row['ridge']['weakest']} · {row['seconds']} s", flush=True)
        res["folds"][held] = fold
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, default=float), encoding="utf-8")


def merge(parts: Path, out: Path) -> dict:
    """Junta as partes e aplica o critério do §25.2 (3 de 5 períodos por dobra; basta uma dobra)."""
    folds: dict[str, list] = {}
    for f in sorted(parts.glob("*.json")):
        for held, fold in json.loads(f.read_text(encoding="utf-8"))["folds"].items():
            folds.setdefault(held, []).extend(fold["periods"])
    res = {"folds": {}, "criteria": "§25.2"}
    for held, rows in folds.items():
        rows.sort(key=lambda r: D.PERIOD_NAMES.index(r["period"]))
        u = np.concatenate([r["detour"]["u"] for r in rows])
        ratio = np.concatenate([r["detour"]["ratio"] for r in rows])
        for r in rows:
            r.pop("detour")
        det = Pr.detour_terciles(u, ratio)
        ni = {k: sum(r["profiles"][k]["not_identified"] for r in rows) for k in Pr.IDX}
        res["folds"][held] = {
            "periods": rows, "detour": det,
            "not_identified_periods": ni,
            "not_identified": {k: v >= 3 for k, v in ni.items()},
            "detour_trigger": abs(det["diff_top_minus_bottom"]) > 0.10,
        }
    if len(res["folds"]) == len(BOROUGHS) and all(len(f["periods"]) == 5 for f in res["folds"].values()):
        res["not_identified"] = {k: any(f["not_identified"][k] for f in res["folds"].values()) for k in Pr.IDX}
        res["trigger_d"] = sum(f["detour_trigger"] for f in res["folds"].values()) >= 2
    out.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--merge", default=None)
    ap.add_argument("--fold", default=",".join(BOROUGHS))
    ap.add_argument("--periods", default=",".join(D.PERIOD_NAMES))
    ap.add_argument("--out", default=str(OUT / "perfil.json"))
    a = ap.parse_args()
    if a.merge:
        res = merge(Path(a.merge), Path(a.out))
        for held, f in res["folds"].items():
            print(held, f["not_identified_periods"], "desvio", round(f["detour"]["diff_top_minus_bottom"], 3),
                  f["detour"]["median_ratio"])
        print("não identificado:", res.get("not_identified"), "· aciona d:", res.get("trigger_d"))
        return
    run(a.fold.split(","), [D.PERIOD_NAMES.index(p) for p in a.periods.split(",")], Path(a.out))


if __name__ == "__main__":
    main()
