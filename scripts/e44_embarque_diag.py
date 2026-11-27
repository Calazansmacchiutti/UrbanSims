"""E44g, passo D (PLANO §22.4): o pico da Uber em 120 s é comportamento ou carimbo?

Comportamento (o passageiro corre para não pagar a espera): massa acumulada **antes** de 120 s, que varia com o
local e a hora. Carimbo: um átomo **exato** em 120–122 s, sem rampa antes, com fração estável em zonas e horas.
Roda antes do modelo e só descreve; grava docs/resultados/e44/embarque_diag.json.

Uso: uv run python scripts/e44_embarque_diag.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from urbansim.learn import data as D

OUT = Path("docs/resultados/e44")
SPIKE = (120, 122)  # segundos, inclusive
NAMES = {"HV0003": "Uber", "HV0005": "Lyft"}


def describe(t, label):
    out = {}
    for comp, g in t.groupby("hvfhs_license_num"):
        s = np.round(g["board_s"].to_numpy()).astype(int)
        s = s[(s >= 0) & (s <= 900)]
        n = len(s)
        hist = np.bincount(np.clip(s, 0, 300), minlength=301)[:301] / n
        spike = (s >= SPIKE[0]) & (s <= SPIKE[1])
        per_s = lambda a, b, s=s: float(((s >= a) & (s <= b)).mean() / (b - a + 1))  # noqa: E731
        g = g.assign(spike=((g["board_s"].round() >= SPIKE[0]) & (g["board_s"].round() <= SPIKE[1])).to_numpy())
        by_hour = g.groupby("hour")["spike"].mean()
        zn = g.groupby("PULocationID")["spike"].agg(["mean", "size"])
        zn = zn[zn["size"] >= 2000]
        zmed = g.groupby("PULocationID")["board_s"].median().reindex(zn.index)
        sub = g[g["spike"]]
        rest = g[~g["spike"] & (g["board_s"] > 0)]
        r = {
            "n": n,
            "share_zero": round(float((s == 0).mean()), 4),
            "share_spike_120_122": round(float(spike.mean()), 4),
            "density_per_s": {"60-99": round(per_s(60, 99), 5), "100-119": round(per_s(100, 119), 5),
                              "120-122": round(per_s(*SPIKE), 5), "123-142": round(per_s(123, 142), 5),
                              "143-182": round(per_s(143, 182), 5)},
            "spike_by_hour": {"min": round(float(by_hour.min()), 4), "max": round(float(by_hour.max()), 4),
                              "cv": round(float(by_hour.std() / by_hour.mean()), 3) if by_hour.mean() else None},
            "spike_by_zone": {"zones": int(len(zn)), "p10": round(float(zn["mean"].quantile(0.1)), 4),
                              "p90": round(float(zn["mean"].quantile(0.9)), 4),
                              "corr_with_zone_median_board": round(float(np.corrcoef(zn["mean"], zmed)[0, 1]), 3)
                              if len(zn) > 2 else None},
            "arrival_min_median": {"spike": round(float(sub["arrive_min"].median()), 2) if len(sub) else None,
                                   "others": round(float(rest["arrive_min"].median()), 2)},
            "subsecond_share": round(float((g["on_scene_datetime"].dt.microsecond != 0).mean()), 4),
            "hist_0_300_s": [round(float(x), 5) for x in hist],
        }
        out[NAMES.get(comp, comp)] = r
        d = r["density_per_s"]
        print(f"[{label}] {NAMES.get(comp, comp)}: n {n:,} · 0 s {r['share_zero']:.1%} · 120–122 s "
              f"{r['share_spike_120_122']:.1%} · densidade/s 60–99 {d['60-99']:.4f}, 100–119 {d['100-119']:.4f}, "
              f"120–122 {d['120-122']:.4f}, 123–142 {d['123-142']:.4f}, 143–182 {d['143-182']:.4f}")
        print(f"      pico por hora {r['spike_by_hour']} · por zona {r['spike_by_zone']} · "
              f"chegada (on_scene − pedido) mediana {r['arrival_min_median']}")
    return out


def main() -> None:
    res = {}
    all_zones = set(range(1, 266))
    for b in ("Manhattan", "Brooklyn"):
        t = D.load_trips(D.borough(b), all_zones)
        t = t[t["on_scene_datetime"].notna()].copy()
        t["board_s"] = t["board_min"] * 60
        t["arrive_min"] = (t["on_scene_datetime"] - t["request_datetime"]).dt.total_seconds() / 60
        res[b] = describe(t, b)
    (OUT / "embarque_diag.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
