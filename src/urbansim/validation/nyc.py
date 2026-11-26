"""Validação com dados reais em Manhattan (F1, PLANO §16). As escolhas estão na §16.5, registradas antes de rodar.

Fluxo: velocidade ajustada nos dias ímpares → frota N calibrada para a espera média do dia 09/09 às 18h → com o
mesmo N, o traço do dia 16/09 → testes A (padrão espacial), B (forma), C (tempo de viagem), D (Lei de Little)
e o controle com as origens embaralhadas.
"""

from __future__ import annotations

import json
import math
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from functools import lru_cache

import numpy as np

from urbansim.agents.mediator import DriversConfig
from urbansim.config import SimConfig
from urbansim.core.engine import Simulation
from urbansim.policies.dispatch import NearestVehiclePolicy

PLACE, VERSION = "nyc-manhattan", "f7eb4337a746"
MONTH = "2026-09"
CAL_DAY, VAL_DAY = "2026-09-09", "2026-09-16"
H0, H1 = 16, 20  # janela dos pedidos
M0, M1 = 120.0, 180.0  # medição: 18h–19h, em minutos desde as 16h
REPLICAS = 10
DRIVERS = DriversConfig("segue_oportunidade", zone_km=1.0)

# Critério aprovado (PLANO §16.3, versão rigorosa)
CRIT = {"A_spearman": 0.7, "B_rel": 0.10, "C_median_rel": 0.10, "D_rel": 0.10, "control_A_max": 0.3}


@lru_cache(maxsize=1)
def _data():
    from urbansim.world import tlc
    from urbansim.world.network.road import load_road_network

    d = tlc.tlc_dir()
    zones = tlc.borough_zones(d / "taxi_zone_lookup.csv")
    net = load_road_network(PLACE, VERSION)
    zn = tlc.zone_nodes(net, d / "taxi_zones.zip", zones)
    trips = tlc.load_trips(d / f"fhvhv_tripdata_{MONTH}.parquet", zones)
    return trips, zn


def fit_speed(seed: int = 0) -> dict:
    """``speed_factor`` nos dias ímpares, 16h–20h, dias úteis (§16.5)."""
    from urbansim.world import tlc
    from urbansim.world.network.road import load_road_network

    trips, zn = _data()
    t = trips[
        (trips.request_datetime.dt.day % 2 == 1)
        & (trips.request_datetime.dt.weekday < 5)
        & (trips.request_datetime.dt.hour >= H0)
        & (trips.request_datetime.dt.hour < H1)
    ]
    free, obs = tlc.free_flow_times(t, load_road_network(PLACE, VERSION), zn, np.random.default_rng(seed))
    return {"speed_factor": tlc.fit_speed_factor(free, obs), "trips": int(len(free))}


def test_c(speed_factor: float, seed: int = 1, min_trips: int = 30) -> dict:
    """Teste C nos dias pares: por par de zonas com ≥ 30 viagens, erro relativo das medianas."""
    import pandas as pd

    from urbansim.world.network.road import load_road_network

    trips, zn = _data()
    t = trips[
        (trips.request_datetime.dt.day % 2 == 0)
        & (trips.request_datetime.dt.weekday < 5)
        & (trips.request_datetime.dt.hour >= H0)
        & (trips.request_datetime.dt.hour < H1)
    ]
    counts = t.groupby(["PULocationID", "DOLocationID"]).size()
    keep = counts[counts >= min_trips].index
    t = t.set_index(["PULocationID", "DOLocationID"]).loc[keep].reset_index()
    net = load_road_network(PLACE, VERSION)
    rng = np.random.default_rng(seed)
    rows = []
    for (a, b), grp in t.groupby(["PULocationID", "DOLocationID"]):
        na, nb = zn.get(int(a)), zn.get(int(b))
        if na is None or nb is None:
            continue
        sims = []
        for _ in range(len(grp)):
            o, d = int(na[rng.integers(len(na))]), int(nb[rng.integers(len(nb))])
            if o != d:
                sims.append(net.travel_time(o, d) / speed_factor)
        if sims:
            obs = float(grp.trip_min.median())
            rows.append({"pair": (int(a), int(b)), "obs": obs, "sim": float(np.median(sims))})
    err = pd.Series([abs(r["sim"] - r["obs"]) / r["obs"] for r in rows])
    return {
        "pairs": len(rows),
        "median_rel_error": float(err.median()),
        "p90_rel_error": float(err.quantile(0.9)),
    }


def _requests(day: str, seed: int, shuffle: bool):
    import pandas as pd

    from urbansim.world import tlc

    trips, zn = _data()
    w = tlc.window(trips, day, H0, H1)
    rng = np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(7,)))
    return tlc.trace_requests(w, pd.Timestamp(day) + pd.Timedelta(hours=H0), zn, rng, shuffle_origins=shuffle)


def run_replica(n: int, seed: int, day: str, speed_factor: float, shuffle: bool = False) -> dict:
    """Uma réplica: esperas na medição (com a zona de origem) e carros ocupados na medição."""
    reqs, origin_zone, dropped = _requests(day, seed, shuffle)
    cfg = SimConfig(
        n_vehicles=n,
        horizon_min=float((H1 - H0) * 60),
        patience_min=None,
        seed=seed,
        road_place=PLACE,
        road_version=VERSION,
        road_speed_factor=speed_factor,
    )
    log = Simulation(cfg, NearestVehiclePolicy(), requests=reqs, drivers=DRIVERS).run().log
    waits, zones = [], []
    for r in log.requests:
        if M0 <= r.t_request < M1 and r.t_pickup is not None:
            waits.append(r.t_pickup - r.t_request)
            zones.append(origin_zone[r.request_id])
    unserved = sum(1 for r in log.requests if M0 <= r.t_request < M1 and r.t_pickup is None)
    busy = [b for t, b, _ in log.samples if M0 <= t < M1]
    return {
        "n": n,
        "seed": seed,
        "waits": waits,
        "zones": zones,
        "unserved": unserved,
        "busy_mean": float(np.mean(busy)),
        "dropped": dropped,
    }


def _run_many(args, workers: int):
    if workers <= 1:
        return [run_replica(*a) for a in args]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(_star, args))


def _star(a):
    return run_replica(*a)


def mean_wait(runs) -> float:
    w = np.concatenate([r["waits"] for r in runs])
    return float(w.mean()) if len(w) else math.inf


@dataclass
class Calibration:
    target_mean_wait: float
    n: int
    sim_mean_wait: float
    history: list[tuple[int, float]] = field(default_factory=list)


def calibrate(speed_factor: float, lo: int, hi: int, workers: int = 4, progress=print) -> Calibration:
    """Bisseção na frota: a menor N com espera média simulada ≤ a do dia de calibração (espera cai com N)."""
    from urbansim.world import tlc

    trips, _ = _data()
    target = float(tlc.window(trips, CAL_DAY, 18, 19).wait_min.mean())
    hist = []

    def f(n):
        runs = _run_many([(n, s, CAL_DAY, speed_factor) for s in range(REPLICAS)], workers)
        m = mean_wait(runs)
        hist.append((n, m))
        progress(f"  N = {n}: espera média {m:.2f} min (alvo {target:.2f})")
        return m

    while f(hi) > target:
        lo, hi = hi, hi * 2
    while f(lo) <= target and lo > 1:
        lo, hi = lo // 2, lo
    while hi - lo > max(1, int(0.005 * hi)):  # para em 0,5% de N
        mid = (lo + hi) // 2
        if f(mid) <= target:
            hi = mid
        else:
            lo = mid
    best = min(hist, key=lambda p: abs(p[1] - target))
    return Calibration(target, best[0], best[1], hist)


def spearman(a, b) -> float:
    from scipy.stats import spearmanr

    return float(spearmanr(a, b).statistic)


def validate(speed_factor: float, n: int, workers: int = 4) -> dict:
    """Testes A, B e D no dia de validação, mais o controle embaralhado e a espera média fora da amostra."""
    import pandas as pd

    from urbansim.world import tlc

    trips, _ = _data()
    real = tlc.window(trips, VAL_DAY, 18, 19)
    runs = _run_many([(n, s, VAL_DAY, speed_factor) for s in range(REPLICAS)], workers)
    ctrl = _run_many([(n, s, VAL_DAY, speed_factor, True) for s in range(REPLICAS)], workers)

    def zone_means(rs):
        df = pd.DataFrame(
            {
                "zone": np.concatenate([r["zones"] for r in rs]),
                "wait": np.concatenate([r["waits"] for r in rs]),
            }
        )
        return df.groupby("zone").wait.mean()

    real_counts = real.groupby("PULocationID").size()
    big = real_counts[real_counts >= 200].index
    real_z = real.groupby("PULocationID").wait_min.mean().loc[big]
    sim_z = zone_means(runs).reindex(big)
    ctl_z = zone_means(ctrl).reindex(big)
    ok = sim_z.notna() & ctl_z.notna()
    a = spearman(sim_z[ok], real_z[ok])
    a_ctrl = spearman(ctl_z[ok], real_z[ok])

    w = np.concatenate([r["waits"] for r in runs])
    shape_sim = float(np.quantile(w, 0.9) / np.median(w))
    shape_real = float(real.wait_min.quantile(0.9) / real.wait_min.median())

    lam = len(real) / 60.0
    little_real = lam * float((real.wait_min + real.trip_min).mean())
    little_sim = float(np.mean([r["busy_mean"] for r in runs]))

    return {
        "A": {"spearman": a, "zones": int(ok.sum()), "pass": a >= CRIT["A_spearman"]},
        "control": {"spearman": a_ctrl, "pass": a_ctrl < CRIT["control_A_max"]},
        "B": {
            "sim": shape_sim,
            "real": shape_real,
            "rel": shape_sim / shape_real - 1,
            "pass": abs(shape_sim / shape_real - 1) <= CRIT["B_rel"],
        },
        "D": {
            "sim_busy": little_sim,
            "real_busy": little_real,
            "rel": little_sim / little_real - 1,
            "pass": abs(little_sim / little_real - 1) <= CRIT["D_rel"],
        },
        "out_of_sample_mean_wait": {"sim": float(w.mean()), "real": float(real.wait_min.mean())},
        "sim_quantiles": {q: float(np.quantile(w, q)) for q in (0.5, 0.9)},
        "real_quantiles": {q: float(real.wait_min.quantile(q)) for q in (0.5, 0.9)},
        "unserved_share": float(np.mean([r["unserved"] for r in runs]) / max(1, len(real))),
        "zone_table": pd.DataFrame({"real": real_z, "sim": sim_z, "control": ctl_z})
        .round(3)
        .reset_index()
        .to_dict("records"),
    }


def to_json(obj) -> str:
    return json.dumps(
        obj if not hasattr(obj, "__dataclass_fields__") else asdict(obj),
        indent=2,
        ensure_ascii=False,
        default=str,
    )


def run_all(out: str, workers: int = 4, lo: int = 4000, hi: int = 8000, progress=print) -> dict:
    """A validação inteira da §16.5, gravando resultado.json em ``out``."""
    from pathlib import Path

    outdir = Path(out)
    outdir.mkdir(parents=True, exist_ok=True)
    sp = fit_speed()
    progress(f"speed_factor = {sp['speed_factor']:.4f} ({sp['trips']} viagens dos dias ímpares)")
    c = test_c(sp["speed_factor"])
    c["pass"] = c["median_rel_error"] <= CRIT["C_median_rel"]
    progress(f"teste C: erro mediano {c['median_rel_error']:.1%} em {c['pairs']} pares de zonas")
    cal = calibrate(sp["speed_factor"], lo, hi, workers, progress)
    progress(
        f"frota calibrada: N = {cal.n} (espera {cal.sim_mean_wait:.2f} contra {cal.target_mean_wait:.2f})"
    )
    val = validate(sp["speed_factor"], cal.n, workers)
    res = {"criteria": CRIT, "speed": sp, "C": c, "calibration": asdict(cal), "validation": val}
    (outdir / "resultado.json").write_text(
        json.dumps(res, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
    )
    return res
