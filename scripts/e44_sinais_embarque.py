"""E44d (PLANO §21.4 e §21.5): classificador de semáforo (T5) e tempo de embarque (T4).

Semáforo: treina em Manhattan (validação cruzada espacial para o limiar), testa em Brooklyn contra a tag do OSM
(T5) e contra a regra "grau ≥ 4 e via arterial". Checagens que não são critério: Queens (se já baixado), a
contagem prevista em Chicago contra a oficial (2.834 a 3.035 cruzamentos) e contra a tag do OSM de Chicago, e
quanto o classificador completaria em Westminster e Cachoeirinha. Grava a probabilidade por cruzamento de cada
cidade em outputs/e44/p_signal_<cidade>.npy (entrada do nível 4 do modelo 1).

Embarque: regressão quantílica em Manhattan, aplicada sem reajuste às zonas de Brooklyn (T4).

Uso: uv run python scripts/e44_sinais_embarque.py [--only sinais|embarque]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from urbansim.learn import boarding as B
from urbansim.learn import data as D
from urbansim.learn import signals as S
from urbansim.world.network import features as ft
from urbansim.world.network import store

OUT = Path("docs/resultados/e44")
CACHE = Path("outputs/e44")
CHICAGO_OFFICIAL = (2834, 3035)


def city(place: str):
    vers = store.list_versions().get(place)
    if not vers:
        return None
    ver = vers[0]["id"]
    if not ft.list_features(place, ver):
        return None
    return store.load_version(place, ver), ft.load_features(place, ver)


def run_signals() -> dict:
    res: dict = {"variants": {}}
    man = city("nyc-manhattan")
    xy = np.column_stack([man[0].arrays["node_x_km"], man[0].arrays["node_y_km"]])
    folds = S.spatial_folds(xy)
    others = {p: city(p) for p in ("nyc-brooklyn", "nyc-queens", "chicago-il", "london-westminster", "cachoeirinha-rs")}
    for variant in S.VARIANTS:
        X, names = S.node_features(*man, variant)
        y = S.labels(man[1])
        inter = X[:, 0] >= 3
        prob_cv = np.zeros(len(y))
        prob_cv[inter] = S.cross_validated(X[inter], y[inter], folds[inter])
        thr = S.choose_threshold(y[inter], prob_cv[inter])
        model = S.make_model().fit(X[inter], y[inter])
        r = {
            "features": names,
            "threshold": round(thr, 3),
            "manhattan_cv": S.precision_recall(y[inter], (prob_cv[inter] >= thr).astype(int)),
            "manhattan_rule": S.precision_recall(y[inter], S.rule_baseline(X[inter])),
            "cities": {},
        }
        for place, c in others.items():
            if c is None:
                r["cities"][place] = "sem feições ainda"
                continue
            Xc, _ = S.node_features(*c, variant)
            yc = S.labels(c[1])
            ic = Xc[:, 0] >= 3
            prob = np.zeros(len(yc))
            prob[ic] = model.predict_proba(Xc[ic])[:, 1]
            pred = (prob >= thr).astype(int)
            r["cities"][place] = {
                "vs_osm_tag": S.precision_recall(yc[ic], pred[ic]),
                "rule_vs_osm_tag": S.precision_recall(yc[ic], S.rule_baseline(Xc[ic])),
                "predicted_signalized": int(pred[ic].sum()),
                "expected_signalized": round(float(prob[ic].sum()), 1),
                "tagged_signalized": int(yc[ic].sum()),
                "intersections": int(ic.sum()),
            }
            if variant == "com_poi":
                CACHE.mkdir(parents=True, exist_ok=True)
                np.save(CACHE / f"p_signal_{place}.npy", prob)
        if others["chicago-il"] is not None:
            r["chicago_official_check"] = {
                "official_range": CHICAGO_OFFICIAL,
                "predicted": r["cities"]["chicago-il"]["predicted_signalized"],
            }
        if variant == "com_poi":  # Manhattan: a probabilidade fora da dobra (o nível 4 não vê o próprio rótulo)
            np.save(CACHE / "p_signal_nyc-manhattan.npy", prob_cv)
        res["variants"][variant] = r
        b = r["cities"].get("nyc-brooklyn")
        print(f"[{variant}] limiar {thr:.2f} · Manhattan CV {r['manhattan_cv']} · regra {r['manhattan_rule']}")
        if isinstance(b, dict):
            print(f"   T5 Brooklyn: {b['vs_osm_tag']} · regra {b['rule_vs_osm_tag']}")
        for place, cr in r["cities"].items():
            if isinstance(cr, dict):
                print(f"   {place}: previstos {cr['predicted_signalized']} · tag {cr['tagged_signalized']} "
                      f"· cruzamentos {cr['intersections']}")
    return res


def run_signals_pooled() -> dict:
    """Exploratório (não é o T5 registrado): treina em Manhattan + Brooklyn, testa em Queens."""
    man, bk, qn = city("nyc-manhattan"), city("nyc-brooklyn"), city("nyc-queens")
    if bk is None or qn is None:
        return {"status": "Brooklyn ou Queens sem feições ainda"}
    res = {"note": "exploratório: treino Manhattan + Brooklyn, teste Queens; não substitui o T5"}
    for variant in S.VARIANTS:
        Xs, ys, fs = [], [], []
        for k, c in enumerate((man, bk)):
            X, _ = S.node_features(*c, variant)
            m = X[:, 0] >= 3
            Xs.append(X[m])
            ys.append(S.labels(c[1])[m])
            fs.append(np.full(m.sum(), k))  # dobra = cidade: o limiar sai de prever uma cidade com a outra
        X, y, folds = np.vstack(Xs), np.concatenate(ys), np.concatenate(fs)
        thr = S.choose_threshold(y, S.cross_validated(X, y, folds))
        model = S.make_model().fit(X, y)
        Xq, _ = S.node_features(*qn, variant)
        mq = Xq[:, 0] >= 3
        prob = model.predict_proba(Xq[mq])[:, 1]
        yq = S.labels(qn[1])[mq]
        r = {"threshold": round(thr, 3), "queens": S.precision_recall(yq, (prob >= thr).astype(int)),
             "queens_rule": S.precision_recall(yq, S.rule_baseline(Xq[mq]))}
        res[variant] = r
        print(f"[pooled {variant}] limiar {thr:.2f} · Queens {r['queens']} · regra {r['queens_rule']}")
    return res


def run_boarding() -> dict:
    man_net, man_fv = city("nyc-manhattan")
    zones = D.borough("Manhattan")
    all_zones = set(range(1, 266))
    zmap = D.zone_nodes(man_net, zones)
    zf = B.zone_table(man_net, man_fv, zmap)
    trips, info = B.clean(D.load_trips(zones, all_zones))
    trips = trips[trips["PULocationID"].isin(zf)]
    companies = sorted(trips["hvfhs_license_num"].unique())
    shares = trips["hvfhs_license_num"].value_counts(normalize=True).reindex(companies).to_numpy()
    train, test = trips[trips["odd"]], trips[~trips["odd"]]
    models = B.fit(train, zf, companies)
    res: dict = {"clean": info, "companies": dict(zip(companies, np.round(shares, 4).tolist(), strict=True)),
                 "coef": {q: np.round(m.coef_, 4).tolist() + [round(float(m.intercept_), 4)] for q, m in models.items()},
                 "coef_names": [*B.ZONE_COLS, "frac_arterial", *[f"periodo_{p}" for p in D.PERIOD_NAMES[1:]],
                                *companies[1:], "intercepto"]}

    def evaluate(tr, zfeat, label):
        obs = B.zone_quantiles(tr)
        keys = [k for k in obs if k[0] in zfeat]
        out = {}
        g50 = float(train["board_min"].quantile(0.5))
        g90 = float(train["board_min"].quantile(0.9))
        for qi, q in enumerate(B.QUANTILES):
            pred = np.array([B.predict_zone(models, zfeat, [z], p, companies, shares)[q][0] for z, p in keys])
            o = np.array([obs[k][qi] for k in keys])
            ctrl = np.full(len(o), g50 if q == 0.5 else g90)
            out[f"p{int(q * 100)}"] = {"model": B.rel_err(pred, o), "control_global": B.rel_err(ctrl, o)}
        print(f"   {label}: {out}")
        return out

    print("embarque:")
    res["manhattan_test_days"] = evaluate(test, zf, "Manhattan (dias pares)")
    bk = city("nyc-brooklyn")
    if bk is not None:
        bz = D.borough("Brooklyn")
        bmap = D.zone_nodes(bk[0], bz)
        bzf = B.zone_table(bk[0], bk[1], bmap)
        btrips, binfo = B.clean(D.load_trips(bz, all_zones))
        btrips = btrips[btrips["PULocationID"].isin(bzf)]
        res["brooklyn_clean"] = binfo
        res["T4_brooklyn"] = evaluate(btrips, bzf, "T4 Brooklyn (todos os dias, sem reajuste)")
    else:
        res["T4_brooklyn"] = "Brooklyn sem feições ainda"
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["sinais", "embarque", "pooled"], default=None)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.only in (None, "sinais"):
        r = run_signals()
        (OUT / "semaforo.json").write_text(json.dumps(r, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    if a.only in (None, "pooled"):
        r = run_signals_pooled()
        (OUT / "semaforo_exploratorio.json").write_text(json.dumps(r, indent=1, ensure_ascii=False, default=float),
                                                         encoding="utf-8")
    if a.only in (None, "embarque"):
        r = run_boarding()
        (OUT / "embarque.json").write_text(json.dumps(r, indent=1, ensure_ascii=False, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
