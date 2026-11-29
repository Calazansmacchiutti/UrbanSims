"""E45a (PLANO §27.3): o atrito aprendido no motor, conferido em Manhattan.

    uv run python scripts/e45a_verifica.py --equiv     # equivalências e coerência da rota (sem viagens)
    uv run python scripts/e45a_verifica.py --sim       # plausibilidade: simulação da tarde contra a TLC (dias pares)
    uv run python scripts/e45a_verifica.py --merge     # junta → docs/resultados/e45/e45a.json

O período é a tarde (16h–20h), a janela da validação de Manhattan (§16), e o traço de pedidos é o do dia 16/09
(par), o mesmo da validação.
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
from urbansim.world.network import friction as Fr
from urbansim.world.network.road import RoadNetwork, load_road_network
from urbansim.world.network.store import NetworkVersion, load_version

OUT = Path("docs/resultados/e45")
WORK = Path("outputs/e45a")
MODEL, PERIOD = "conjunto5", "tarde"
BANDS = ((0, 2), (2, 5), (5, 10))
N_PAIRS = 2000


def equiv() -> dict:
    t0 = time.time()
    net = load_road_network(nyc.PLACE, nyc.VERSION, 1.0, MODEL, PERIOD)
    build_s = time.time() - t0
    rng = np.random.default_rng(0)
    n = len(net.nodes)
    o, d = rng.integers(0, n, N_PAIRS), rng.integers(0, n, N_PAIRS)
    X = net.tg.path_features(net.theta, o, d)
    diff = np.abs(X @ net.theta - net.T[o, d])
    coh = [abs(sum(net.step_times(net.route(int(a), int(b)))) - net.T[a, b]) for a, b in zip(o, d, strict=True)]

    # motor antigo: todas as arestas à mesma velocidade, sem eventos
    ver = load_version(nyc.PLACE, nyc.VERSION)
    arr = dict(ver.arrays)
    arr["edge_speed_kmh"] = np.full(len(arr["edge_km"]), 20.0)
    flat = NetworkVersion(ver.place, ver.id, arr, ver.manifest)
    th = np.array([3.0] * 4 + [0.0] * 4)
    fr = Fr.FrictionRoadNetwork(flat, th, 0.0, np.zeros(n))
    old = RoadNetwork(flat)
    old_diff = float(np.max(np.abs(fr.T - old.T)))
    res = {
        "pairs": N_PAIRS, "build_seconds": round(build_s, 1),
        "learned_max_abs_diff_min": float(diff.max()), "learned_ok": bool(diff.max() < 1e-3),
        "route_max_abs_diff_min": float(max(coh)), "route_ok": bool(max(coh) < 1e-6),
        "old_engine_max_abs_diff_min": old_diff, "old_engine_ok": bool(old_diff < 1e-6),
        "theta": [float(x) for x in net.theta], "fixed_min": net.ride_overhead_min,
        "median_T_min": float(np.median(net.T)),
    }
    print(json.dumps(res, indent=1))
    return res


def _bands(km: np.ndarray, minutes: np.ndarray) -> dict:
    out = {}
    for lo, hi in BANDS:
        m = (km >= lo) & (km < hi)
        out[f"{lo}-{hi}"] = {"n": int(m.sum()), "median_min": float(np.median(minutes[m])) if m.any() else None}
    return out


def sim(seeds: int = 3) -> dict:
    trips, _ = nyc._data()
    t = trips[(trips.request_datetime.dt.day % 2 == 0) & (trips.request_datetime.dt.weekday < 5)
              & (trips.request_datetime.dt.hour >= nyc.H0) & (trips.request_datetime.dt.hour < nyc.H1)
              & (trips.trip_min > 1) & (trips.trip_min < 120)
              & (trips.PULocationID != trips.DOLocationID)]
    tlc = _bands(t.trip_miles.to_numpy(float) * 1.609344, t.trip_min.to_numpy(float))
    n_fleet = json.loads(Path("docs/resultados/nyc_validacao/resultado.json").read_text("utf-8"))["calibration"]["n"]
    km, dur = [], []
    for seed in range(seeds):
        reqs, _, _ = nyc._requests(nyc.VAL_DAY, seed, False)
        cfg = SimConfig(n_vehicles=n_fleet, horizon_min=float((nyc.H1 - nyc.H0) * 60), patience_min=None, seed=seed,
                        road_place=nyc.PLACE, road_version=nyc.VERSION, road_friction=MODEL,
                        road_friction_period=PERIOD)
        log = Simulation(cfg, nyc.NearestVehiclePolicy(), requests=reqs, drivers=nyc.DRIVERS).run().log
        for lg in log.legs:
            if lg.state == "occupied" and not lg.truncated:
                km.append(lg.km)
                dur.append(lg.t_end - lg.t_start)
        print(f"semente {seed}: {len(dur)} viagens com passageiro até agora", flush=True)
    km, dur = np.array(km), np.array(dur)
    simb = _bands(km, dur)
    rows = {}
    for b in simb:
        s, o = simb[b]["median_min"], tlc[b]["median_min"]
        rows[b] = {"sim": s, "tlc": o, "rel": None if s is None or o is None else s / o - 1}
    short_bias = rows["0-2"]["rel"]
    ok = all(r["rel"] is not None and abs(r["rel"]) <= 0.15 for r in rows.values()) and abs(short_bias) <= 0.10
    res = {"fleet": n_fleet, "seeds": seeds, "day": nyc.VAL_DAY, "bands": rows, "sim_counts": simb,
           "tlc_counts": tlc, "short_bias": short_bias, "pass": bool(ok)}
    print(json.dumps(res, indent=1))
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--equiv", action="store_true")
    ap.add_argument("--sim", action="store_true")
    ap.add_argument("--merge", action="store_true")
    a = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    if a.equiv:
        (WORK / "equiv.json").write_text(json.dumps(equiv(), indent=1), "utf-8")
    if a.sim:
        (WORK / "sim.json").write_text(json.dumps(sim(), indent=1), "utf-8")
    if a.merge:
        OUT.mkdir(parents=True, exist_ok=True)
        res = {k: json.loads((WORK / f"{k}.json").read_text("utf-8")) for k in ("equiv", "sim")}
        (OUT / "e45a.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), "utf-8")


if __name__ == "__main__":
    main()
