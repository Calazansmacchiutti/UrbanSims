"""E46 (PLANO §29): braços da lei de oferta e do raio de chamada, em Manhattan aberta, contra a TLC.

    uv run python scripts/e46_oferta.py --arm B --calibrate     # N(t₀) pela espera por hora 16h–20h do 09/09
    uv run python scripts/e46_oferta.py --arm B --tf --tg --tc  # T-f, T-g e T-c' (3 sementes)
    uv run python scripts/e46_oferta.py --arm B --merge         # → docs/resultados/e46/e46_B.json

Braços sem a lei (A, B) calibram N(t₀). Os braços com a lei (C, D) entram no E46c. Base: a borda do E45d2 (retorno
com atraso), atrito e embarque da tarde, sem atraso de aceite. Cada rodada fica em outputs/e46/runs/, e o script
retoma de onde parou. Roda em série (1 processo).
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

from urbansim.config import SimConfig
from urbansim.core.engine import Simulation
from urbansim.validation import nyc
from urbansim.validation import nyc_boundary as B

OUT = Path("docs/resultados/e46")
WORK = Path("outputs/e46")
RUNS = WORK / "runs"
PERIOD = "tarde"
CAL, VAL = nyc.CAL_DAY, nyc.VAL_DAY
RADIUS = 10.0  # §29.3, fixo
ARMS = {"A": {"radius": None}, "B": {"radius": RADIUS}}
TF_BAND, TG_BAND, TC_BAND = 0.25, 0.25, 0.10
HOURS = range(nyc.H0, nyc.H1)
_CACHE: dict = {}


def _net_zn():
    if "net" not in _CACHE:
        from urbansim.world.network.road import load_road_network

        _CACHE["net"] = load_road_network(nyc.PLACE, nyc.VERSION, 1.0, "conjunto5", PERIOD)
        _CACHE["zn"] = nyc._data()[1]
    return _CACHE["net"], _CACHE["zn"]


def _targets(day):
    if day not in _CACHE:
        _CACHE[day] = B.tlc_targets(day)
    return _CACHE[day]


def run(arm: str, day: str, n: int, seed: int) -> dict:
    path = RUNS / f"{arm}_{day}_{n}_{seed}.json"
    if path.exists():
        return json.loads(path.read_text("utf-8"))
    net, zn = _net_zn()
    reqs, _, flows, info = B.build(day, seed, net, zn, "return")
    cfg = SimConfig(n_vehicles=n, horizon_min=float((nyc.H1 - nyc.H0) * 60), patience_min=None, seed=seed,
                    road_place=nyc.PLACE, road_version=nyc.VERSION, road_friction="conjunto5",
                    road_friction_period=PERIOD, boarding_model="lyft_t4b", boarding_period=PERIOD)
    t0 = time.time()
    policy = nyc.NearestVehiclePolicy(max_pickup_min=ARMS[arm]["radius"])
    log = Simulation(cfg, policy, requests=reqs, drivers=nyc.DRIVERS, boundary=flows).run().log
    exits = flows.exit_requests
    hour = lambda t: nyc.H0 + int(t // 60)  # noqa: E731
    win = [r for r in log.requests if nyc.M0 <= r.t_request < nyc.M1]
    w_all = [r.t_pickup - r.t_request for r in win if r.t_pickup is not None]
    by_h = {h: [] for h in HOURS}
    for r in log.requests:
        if r.t_pickup is not None and r.t_request < cfg.horizon_min:
            by_h[hour(r.t_request)].append(r.t_pickup - r.t_request)
    leave_pk = {h: 0 for h in HOURS}
    for r in log.requests:
        if r.request_id in exits and r.t_pickup is not None and r.t_pickup < cfg.horizon_min:
            leave_pk[hour(r.t_pickup)] += 1
    pk = [lg.t_end - lg.t_start for lg in log.legs if lg.state == "to_pickup" and nyc.M0 <= lg.t_start < nyc.M1]
    res = {"arm": arm, "day": day, "n": n, "seed": seed, "info": info, "secs": round(time.time() - t0),
           "mean_wait_18_19": float(np.mean(w_all)), "unserved_18_19": int(sum(r.t_pickup is None for r in win)),
           "wait_by_hour": {h: float(np.mean(v)) if v else None for h, v in by_h.items()},
           "unserved_by_hour": {h: int(sum(r.t_pickup is None and hour(r.t_request) == h for r in log.requests
                                            if r.t_request < cfg.horizon_min)) for h in HOURS},
           "mean_pickup_min_18_19": float(np.mean(pk)) if pk else None,
           "present": {str(t): log.present(t) for t in (0.0, 60.0, 120.0, 180.0, 239.9)},
           "leave_pickups_by_hour": leave_pk}
    res = json.loads(json.dumps(res))  # chaves de hora como texto, igual à rodada lida do disco
    RUNS.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(res), "utf-8")
    print(f"  {arm} {day} N={n} s={seed}: espera por hora "
          + " ".join(f"{_wh(res, h):.2f}" for h in HOURS)
          + f" | 18h–19h {res['mean_wait_18_19']:.2f} | busca {res['mean_pickup_min_18_19']:.2f} | {res['secs']} s",
          flush=True)
    return res


def _wh(r, h):
    return r["wait_by_hour"][str(h)]


def mae(r, day=CAL):
    t = _targets(day)["wait_by_hour"]
    return float(np.mean([abs(_wh(r, h) - t[h]) for h in HOURS]))


def calibrate(arm: str) -> dict:
    """N(t₀) que minimiza o erro absoluto médio da espera por hora (16h–20h) no 09/09, semente 0.

    Grade grossa de 1.000 em 1.000; depois busca ternária de 50 em 50 entre os vizinhos do melhor ponto.
    Os 3 melhores pontos são refeitos com 3 sementes, e fica o de menor erro médio (§29.4).
    """
    f = {}

    def e(n):
        if n not in f:
            f[n] = mae(run(arm, CAL, n, 0))
        return f[n]

    grid = list(range(3000, 9000, 1000))
    best = min(grid, key=e)
    lo, hi = max(1000, best - 1000), best + 1000
    while hi - lo > 100:
        m1 = (2 * lo + hi) // 3 // 50 * 50
        m2 = (lo + 2 * hi) // 3 // 50 * 50
        if m1 == m2 or m1 in (lo, hi) or m2 in (lo, hi):
            break
        if e(m1) <= e(m2):
            hi = m2
        else:
            lo = m1
    for n in range(lo, hi + 1, 50):
        e(n)
    top = sorted(f, key=f.get)[:3]
    seeds = {n: float(np.mean([mae(run(arm, CAL, n, s)) for s in range(3)])) for n in top}
    n0 = min(seeds, key=seeds.get)
    res = {"arm": arm, "day": CAL, "target_wait_by_hour": _targets(CAL)["wait_by_hour"],
           "search_seed0": sorted([n, v] for n, v in f.items()), "top3_mae_3seeds": seeds, "N0": n0}
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / f"calibrate_{arm}.json").write_text(json.dumps(res, indent=1), "utf-8")
    print(json.dumps(res, indent=1), flush=True)
    return res


def _n0(arm):
    return json.loads((WORK / f"calibrate_{arm}.json").read_text("utf-8"))["N0"]


def _mean(arm, day, n, key="mean_wait_18_19"):
    return float(np.mean([run(arm, day, n, s)[key] for s in range(3)]))


def tf(arm):
    n0 = _n0(arm)
    w0 = _mean(arm, CAL, n0)
    pts = {f: _mean(arm, CAL, int(round(n0 * f / 50)) * 50) for f in (0.8, 1.2)}
    rel = {str(f): w / w0 - 1 for f, w in pts.items()}
    res = {"arm": arm, "N0": n0, "wait_at_N0": w0, "seeds_at_N0": [run(arm, CAL, n0, s)["mean_wait_18_19"]
                                                                    for s in range(3)],
           "wait": {str(f): w for f, w in pts.items()}, "rel": rel,
           "pass": bool(all(abs(r) <= TF_BAND for r in rel.values()))}
    (WORK / f"tf_{arm}.json").write_text(json.dumps(res, indent=1), "utf-8")
    print(json.dumps(res, indent=1), flush=True)
    return res


def tg(arm):
    n0 = _n0(arm)
    t = _targets(VAL)
    w = _mean(arm, VAL, n0)
    sims = [run(arm, VAL, n0, s) for s in range(3)]
    res = {"arm": arm, "N0": n0, "day": VAL, "sim_mean_wait_18_19": w, "tlc_mean_wait_18_19": t["mean_wait_18_19"],
           "rel": w / t["mean_wait_18_19"] - 1,
           "wait_by_hour_sim": {h: float(np.mean([_wh(r, h) for r in sims])) for h in HOURS},
           "wait_by_hour_tlc": t["wait_by_hour"]}
    res["pass"] = bool(abs(res["rel"]) <= TG_BAND)
    (WORK / f"tg_{arm}.json").write_text(json.dumps(res, indent=1), "utf-8")
    print(json.dumps(res, indent=1), flush=True)
    return res


def tc(arm):
    n0 = _n0(arm)
    sims = [run(arm, CAL, n0, s) for s in range(3)]
    t = _targets(CAL)
    out = {"arm": arm, "N0": n0, "hours": {}}
    ok = True
    for h in HOURS:
        s = float(np.mean([r["leave_pickups_by_hour"][str(h)] for r in sims]))
        row = {"leave_sim": s, "leave_tlc": t["leave_pickups_by_hour"][h],
               "rel": s / t["leave_pickups_by_hour"][h] - 1}
        ok &= abs(row["rel"]) <= TC_BAND
        out["hours"][h] = row
    out["pass"] = bool(ok)
    (WORK / f"tc_{arm}.json").write_text(json.dumps(out, indent=1), "utf-8")
    print(json.dumps(out, indent=1), flush=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=sorted(ARMS))
    for k in ("calibrate", "tf", "tg", "tc", "merge"):
        ap.add_argument(f"--{k}", action="store_true")
    a = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    if a.calibrate:
        calibrate(a.arm)
    if a.tf:
        tf(a.arm)
    if a.tg:
        tg(a.arm)
    if a.tc:
        tc(a.arm)
    if a.merge:
        OUT.mkdir(parents=True, exist_ok=True)
        res = {k: json.loads((WORK / f"{k}_{a.arm}.json").read_text("utf-8"))
               for k in ("calibrate", "tf", "tg", "tc") if (WORK / f"{k}_{a.arm}.json").exists()}
        # a curva espera × frota na semente 0 do 09/09 (o penhasco), para o relatório e o site
        cliff = []
        for f in sorted(RUNS.glob(f"{a.arm}_{CAL}_*_0.json")):
            r = json.loads(f.read_text("utf-8"))
            cliff.append({"n": r["n"], "mean_wait_18_19": r["mean_wait_18_19"], "wait_by_hour": r["wait_by_hour"],
                          "mean_pickup_min_18_19": r["mean_pickup_min_18_19"]})
        res["cliff_seed0"] = sorted(cliff, key=lambda x: x["n"])
        (OUT / f"e46_{a.arm}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), "utf-8")


if __name__ == "__main__":
    main()
