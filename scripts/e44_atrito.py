"""E44c (PLANO §21.3): modelo de tempo de viagem pela soma do caminho, ajustado em Manhattan.

Treina nos dias ímpares e testa nos pares (T1), nos níveis 0 a 4 da ablação, e o nível 5 (gradient boosting no
resíduo do melhor nível linear). Com ``--transfer``, aplica os parâmetros de Manhattan, sem reajustar, a
Brooklyn e Queens (T2): teste nos dias pares do destino, contra os controles (fator único e afim) recalibrados
nos dias ímpares do destino.

O nível 4 precisa de outputs/e44/p_signal_<cidade>.npy (rode antes scripts/e44_sinais_embarque.py).

Uso:
    uv run python scripts/e44_atrito.py --periods tarde --levels 0,1,2,3
    uv run python scripts/e44_atrito.py                       # tudo, grava docs/resultados/e44/atrito.json
    uv run python scripts/e44_atrito.py --transfer             # T2 com o modelo gravado
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from urbansim.learn import data as D
from urbansim.learn import friction as F
from urbansim.learn import paths as P
from urbansim.world.network import features as ft
from urbansim.world.network import store

OUT = Path("docs/resultados/e44")
CACHE = Path("outputs/e44")
NETS = {"Manhattan": "nyc-manhattan", "Brooklyn": "nyc-brooklyn", "Queens": "nyc-queens"}
K = 20
RESID_COLS = ("n_comercio_r250", "n_alimentacao_r250", "n_escritorio_r250", "n_estacao_trilhos_r500", "dist_fronteira_km")


def load_city(borough: str) -> dict:
    place = NETS[borough]
    ver = store.list_versions()[place][0]["id"]
    net = store.load_version(place, ver)
    fv = ft.load_features(place, ver)
    zones = D.borough(borough)
    zmap = D.zone_nodes(net, zones)
    sampled = D.sample_zone_nodes(zmap, K)
    cache = CACHE / f"cells_{place}.parquet"
    if cache.exists():
        cells = pd.read_parquet(cache)
    else:
        t0 = time.time()
        trips = D.load_trips(zones)
        cells = D.build_cells(trips)
        CACHE.mkdir(parents=True, exist_ok=True)
        cells.to_parquet(cache)
        print(f"  {borough}: {len(trips):,} viagens → {len(cells):,} células ({time.time() - t0:.0f} s)")
    cells = cells[cells["pu"].isin(sampled) & cells["do"].isin(sampled)].reset_index(drop=True)
    pairs = np.unique(cells[["pu", "do"]].to_numpy(), axis=0)
    designs = {
        "none": F.PairDesign(P.turn_graph_for(net, fv, np.zeros(net.n_nodes)), sampled, pairs),
        "tag": F.PairDesign(P.turn_graph_for(net, fv), sampled, pairs),
    }
    ps = CACHE / f"p_signal_{place}.npy"
    if ps.exists():
        from urbansim.learn import signals as S

        tg_tag = designs["tag"].tg
        p = S.completed_signal(fv, np.load(ps), tg_tag.degree)
        designs["clf"] = F.PairDesign(P.turn_graph_for(net, fv, p), sampled, pairs)
    zfeat = D.zone_means(fv.arrays, zmap, RESID_COLS)
    return {"net": net, "fv": fv, "cells": cells, "designs": designs, "zfeat": zfeat,
            "theta_osm": F.osm_speed_theta(net), "place": place, "zmap": zmap}


def design_for(city: dict, level: int) -> F.PairDesign:
    return city["designs"]["none" if level <= 2 else "tag" if level in (3, 6) else "clf"]


def resid_X(city: dict, cells, pred: np.ndarray) -> np.ndarray:
    zf = city["zfeat"]
    o = np.vstack([np.log1p(zf[int(z)]) for z in cells["pu"]])
    d = np.vstack([np.log1p(zf[int(z)]) for z in cells["do"]])
    return np.column_stack([cells["period"].to_numpy(), np.log(pred), o, d])


def evaluate_levels(city, cells_train, cells_test, periods, levels, fits=None):
    """Ajusta (ou aplica ``fits``) por período e nível. Devolve o resultado e as previsões por nível."""
    out, preds = {}, {lv: (np.zeros(len(cells_train)), np.zeros(len(cells_test))) for lv in levels}
    for p in periods:
        name = D.PERIOD_NAMES[p]
        tr_m = (cells_train["period"] == p).to_numpy()
        te_m = (cells_test["period"] == p).to_numpy()
        train, test = cells_train[tr_m], cells_test[te_m]
        rp = {"n_train_cells": int(tr_m.sum()), "n_test_cells": int(te_m.sum()), "levels": {}}
        pred_f, f = F.single_factor_predict(city["designs"]["tag"], city["theta_osm"], train, test)
        rp["control_single_factor"] = {"factor": round(f, 4), "test": F.errors(pred_f, test)}
        print(f"\n[{name}] treino {tr_m.sum():,} · teste {te_m.sum():,} · fator único {f:.3f}: "
              f"erro {rp['control_single_factor']['test']['tmean']['median_abs_rel_err']:.3f}")
        for lv in levels:
            if lv not in F.LEVEL_GROUPS or (lv in (4, 7) and "clf" not in city["designs"]):
                continue
            t0 = time.time()
            des = design_for(city, lv)
            if fits is None or lv == 0:  # o afim é sempre recalibrado onde é avaliado (é controle)
                fit = F.fit_period(des, train, lv, p, city["theta_osm"])
            else:
                fit = F.fit_from_dict(fits[name]["levels"][str(lv)])
            pr_te = F.predict(des, fit, test)
            pr_tr = F.predict(des, fit, train)
            preds[lv][0][tr_m] = pr_tr
            preds[lv][1][te_m] = pr_te
            used_km = des.features(fit.route_theta())[:, :4].sum(axis=0)
            res = fit.as_dict() | {
                "train": F.errors(pr_tr, train),
                "test": F.errors(pr_te, test),
                "plausibility": F.plausibility(fit.theta, lv, used_km),
                "km_by_class_in_sample": [round(float(x), 1) for x in used_km],
                "seconds": round(time.time() - t0, 1),
            }
            rp["levels"][str(lv)] = res
            e = res["test"]["tmean"]
            print(f"  nível {F.LEVEL_NAMES[lv]}: erro {e['median_abs_rel_err']:.3f} · viés curtas {e['short_bias']} · "
                  f"{res['readable']} · plausível {res['plausibility']['all_ok']} ({res['seconds']} s)")
        out[name] = rp
    return out, preds


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--periods", default=",".join(D.PERIOD_NAMES))
    ap.add_argument("--levels", default="0,1,2,3,6,4,7", help="6 = 3f e 7 = 4f (cruzamentos fundidos)")
    ap.add_argument("--out", default=str(OUT / "atrito.json"))
    ap.add_argument("--transfer", action="store_true")
    ap.add_argument("--fits", default=None, help="junta JSONs por período (vírgulas) e só reaplica + nível 5")
    a = ap.parse_args()
    periods = [D.PERIOD_NAMES.index(p) for p in a.periods.split(",")]
    levels = [int(x) for x in a.levels.split(",")]
    t_all = time.time()

    if a.transfer:
        model = json.loads(Path(a.out).read_text(encoding="utf-8"))
        result = {"source": a.out, "destinations": {}}
        for b in ("Brooklyn", "Queens"):
            try:
                city = load_city(b)
            except (KeyError, IndexError, Exception) as ex:  # rede ou feições ainda não baixadas
                result["destinations"][b] = f"indisponível: {ex}"
                print(f"{b}: indisponível ({ex})")
                continue
            c = city["cells"]
            print(f"\n=== T2 {b}: {len(c):,} células")
            res, _ = evaluate_levels(city, c[c["split"] == "treino"], c[c["split"] == "teste"], periods, levels,
                                     fits=model["periods"])
            result["destinations"][b] = res
        out = Path(a.out).with_name("atrito_transferencia.json")
        out.write_text(json.dumps(result, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
        print(f"\ngravado em {out} ({(time.time() - t_all) / 60:.1f} min)")
        return

    man = load_city("Manhattan")
    c = man["cells"]
    train, test = c[c["split"] == "treino"].reset_index(drop=True), c[c["split"] == "teste"].reset_index(drop=True)
    print(f"Manhattan: {len(c):,} células, {len(man['designs']['tag'].pairs):,} pares de zonas, K = {K}")
    fits = None
    if a.fits:
        fits = {}
        for fpath in a.fits.split(","):
            fits |= json.loads(Path(fpath).read_text(encoding="utf-8"))["periods"]
    res, preds = evaluate_levels(man, train, test, periods, levels, fits=fits)
    if fits is not None:  # guarda o histórico e o tempo de ajuste de cada período
        for name, rp in res.items():
            for lv, r in rp["levels"].items():
                src = fits[name]["levels"].get(lv, {})
                r["history"] = src.get("history", [])
                r["fit_seconds"] = src.get("seconds")
    result = {"K": K, "W_CAP": F.W_CAP, "periods": res,
              "note": "erro relativo mediano por célula (zona, zona, período) contra a média aparada (alvo do "
                      "ajuste) e contra a mediana; viés nas curtas = células com km mediano < 2"}

    # nível 5: gradient boosting no resíduo (log observado / previsto) do melhor nível linear em todo o dia
    if len(periods) == len(D.PERIOD_NAMES):
        from sklearn.ensemble import HistGradientBoostingRegressor

        def overall(lv):
            return F.errors(preds[lv][1], test)["tmean"]["median_abs_rel_err"]

        best = min((lv for lv in levels if lv > 0 and preds[lv][1].any()), key=overall)
        tr_pred, te_pred = preds[best]
        gb = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, early_stopping=True, random_state=0)
        w = np.minimum(train["n"].to_numpy(float), F.W_CAP)
        gb.fit(resid_X(man, train, tr_pred), np.log(train["tmean"].to_numpy() / tr_pred), sample_weight=w)
        te5 = te_pred * np.exp(gb.predict(resid_X(man, test, te_pred)))
        result["level5"] = {"base_level": best, "base_test": F.errors(te_pred, test), "test": F.errors(te5, test),
                            "keeps": overall(best) > F.errors(te5, test)["tmean"]["median_abs_rel_err"]}
        result["overall_test"] = {str(lv): F.errors(preds[lv][1], test) for lv in levels if preds[lv][1].any()}
        result["overall_test"]["single_factor_by_period"] = "ver cada período"
        print(f"\nnível 5 sobre o nível {best}: {result['level5']['test']['tmean']} "
              f"(fica: {result['level5']['keeps']})")
        for lv, e in result["overall_test"].items():
            if isinstance(e, dict):
                print(f"  dia inteiro, nível {lv}: {e['tmean']}")
    result["minutes"] = round((time.time() - t_all) / 60, 1)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(result, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    print(f"\ngravado em {a.out} ({result['minutes']} min)")


if __name__ == "__main__":
    main()
