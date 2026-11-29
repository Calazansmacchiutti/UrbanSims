"""E44p (PLANO §25.5): etapa c, a decisão. Variante c′ (3d com priors de engenharia) em dois níveis, testada no
Bronx e em Staten Island, que nunca foram abertos.

Ordem (cada passo grava em outputs/e44p/; o congelamento vai para o repositório antes de abrir os distritos novos):

    uv run python scripts/e44p_hier.py --unpooled --borough Queens --periods tarde   # 3d de um distrito sozinho
    uv run python scripts/e44p_hier.py --pooled3f --periods tarde                    # controle 1: 3f conjunto
    uv run python scripts/e44p_hier.py --freeze      # λ por validação, μ e desvios → docs/resultados/e44/hier_congelado.json
    uv run python scripts/e44p_hier.py --test --periods tarde   # SÓ DEPOIS DO COMMIT: abre Bronx e Staten Island
    uv run python scripts/e44p_hier.py --merge       # junta e aplica o critério → docs/resultados/e44/hier.json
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
from urbansim.learn import hier as H  # noqa: E402
from urbansim.world.network import features as ft  # noqa: E402
from urbansim.world.network import store  # noqa: E402

OUT = Path("docs/resultados/e44")
WORK = Path("outputs/e44p")
TRAIN = ("Manhattan", "Brooklyn", "Queens")
TEST = ("Bronx", "Staten Island")
A.NETS.update({"Bronx": "nyc-bronx", "Staten Island": "nyc-staten-island"})
FROZEN = OUT / "hier_congelado.json"
MIN_CELLS_SI = 300


def zone_z(borough: str) -> dict[int, float]:
    """Índice de atividade das zonas (camada 1), sem montar o grafo de conversões."""
    place = A.NETS[borough]
    ver = store.list_versions()[place][0]["id"]
    net = store.load_version(place, ver)
    fv = ft.load_features(place, ver)
    return Dn.zone_activity(fv.arrays, D.zone_nodes(net, D.borough(borough)))


def common_scale() -> Dn.Scale:
    return Dn.Scale.from_values([v for b in TRAIN for v in zone_z(b).values()])


def group(city, borough, split, p, scale):
    c = city["cells"]
    c = c[(c["split"] == split) & (c["period"] == p)].reset_index(drop=True)
    u_zone = {k: float(scale.u(v)) for k, v in Dn.zone_activity(city["fv"].arrays, city["zmap"]).items()}
    return Dn.Group(city["designs"]["tag"], c, Dn.cell_u(c, u_zone), float(np.mean(list(u_zone.values()))))


def unpooled(borough: str, periods) -> None:
    scale = common_scale()
    city = A.load_city(borough)
    for p in periods:
        name = D.PERIOD_NAMES[p]
        t0 = time.time()
        g = group(city, borough, "treino", p, scale)
        m = Dn.fit([g], city["theta_osm"], density=True)
        X = g.design.features(Dn.route_theta(m["coef"], g.u_route))[g.design.rows(g.cells)]
        tag = f"{borough.replace(' ', '_')}_{name}"
        np.savez_compressed(WORK / f"unpooled_{tag}.npz", X=X, u=g.u, y=g.cells["tmean"].to_numpy(float))
        out = {"borough": borough, "period": name, "coef": [float(x) for x in m["coef"]],
               "readable": Dn.readable(m["coef"]), "train_mse": m["train_mse"], "u_route": g.u_route,
               "n_cells": int(len(g.cells)), "history": m["history"], "seconds": round(time.time() - t0, 1)}
        (WORK / f"unpooled_{tag}.json").write_text(json.dumps(out, ensure_ascii=False, default=float), "utf-8")
        print(f"[{borough} · {name}] {out['readable']} · {out['seconds']} s", flush=True)


def pooled3f(periods) -> None:
    scale = common_scale()
    cities = {b: A.load_city(b) for b in TRAIN}
    theta0 = np.mean([cities[b]["theta_osm"] for b in TRAIN], axis=0)
    for p in periods:
        name = D.PERIOD_NAMES[p]
        t0 = time.time()
        tr = [group(cities[b], b, "treino", p, scale) for b in TRAIN]
        m = Dn.fit(tr, theta0, density=False)
        ratio = []
        for b, g in zip(TRAIN, tr, strict=True):
            des = cities[b]["designs"]["tag"]
            free = (des.features(cities[b]["theta_osm"]) @ cities[b]["theta_osm"])[des.rows(g.cells)]
            ratio.append(free / g.cells["tmean"].to_numpy(float))
        out = {"period": name, "coef": [float(x) for x in m["coef"]], "readable": Dn.readable(m["coef"]),
               "train_mse": m["train_mse"], "f_train": float(np.median(np.concatenate(ratio))),
               "history": m["history"], "seconds": round(time.time() - t0, 1)}
        (WORK / f"pooled3f_{name}.json").write_text(json.dumps(out, ensure_ascii=False, default=float), "utf-8")
        print(f"[3f conjunto · {name}] {out['readable']} · f {out['f_train']:.3f} · {out['seconds']} s", flush=True)


def freeze() -> dict:
    scale = common_scale()
    res = {"scale": {"lo": scale.lo, "hi": scale.hi}, "priors": {
        "semaforo": {"lognormal_median_s": H.S_MEDIAN * 60, "sdlog": H.S_SDLOG},
        "fixo": {"mean_min": H.A_MEAN, "sd_min": H.A_SD},
        "ritmo_kmh": [8, 60], "cruz_s": [0, 20], "conv_s": [0, 30]},
        "lambdas": list(H.LAMBDAS), "periods": {}}
    for name in D.PERIOD_NAMES:
        theta, held = {}, {}
        for b in TRAIN:
            tag = f"{b.replace(' ', '_')}_{name}"
            theta[b] = np.array(json.loads((WORK / f"unpooled_{tag}.json").read_text("utf-8"))["coef"])
            z = np.load(WORK / f"unpooled_{tag}.npz")
            held[b] = (z["X"], z["u"], z["y"])
        cv = H.choose_lambda(theta, held)
        mu, sd = H.fit_mu(np.array([theta[b] for b in TRAIN]), cv["lambda"])
        p3f = json.loads((WORK / f"pooled3f_{name}.json").read_text("utf-8"))
        res["periods"][name] = {
            "theta_b": {b: [float(x) for x in v] for b, v in theta.items()},
            "theta_b_readable": {b: Dn.readable(v) for b, v in theta.items()},
            "lambda": cv["lambda"], "cv_error": cv["cv_error"],
            "mu": [float(x) for x in mu], "sd_mu": [float(x) for x in sd], "mu_readable": Dn.readable(mu),
            "mu_plausibility": Dn.plausibility(mu),
            "coef_3f_conjunto": p3f["coef"], "f_train": p3f["f_train"]}
        print(f"[{name}] λ {cv['lambda']} · μ {Dn.readable(mu)}", flush=True)
    FROZEN.write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    return res


def _fmt(x) -> str:
    return "sem curtas" if x is None else f"{x:+.3f}"


def test(periods) -> None:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    scale = Dn.Scale(frozen["scale"]["lo"], frozen["scale"]["hi"])
    for b in TEST:
        city = A.load_city(b)  # aqui as viagens do distrito novo são lidas pela primeira vez
        for p in periods:
            name = D.PERIOD_NAMES[p]
            fz = frozen["periods"][name]
            mu, sd, lam = np.array(fz["mu"]), np.array(fz["sd_mu"]), fz["lambda"]
            te = group(city, b, "teste", p, scale)
            X = te.design.features(Dn.route_theta(mu, te.u_route))[te.design.rows(te.cells)]
            lohi = H.interval(X, te.u, H.sample_theta(mu, sd, lam))
            des = city["designs"]["tag"]
            free = (des.features(city["theta_osm"]) @ city["theta_osm"])[des.rows(te.cells)]
            ceil, f_dest = F.single_factor_predict(des, city["theta_osm"],
                                                   group(city, b, "treino", p, scale).cells, te.cells)
            preds = {"hier": Dn.predict(te, mu),
                     "controle1_3f_conjunto": Dn.predict(te, np.array(fz["coef_3f_conjunto"])),
                     "controle2_fator_treino": free / fz["f_train"],
                     "teto_fator_destino": ceil}
            row = {"borough": b, "period": name, "n_test_cells": int(len(te.cells)),
                   "n_test_cells_20": int((te.cells["n"] >= 20).sum()), "u_route": te.u_route,
                   "f_dest": f_dest, "coverage80": H.coverage(lohi, te.cells["tmean"].to_numpy(float))}
            row |= {k: F.errors(v, te.cells) for k, v in preds.items()}
            tag = f"{b.replace(' ', '_')}_{name}"
            (WORK / f"test_{tag}.json").write_text(json.dumps(row, ensure_ascii=False, default=float), "utf-8")
            print(f"[{b} · {name}] " + " · ".join(
                f"{k} {row[k]['tmean']['median_abs_rel_err']:.3f} ({_fmt(row[k]['tmean']['short_bias'])})"
                for k in preds) + f" · cobertura 80% {row['coverage80']:.2f}", flush=True)


def judge(rows: list[dict], plausible: dict[str, bool]) -> dict:
    ok = []
    for r in rows:
        e = r["hier"]["tmean"]
        ok.append(bool(e["median_abs_rel_err"] <= 0.15 and abs(e["short_bias"]) <= 0.10
                       and e["median_abs_rel_err"] < r["controle1_3f_conjunto"]["tmean"]["median_abs_rel_err"]
                       and e["median_abs_rel_err"] < r["controle2_fator_treino"]["tmean"]["median_abs_rel_err"]
                       and plausible[r["period"]]))
    return {"by_period": ok, "periods_ok": int(sum(ok)), "pass": sum(ok) >= 4}


def merge() -> dict:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    plaus = {}
    for name, fz in frozen["periods"].items():
        r = fz["mu_readable"]
        plaus[name] = bool(10 <= r["semaforo_s_u0"] <= 40 and 10 <= r["semaforo_s_u1"] <= 40
                           and 0 <= r["fixo_min_u0"] <= 5 and 0 <= r["fixo_min_u1"] <= 5)
    res = {"mu_plausible": plaus, "boroughs": {}}
    for b in TEST:
        rows = [json.loads((WORK / f"test_{b.replace(' ', '_')}_{n}.json").read_text("utf-8"))
                for n in D.PERIOD_NAMES]
        decides = b == "Bronx" or all(r["n_test_cells_20"] >= MIN_CELLS_SI for r in rows)
        cov = [r["coverage80"] for r in rows]
        res["boroughs"][b] = {"periods": rows, "verdict": judge(rows, plaus), "decides": decides,
                              "coverage80": cov, "coverage_ok": all(0.7 <= c <= 0.9 for c in cov)}
    res["pass"] = all(v["verdict"]["pass"] for v in res["boroughs"].values() if v["decides"])
    (OUT / "hier.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    for m in ("unpooled", "pooled3f", "freeze", "test", "merge"):
        ap.add_argument(f"--{m}", action="store_true")
    ap.add_argument("--borough", default=None)
    ap.add_argument("--periods", default=",".join(D.PERIOD_NAMES))
    a = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    periods = [D.PERIOD_NAMES.index(p) for p in a.periods.split(",")]
    if a.unpooled:
        unpooled(a.borough, periods)
    elif a.pooled3f:
        pooled3f(periods)
    elif a.freeze:
        freeze()
    elif a.test:
        test(periods)
    elif a.merge:
        res = merge()
        for b, v in res["boroughs"].items():
            print(b, v["verdict"], "decide" if v["decides"] else "só reportado", "cobertura", v["coverage80"])
        print("passa:", res["pass"])


if __name__ == "__main__":
    main()
