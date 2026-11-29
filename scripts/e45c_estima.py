"""E45c (PLANO §27.7–27.8): o atraso de aceite, pelo piso da TLC menos o piso simulado.

    uv run python scripts/e45c_estima.py --estimate   # N₀ por bisseção, d_zh, sensibilidade; grava accept.json
    uv run python scripts/e45c_estima.py --check      # plausibilidade: com N₀ e o atraso, contra a TLC
    uv run python scripts/e45c_estima.py --merge      # junta → docs/resultados/e45/e45c.json

A tarde do 16/09 (16h–20h), com os pedidos reais desse dia. Motor: atrito da tarde (E45a) e embarque da tarde
(E45b).
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from urbansim.config import SimConfig
from urbansim.core.engine import Simulation
from urbansim.validation import nyc

OUT = Path("docs/resultados/e45")
WORK = Path("outputs/e45c")
MODEL = Path("src/urbansim/world/stops_models/accept.json")
PERIOD, DAY = "tarde", nyc.VAL_DAY
MIN_N, STEP, SENS = 50, 50, 1000


def run(n: int, seed: int, delay: float) -> dict:
    reqs, zone, _ = nyc._requests(DAY, seed, False)
    cfg = SimConfig(n_vehicles=n, horizon_min=float((nyc.H1 - nyc.H0) * 60), patience_min=None, seed=seed,
                    road_place=nyc.PLACE, road_version=nyc.VERSION, road_friction="conjunto5",
                    road_friction_period=PERIOD, boarding_model="lyft_t4b", boarding_period=PERIOD,
                    accept_delay_min=delay)
    log = Simulation(cfg, nyc.NearestVehiclePolicy(), requests=reqs, drivers=nyc.DRIVERS).run().log
    rows = [(nyc.H0 + int(r.t_request // 60), zone[r.request_id], r.t_pickup - r.t_request)
            for r in log.requests if r.t_pickup is not None]
    w1819 = [w for h, _, w in rows if nyc.M0 <= (h - nyc.H0) * 60 < nyc.M1]
    return {"n": n, "seed": seed, "delay": delay, "rows": rows, "mean_wait_18_19": float(np.mean(w1819))}


def _star(a):
    return run(*a)


def _many(args, workers=2):
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(_star, args))


def tlc_rows():
    from urbansim.world import tlc

    trips, zn = nyc._data()
    w = tlc.window(trips, DAY, nyc.H0, nyc.H1)
    w = w[(w.wait_min >= 0) & (w.wait_min <= 60) & w.PULocationID.isin(list(zn))]
    target = float(tlc.window(trips, DAY, 18, 19).wait_min.mean())
    return w.request_datetime.dt.hour.to_numpy(), w.PULocationID.to_numpy(), w.wait_min.to_numpy(float), target


def p10_by_zh(h, z, w) -> dict:
    import pandas as pd

    g = pd.DataFrame({"h": h, "z": z, "w": w}).groupby(["h", "z"])["w"]
    n, q = g.size(), g.quantile(0.1)
    return {k: float(q[k]) for k in n[n >= MIN_N].index}


def sim_p10(runs) -> dict:
    rows = [r for run in runs for r in run["rows"]]
    h, z, w = (np.array(c) for c in zip(*rows, strict=True))
    return p10_by_zh(h, z, w)


def diffs(tlc_p10: dict, s_p10: dict) -> np.ndarray:
    keys = sorted(set(tlc_p10) & set(s_p10))
    return np.array([tlc_p10[k] - s_p10[k] for k in keys])


def estimate() -> dict:
    h, z, w, target = tlc_rows()
    t_p10 = p10_by_zh(h, z, w)
    hist = []

    def f(n):
        m = run(n, 0, 0.0)["mean_wait_18_19"]
        hist.append((n, m))
        print(f"N = {n}: espera média 18h–19h {m:.2f} min (alvo {target:.2f})", flush=True)
        return m

    lo, hi = 4500, 9000
    while f(hi) > target:
        lo, hi = hi, hi + 4500
    while hi - lo > STEP:
        mid = (lo + hi) // 2 // STEP * STEP
        if mid in (lo, hi):
            break
        if f(mid) <= target:
            hi = mid
        else:
            lo = mid
    n0 = min((p for p in hist if p[0] in (lo, hi)), key=lambda p: abs(p[1] - target))[0]
    res = {"day": DAY, "target_mean_wait_18_19": target, "bisection": hist, "N0": n0, "tlc_zone_hours": len(t_p10),
           "fleets": {}}
    for n in (n0 - SENS, n0, n0 + SENS):
        runs = _many([(n, s, 0.0) for s in range(3)])
        d = diffs(t_p10, sim_p10(runs))
        res["fleets"][str(n)] = {
            "zone_hours": int(len(d)), "d_median": float(np.median(d)), "d_p10": float(np.quantile(d, 0.1)),
            "d_p90": float(np.quantile(d, 0.9)), "share_negative": float((d < 0).mean()),
            "mean_wait_18_19": float(np.mean([r["mean_wait_18_19"] for r in runs])),
        }
        print(n, res["fleets"][str(n)], flush=True)
    meds = [v["d_median"] for v in res["fleets"].values()]
    res["delay_min"] = max(0.0, res["fleets"][str(n0)]["d_median"])
    res["fleet_dominated"] = bool(max(meds) - min(meds) > 0.2)
    MODEL.write_text(json.dumps({
        "source": "PLANO §27.7 (E45c): p10 da espera da TLC menos o p10 simulado sem atraso, por zona e hora, "
                  f"Manhattan {DAY} 16h–20h, frota N₀ = {n0}; atrito conjunto5 e embarque lyft_t4b da tarde",
        "periods": {PERIOD: {"delay_min": round(res["delay_min"], 4), "N0": n0,
                             "d_zh_p10": round(res["fleets"][str(n0)]["d_p10"], 4),
                             "d_zh_p90": round(res["fleets"][str(n0)]["d_p90"], 4)}},
    }, indent=1, ensure_ascii=False), encoding="utf-8")
    return res


def check(workers: int = 2) -> dict:
    est = json.loads((WORK / "estimate.json").read_text("utf-8"))
    n0, d = est["N0"], est["delay_min"]
    h, z, w, _ = tlc_rows()
    t_p10 = p10_by_zh(h, z, w)
    on = _many([(n0, s, d) for s in range(3)], workers)
    off = _many([(n0, s, 0.0) for s in range(3)], workers)
    e_on, e_off = np.abs(diffs(t_p10, sim_p10(on))), np.abs(diffs(t_p10, sim_p10(off)))
    res = {"N0": n0, "delay_min": d, "median_abs_diff_with_delay": float(np.median(e_on)),
           "median_abs_diff_without": float(np.median(e_off)), "zone_hours": int(len(e_on)),
           "mean_wait_18_19_with_delay": float(np.mean([r["mean_wait_18_19"] for r in on])),
           "mean_wait_18_19_without": float(np.mean([r["mean_wait_18_19"] for r in off]))}
    res["pass"] = bool(res["median_abs_diff_with_delay"] <= 0.2
                       and res["median_abs_diff_with_delay"] < res["median_abs_diff_without"])
    print(json.dumps(res, indent=1))
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--merge", action="store_true")
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    if a.estimate:
        (WORK / "estimate.json").write_text(json.dumps(estimate(), indent=1), "utf-8")
    if a.check:
        (WORK / "check.json").write_text(json.dumps(check(a.workers), indent=1), "utf-8")
    if a.merge:
        OUT.mkdir(parents=True, exist_ok=True)
        res = {k: json.loads((WORK / f"{k}.json").read_text("utf-8")) for k in ("estimate", "check")}
        (OUT / "e45c.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), "utf-8")


if __name__ == "__main__":
    main()
