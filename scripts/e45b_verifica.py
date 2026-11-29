"""E45b (PLANO §27.6): o embarque sorteado no motor, conferido em Manhattan.

    uv run python scripts/e45b_verifica.py --local    # unidade de local: vizinhança de 650 m contra a média da zona
    uv run python scripts/e45b_verifica.py --sim      # plausibilidade: tarde simulada contra a Lyft (dias pares)
    uv run python scripts/e45b_verifica.py --merge    # junta → docs/resultados/e45/e45b.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import e44_embarque_empresa as E  # noqa: E402

from urbansim.config import SimConfig  # noqa: E402
from urbansim.core.engine import Simulation  # noqa: E402
from urbansim.core.kpis import compute_kpis  # noqa: E402
from urbansim.learn import boarding as B  # noqa: E402
from urbansim.learn import data as D  # noqa: E402
from urbansim.validation import nyc  # noqa: E402
from urbansim.world import stops as St  # noqa: E402

OUT = Path("docs/resultados/e45")
WORK = Path("outputs/e45b")
MODEL, PERIOD = "lyft_t4b", "tarde"
LYFT = "HV0005"


def _zone_pred(m, zf: dict, period: str) -> dict[int, float]:
    """A mediana do T4b com a média da zona (a unidade de treino)."""
    coef, i = np.asarray(m["coef"], float), m["periods"].index(period)
    per = np.zeros(len(m["periods"]) - 1)
    if i > 0:
        per[i - 1] = 1.0
    nf = len(coef) - len(per)
    return {z: float(x @ coef[:nf] + per @ coef[nf:] + m["intercept"]) for z, x in zf.items()}


def _node_pred(place: str, borough: str, period: str):
    ver, _ = E.city(place)
    net = type("N", (), {"version": ver})()
    bm = St.BoardingModel(MODEL, period, net, 0)
    zmap = D.zone_nodes(ver, D.borough(borough))
    return {z: float(bm.median[nodes].mean()) for z, nodes in zmap.items() if len(nodes)}


def local() -> dict:
    m = St.load_model(MODEL)
    zf_m = E.zone_feat("nyc-manhattan", "Manhattan")
    zp, npred = _zone_pred(m, zf_m, PERIOD), _node_pred("nyc-manhattan", "Manhattan", PERIOD)
    zs = sorted(set(zp) & set(npred))
    rel = np.array([npred[z] / zp[z] - 1 for z in zs])
    res = {"zones": len(zs), "median_abs_rel_diff": float(np.median(np.abs(rel))),
           "max_abs_rel_diff": float(np.abs(rel).max()), "median_rel_diff": float(np.median(rel)),
           "pass": bool(np.median(np.abs(rel)) <= 0.05)}
    # relatado: Brooklyn, mediana observada da Lyft por zona na tarde contra as duas previsões
    zf_b = E.zone_feat("nyc-brooklyn", "Brooklyn")
    bk, _ = B.clean(D.load_trips(D.borough("Brooklyn"), set(range(1, 266))))
    bk = bk[(bk["hvfhs_license_num"] == LYFT) & (bk["period"] == m["periods"].index(PERIOD))]
    obs = bk.groupby("PULocationID")["board_min"].agg(["median", "size"])
    obs = obs[obs["size"] >= 200]
    zp_b, np_b = _zone_pred(m, zf_b, PERIOD), _node_pred("nyc-brooklyn", "Brooklyn", PERIOD)
    keys = [z for z in obs.index if z in zp_b and z in np_b]
    o = obs.loc[keys, "median"].to_numpy(float)
    q50 = float(np.interp(0.5, m["u"], m["quantiles_min"][PERIOD]))
    res["brooklyn"] = {"zones": len(keys)}
    for name, pred in (("vizinhanca_650m", [np_b[z] for z in keys]), ("media_da_zona", [zp_b[z] for z in keys]),
                       ("global_manhattan", [q50] * len(keys))):
        r = np.asarray(pred) / o - 1
        res["brooklyn"][name] = {"median_abs_rel_err": float(np.median(np.abs(r))), "median_bias": float(np.median(r))}
    print(json.dumps(res, indent=1))
    return res


def sim(seeds: int = 3) -> dict:
    m = St.load_model(MODEL)
    man, _ = B.clean(D.load_trips(D.borough("Manhattan"), set(range(1, 266))))
    lyft = man[(man["hvfhs_license_num"] == LYFT) & ~man["odd"] & (man["period"] == m["periods"].index(PERIOD))]
    obs = {"p50": float(lyft["board_min"].quantile(0.5)), "p90": float(lyft["board_min"].quantile(0.9)),
           "n": int(len(lyft))}
    n_fleet = json.loads(Path("docs/resultados/nyc_validacao/resultado.json").read_text("utf-8"))["calibration"]["n"]
    dw, k_on, k_off = [], [], []
    for seed in range(seeds):
        base = dict(n_vehicles=n_fleet, horizon_min=float((nyc.H1 - nyc.H0) * 60), patience_min=None, seed=seed,
                    road_place=nyc.PLACE, road_version=nyc.VERSION, road_friction="conjunto5",
                    road_friction_period=PERIOD)
        for on, acc in ((True, k_on), (False, k_off)):
            cfg = SimConfig(**base, **({"boarding_model": MODEL, "boarding_period": PERIOD} if on else {}))
            reqs, _, _ = nyc._requests(nyc.VAL_DAY, seed, False)  # novos a cada rodada: o motor muda o estado deles
            log = Simulation(cfg, nyc.NearestVehiclePolicy(), requests=reqs, drivers=nyc.DRIVERS).run().log
            k = compute_kpis(log)
            acc.append({"mean_wait_min": k.mean_wait_min, "utilization": k.utilization, "served_rate": k.served_rate})
            if on:
                dw += [lg.t_end - lg.t_start for lg in log.legs if lg.state == "boarding" and not lg.truncated]
        print(f"semente {seed}: {len(dw)} embarques", flush=True)
    dw = np.array(dw)
    simq = {"p50": float(np.median(dw)), "p90": float(np.quantile(dw, 0.9)), "n": int(len(dw))}
    rel = {q: simq[q] / obs[q] - 1 for q in ("p50", "p90")}
    avg = lambda rows: {k: float(np.mean([r[k] for r in rows])) for k in rows[0]}  # noqa: E731
    res = {"fleet": n_fleet, "seeds": seeds, "day": nyc.VAL_DAY, "lyft_even_days": obs, "sim": simq, "rel": rel,
           "pass": bool(all(abs(v) <= 0.10 for v in rel.values())),
           "kpis_with_boarding": avg(k_on), "kpis_friction_only": avg(k_off)}
    print(json.dumps(res, indent=1))
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", action="store_true")
    ap.add_argument("--sim", action="store_true")
    ap.add_argument("--merge", action="store_true")
    a = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    if a.local:
        (WORK / "local.json").write_text(json.dumps(local(), indent=1), "utf-8")
    if a.sim:
        (WORK / "sim.json").write_text(json.dumps(sim(), indent=1), "utf-8")
    if a.merge:
        OUT.mkdir(parents=True, exist_ok=True)
        res = {k: json.loads((WORK / f"{k}.json").read_text("utf-8")) for k in ("local", "sim")}
        (OUT / "e45b.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), "utf-8")


if __name__ == "__main__":
    main()
