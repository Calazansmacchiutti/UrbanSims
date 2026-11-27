"""E44g, passo D (PLANO §22.4): T4b, embarque por empresa.

Uma regressão quantílica por empresa (mediana e p90), treinada em Manhattan (dias ímpares) e aplicada sem reajuste
às zonas de Brooklyn. Critério: por empresa, p50 e p90 por zona com erro ≤ 15% e menor que o do quantil global de
Manhattan da mesma empresa.

O diagnóstico (scripts/e44_embarque_diag.py) mostrou que a Uber registra no teto de cerca de 2 min a maior parte
dos embarques mais longos. Então a Lyft é a medida física do embarque, e é ela que vai para o simulador.

Uso: uv run python scripts/e44_embarque_empresa.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from urbansim.learn import boarding as B
from urbansim.learn import data as D
from urbansim.world.network import features as ft
from urbansim.world.network import store

OUT = Path("docs/resultados/e44")
NAMES = {"HV0003": "Uber", "HV0005": "Lyft"}
TOL = 0.15


def city(place):
    ver = store.list_versions()[place][0]["id"]
    return store.load_version(place, ver), ft.load_features(place, ver)


def zone_feat(place, borough):
    net, fv = city(place)
    zmap = D.zone_nodes(net, D.borough(borough))
    return B.zone_table(net, fv, zmap)


def main() -> None:
    all_zones = set(range(1, 266))
    zf_m, zf_b = zone_feat("nyc-manhattan", "Manhattan"), zone_feat("nyc-brooklyn", "Brooklyn")
    man, _ = B.clean(D.load_trips(D.borough("Manhattan"), all_zones))
    bk, _ = B.clean(D.load_trips(D.borough("Brooklyn"), all_zones))
    man, bk = man[man["PULocationID"].isin(zf_m)], bk[bk["PULocationID"].isin(zf_b)]
    res = {"tolerance": TOL, "companies": {}}
    for comp, name in NAMES.items():
        tr = man[(man["hvfhs_license_num"] == comp) & man["odd"]]
        te_m = man[(man["hvfhs_license_num"] == comp) & ~man["odd"]]
        te_b = bk[bk["hvfhs_license_num"] == comp]
        models = B.fit(tr, zf_m, [comp])
        glob = {q: float(tr["board_min"].quantile(q)) for q in B.QUANTILES}
        r = {"global_manhattan_min": {f"p{int(q * 100)}": round(v, 3) for q, v in glob.items()}}
        for label, te, zf in (("manhattan_test_days", te_m, zf_m), ("T4b_brooklyn", te_b, zf_b)):
            obs = B.zone_quantiles(te)
            keys = [k for k in obs if k[0] in zf]
            out = {}
            for qi, q in enumerate(B.QUANTILES):
                pred = np.array([B.predict_zone(models, zf, [z], p, [comp], [1.0])[q][0] for z, p in keys])
                o = np.array([obs[k][qi] for k in keys])
                m, c = B.rel_err(pred, o), B.rel_err(np.full(len(o), glob[q]), o)
                out[f"p{int(q * 100)}"] = {"model": m, "control_global": c,
                                           "pass": m["median_abs_rel_err"] <= TOL
                                           and m["median_abs_rel_err"] < c["median_abs_rel_err"]}
            r[label] = out
            print(f"{name} · {label}: " + " · ".join(
                f"{k} modelo {v['model']['median_abs_rel_err']:.3f} (viés {v['model']['median_bias']:+.3f}) "
                f"controle {v['control_global']['median_abs_rel_err']:.3f} → {'passa' if v['pass'] else 'falha'}"
                for k, v in out.items()))
        r["coef"] = {f"p{int(q * 100)}": np.round(mm.coef_, 4).tolist() + [round(float(mm.intercept_), 4)]
                     for q, mm in models.items()}
        res["companies"][name] = r
    res["coef_names"] = [*B.ZONE_COLS, "frac_arterial", *[f"periodo_{p}" for p in D.PERIOD_NAMES[1:]], "intercepto"]
    (OUT / "embarque_empresa.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
