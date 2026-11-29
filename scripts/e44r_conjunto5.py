"""E44r (PLANO §26.3): o 3f conjunto ajustado nos cinco distritos de Nova York, que é a entrada do motor no E45.

    uv run python scripts/e44r_conjunto5.py --periods tarde      # um período → outputs/e44r/conjunto5_tarde.json
    uv run python scripts/e44r_conjunto5.py --merge              # junta → docs/resultados/e44/conjunto5.json

Não é teste: não há critério. Relata os coeficientes, a plausibilidade e o erro de cada distrito nos dias pares.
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
import e44p_hier as Hs  # noqa: E402

from urbansim.learn import data as D  # noqa: E402
from urbansim.learn import density as Dn  # noqa: E402
from urbansim.learn import friction as F  # noqa: E402
from urbansim.learn import paths as P  # noqa: E402

BOROUGHS = Hs.TRAIN + Hs.TEST
WORK = Path("outputs/e44r")
OUT = Path("docs/resultados/e44/conjunto5.json")


def run(periods) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    scale = Hs.common_scale()  # a mesma escala do §25 (só entra no 3f pela rota média; o 3f não usa ū)
    cities = {b: A.load_city(b) for b in BOROUGHS}
    theta0 = np.mean([cities[b]["theta_osm"] for b in BOROUGHS], axis=0)
    frozen = json.loads(Hs.FROZEN.read_text(encoding="utf-8"))["periods"]
    for p in periods:
        name = D.PERIOD_NAMES[p]
        t0 = time.time()
        tr = [Hs.group(cities[b], b, "treino", p, scale) for b in BOROUGHS]
        m = Dn.fit(tr, theta0, density=False)
        coef3 = np.array(frozen[name]["coef_3f_conjunto"])
        per = {}
        for b in BOROUGHS:
            te = Hs.group(cities[b], b, "teste", p, scale)
            per[b] = {"n_cells": int(len(te.cells)), "conjunto5": F.errors(Dn.predict(te, m["coef"]), te.cells),
                      "conjunto3": F.errors(Dn.predict(te, coef3), te.cells)}
        out = {"period": name, "coef": [float(x) for x in m["coef"]], "readable": Dn.readable(m["coef"]),
               "plausibility": Dn.plausibility(m["coef"]), "readable_conjunto3": Dn.readable(coef3),
               "train_mse": m["train_mse"], "even_days": per, "history": m["history"],
               "seconds": round(time.time() - t0, 1)}
        (WORK / f"conjunto5_{name}.json").write_text(json.dumps(out, ensure_ascii=False, default=float), "utf-8")
        print(f"[{name}] {out['readable']} · " + " · ".join(
            f"{b} {v['conjunto5']['tmean']['median_abs_rel_err']:.3f}" for b, v in per.items())
              + f" · {out['seconds']} s", flush=True)


MODEL = Path("src/urbansim/world/network/friction_models/conjunto5.json")


def merge() -> None:
    rows = {n: json.loads((WORK / f"conjunto5_{n}.json").read_text("utf-8")) for n in D.PERIOD_NAMES}
    OUT.write_text(json.dumps({"boroughs": list(BOROUGHS), "periods": rows}, indent=1, ensure_ascii=False,
                              default=float), encoding="utf-8")
    # o que o motor lê (E45a): θ na ordem de paths.COLUMNS e o tempo fixo, por período
    model = {"source": "PLANO §26.3 (E44r): 3f conjunto, dias ímpares de Manhattan, Brooklyn, Queens, Bronx e "
                       "Staten Island, TLC FHVHV set/2026", "columns": list(P.COLUMNS), "units": "min/km e min",
             "periods": {}}
    for n, r in rows.items():
        c = np.array(r["coef"], float)
        model["periods"][n] = {"theta": [round(float(x), 6) for x in Dn.route_theta(c, 0.0)],
                               "fixed_min": round(float(c[9]), 6), "readable": r["readable"]}
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    MODEL.write_text(json.dumps(model, indent=1, ensure_ascii=False, default=float), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--periods", default=",".join(D.PERIOD_NAMES))
    ap.add_argument("--merge", action="store_true")
    a = ap.parse_args()
    if a.merge:
        merge()
    else:
        run([D.PERIOD_NAMES.index(p) for p in a.periods.split(",")])


if __name__ == "__main__":
    main()
