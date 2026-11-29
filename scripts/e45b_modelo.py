"""E45b (PLANO §27.5): exporta o modelo de embarque que o motor lê.

O mesmo ajuste do T4b da Lyft (learn.boarding.fit, dias ímpares de Manhattan, amostra de 60 mil, semente 0): a
mediana por local e período. Mais a função de quantis empírica da Lyft em Manhattan (dias ímpares), por período, em
201 pontos, que dá a forma e a cauda globais.

    uv run python scripts/e45b_modelo.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import e44_embarque_empresa as E  # noqa: E402

from urbansim.learn import boarding as B  # noqa: E402
from urbansim.learn import data as D  # noqa: E402

OUT = Path("src/urbansim/world/stops_models/lyft_t4b.json")
COMP = "HV0005"
U = np.linspace(0.0, 1.0, 201)


def main() -> None:
    zf = E.zone_feat("nyc-manhattan", "Manhattan")
    man, _ = B.clean(D.load_trips(D.borough("Manhattan"), set(range(1, 266))))
    man = man[man["PULocationID"].isin(zf)]
    tr = man[(man["hvfhs_license_num"] == COMP) & man["odd"]]
    m = B.fit(tr, zf, [COMP])[0.5]
    q = {p: np.quantile(tr.loc[tr["period"] == i, "board_min"].to_numpy(float), U).round(5).tolist()
         for i, p in enumerate(D.PERIOD_NAMES)}
    model = {
        "source": "PLANO §27.5 (E45b): T4b da Lyft (HV0005), dias ímpares de Manhattan, TLC FHVHV set/2026",
        "feature_cols": list(B.ZONE_COLS), "radius_km": 0.65, "periods": list(D.PERIOD_NAMES),
        "coef_names": [*B.ZONE_COLS, "frac_arterial", *[f"periodo_{p}" for p in D.PERIOD_NAMES[1:]]],
        "coef": [round(float(c), 6) for c in m.coef_], "intercept": round(float(m.intercept_), 6),
        "u": U.round(4).tolist(), "quantiles_min": q, "n_train": int(len(tr)),
    }
    OUT.write_text(json.dumps(model, indent=1, ensure_ascii=False), encoding="utf-8")
    print({p: (v[100], v[180]) for p, v in q.items()}, model["coef"], model["intercept"])


if __name__ == "__main__":
    main()
