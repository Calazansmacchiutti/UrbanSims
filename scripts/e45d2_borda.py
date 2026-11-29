"""E45d2 (PLANO §28.5): Manhattan como região aberta, contra a TLC. Testes T-c, T-d e T-e, com o controle.

    uv run python scripts/e45d2_borda.py --calibrate --profile return     # N(t₀) no 09/09 (bisseção, 1 semente)
    uv run python scripts/e45d2_borda.py --td --profile return            # ±5% em volta de N(t₀), 3 sementes
    uv run python scripts/e45d2_borda.py --te --profile return            # o mesmo N(t₀) no 16/09, 3 sementes
    uv run python scripts/e45d2_borda.py --tc                             # fluxos da borda na rodada calibrada
    uv run python scripts/e45d2_borda.py --merge                          # → docs/resultados/e45/e45d2.json

Motor: atrito da tarde (E45a) e embarque da tarde (E45b), sem atraso de aceite (o E45c volta depois). Cada rodada
fica em outputs/e45d2/runs/: o script retoma de onde parou. Roda em série (1 processo), por memória.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from urbansim.config import SimConfig
from urbansim.core.engine import Simulation
from urbansim.validation import nyc
from urbansim.validation import nyc_boundary as B

OUT = Path("docs/resultados/e45")
WORK = Path("outputs/e45d2")
RUNS = WORK / "runs"
PERIOD, STEP = "tarde", 50
CAL, VAL = nyc.CAL_DAY, nyc.VAL_DAY
TD_BAND, TE_BAND = 0.50, 0.25


def _net_zn():
    from urbansim.world.network.road import load_road_network

    net = load_road_network(nyc.PLACE, nyc.VERSION, 1.0, "conjunto5", PERIOD)
    _, zn = nyc._data()
    return net, zn


def run(day: str, n: int, seed: int, profile: str) -> dict:
    path = RUNS / f"{day}_{profile}_{n}_{seed}.json"
    if path.exists():
        return json.loads(path.read_text("utf-8"))
    net, zn = _net_zn()
    reqs, ozone, flows, info = B.build(day, seed, net, zn, profile)
    cfg = SimConfig(n_vehicles=n, horizon_min=float((nyc.H1 - nyc.H0) * 60), patience_min=None, seed=seed,
                    road_place=nyc.PLACE, road_version=nyc.VERSION, road_friction="conjunto5",
                    road_friction_period=PERIOD, boarding_model="lyft_t4b", boarding_period=PERIOD)
    log = Simulation(cfg, nyc.NearestVehiclePolicy(), requests=reqs, drivers=nyc.DRIVERS, boundary=flows).run().log
    exits = flows.exit_requests
    win = [r for r in log.requests if nyc.M0 <= r.t_request < nyc.M1]
    w_all = [r.t_pickup - r.t_request for r in win if r.t_pickup is not None]
    w_in = [r.t_pickup - r.t_request for r in win if r.t_pickup is not None and r.request_id not in exits]
    hour = lambda t: nyc.H0 + int(t // 60)  # noqa: E731
    leave_pk = {h: 0 for h in range(nyc.H0, nyc.H1)}
    for r in log.requests:
        if r.request_id in exits and r.t_pickup is not None and r.t_pickup < cfg.horizon_min:
            leave_pk[hour(r.t_pickup)] += 1
    enter = {h: 0 for h in range(nyc.H0, nyc.H1)}
    for t, _, _, kind in log.boundary["births"]:
        if kind == "occupied":
            enter[hour(t)] += 1
    res = {"day": day, "n": n, "seed": seed, "profile": profile, "info": info,
           "mean_wait_18_19": float(np.mean(w_all)), "mean_wait_18_19_intra": float(np.mean(w_in)),
           "unserved_18_19": int(sum(r.t_pickup is None for r in win)), "requests_18_19": len(win),
           "present": {str(t): log.present(t) for t in (0.0, 60.0, 120.0, 180.0, 239.9)},
           "leave_pickups_by_hour": leave_pk, "enter_by_hour": enter}
    RUNS.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(res), "utf-8")
    print(f"  {day} {profile} N={n} s={seed}: espera 18h–19h {res['mean_wait_18_19']:.2f} min "
          f"(só dentro {res['mean_wait_18_19_intra']:.2f}); sem atender {res['unserved_18_19']}", flush=True)
    return res


def calibrate(profile: str) -> dict:
    target = B.tlc_targets(CAL)["mean_wait_18_19"]
    hist = []

    def f(n):
        m = run(CAL, n, 0, profile)["mean_wait_18_19"]
        hist.append((n, m))
        return m

    lo, hi = 1000, 9000
    while f(hi) > target:
        lo, hi = hi, hi + 4500
    if f(lo) <= target:  # até a frota mínima já basta: a borda sozinha sustenta a espera
        hi = lo
    while hi - lo > STEP:
        mid = (lo + hi) // 2 // STEP * STEP
        if mid in (lo, hi):
            break
        if f(mid) <= target:
            hi = mid
        else:
            lo = mid
    n0 = min((p for p in hist if p[0] in (lo, hi)), key=lambda p: abs(p[1] - target))[0]
    res = {"profile": profile, "day": CAL, "target_mean_wait_18_19": target, "bisection": hist, "N0": n0}
    (WORK / f"calibrate_{profile}.json").write_text(json.dumps(res, indent=1), "utf-8")
    print(json.dumps(res, indent=1))
    return res


def _n0(profile):
    return json.loads((WORK / f"calibrate_{profile}.json").read_text("utf-8"))["N0"]


def _mean(day, n, profile, key="mean_wait_18_19"):
    return float(np.mean([run(day, n, s, profile)[key] for s in range(3)]))


def td(profile: str) -> dict:
    n0 = _n0(profile)
    w0 = _mean(CAL, n0, profile)
    pts = {f: _mean(CAL, int(round(n0 * f)), profile) for f in (0.95, 1.05)}
    rel = {str(f): w / w0 - 1 for f, w in pts.items()}
    res = {"profile": profile, "N0": n0, "wait_at_N0": w0, "wait": {str(f): w for f, w in pts.items()}, "rel": rel,
           "pass": bool(all(abs(r) <= TD_BAND for r in rel.values()))}
    (WORK / f"td_{profile}.json").write_text(json.dumps(res, indent=1), "utf-8")
    print(json.dumps(res, indent=1))
    return res


def te(profile: str) -> dict:
    n0 = _n0(profile)
    tgt = B.tlc_targets(VAL)
    w = _mean(VAL, n0, profile)
    w_in = _mean(VAL, n0, profile, "mean_wait_18_19_intra")
    res = {"profile": profile, "N0": n0, "day": VAL, "sim_mean_wait_18_19": w, "sim_mean_wait_18_19_intra": w_in,
           "tlc_mean_wait_18_19": tgt["mean_wait_18_19"], "tlc_mean_wait_18_19_intra": tgt["mean_wait_18_19_intra"],
           "rel": w / tgt["mean_wait_18_19"] - 1}
    res["within_band"] = bool(abs(res["rel"]) <= TE_BAND)
    (WORK / f"te_{profile}.json").write_text(json.dumps(res, indent=1), "utf-8")
    print(json.dumps(res, indent=1))
    return res


def tc() -> dict:
    n0 = _n0("return")
    sim = [run(CAL, n0, s, "return") for s in range(3)]
    tgt = B.tlc_targets(CAL)
    out = {"N0": n0, "day": CAL, "hours": {}}
    ok = True
    for h in range(nyc.H0, nyc.H1):
        se = float(np.mean([r["enter_by_hour"][str(h)] for r in sim]))
        sl = float(np.mean([r["leave_pickups_by_hour"][str(h)] for r in sim]))
        te_, tl = tgt["enter_by_hour"][h], tgt["leave_pickups_by_hour"][h]
        row = {"enter_sim": se, "enter_tlc": te_, "enter_rel": se / te_ - 1,
               "leave_sim": sl, "leave_tlc": tl, "leave_rel": sl / tl - 1}
        ok &= abs(row["enter_rel"]) <= 0.05 and abs(row["leave_rel"]) <= 0.05
        out["hours"][h] = row
    out["pass"] = bool(ok)
    (WORK / "tc.json").write_text(json.dumps(out, indent=1), "utf-8")
    print(json.dumps(out, indent=1))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    for k in ("calibrate", "td", "te", "tc", "merge"):
        ap.add_argument(f"--{k}", action="store_true")
    ap.add_argument("--profile", default="return", choices=["return", "constant"])
    a = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    if a.calibrate:
        calibrate(a.profile)
    if a.td:
        td(a.profile)
    if a.te:
        te(a.profile)
    if a.tc:
        tc()
    if a.merge:
        OUT.mkdir(parents=True, exist_ok=True)
        res = {"tc": json.loads((WORK / "tc.json").read_text("utf-8"))}
        for p in ("return", "constant"):
            for k in ("calibrate", "td", "te"):
                f = WORK / f"{k}_{p}.json"
                if f.exists():
                    res[f"{k}_{p}"] = json.loads(f.read_text("utf-8"))
        res["build_info_cal_return"] = run(CAL, _n0("return"), 0, "return")["info"]
        (OUT / "e45d2.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), "utf-8")


if __name__ == "__main__":
    main()
