"""E44o (PLANO §25.3): separar o tempo fixo pela distância de cada viagem, em dois estágios.

Estágio 1. Dentro de uma célula (par de zonas e período), as viagens variam de distância. A reta mediana
"duração contra distância" tem inclinação = ritmo e semáforo por km, e intercepto = o que não cresce com a
distância: o tempo fixo, mais as conversões da rota (corrigidas com o c do 3f conjunto). a(ū) = a₀(1 − ū) + a₁ū sai de mínimos
quadrados ponderados pelas viagens, direto nas células dos distritos de treino.

Estágio 2. O 3d do §23 com a(ū) preso: só ritmo, semáforo, cruzamento e conversão são ajustados (BVLS com ponto
fixo de rotas, como em ``density.fit``).

Defesa contra erro na distância: a regressão inversa (distância contra duração) dá a inclinação do outro
extremo (limite de Frisch). O intercepto dela é reportado, mas não entra no estágio 2.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import lsq_linear

from urbansim.learn import density as Dn
from urbansim.learn import friction as F

MIN_TRIPS = 50
MIN_IQR_KM = 0.3


def median_line(x: np.ndarray, y: np.ndarray, iters: int = 50, eps: float = 1e-6) -> tuple[float, float]:
    """Reta mediana y ≈ α + βx (regressão quantílica em τ = 0,5) por mínimos quadrados reponderados."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    M = np.column_stack([np.ones_like(x), x])
    b = np.linalg.lstsq(M, y, rcond=None)[0]
    for _ in range(iters):
        w = 1.0 / np.maximum(np.abs(y - M @ b), eps)
        sw = np.sqrt(w)
        nb = np.linalg.lstsq(M * sw[:, None], y * sw, rcond=None)[0]
        if np.max(np.abs(nb - b)) < 1e-7:
            b = nb
            break
        b = nb
    return float(b[0]), float(b[1])


def clean_trips(trips: pd.DataFrame) -> pd.DataFrame:
    """Dias ímpares (treino) com os filtros das células (``data.build_cells``)."""
    t = trips
    keep = ((t["trip_min"] > 1) & (t["trip_min"] < 120) & (t["trip_km"] > 0) & (t["trip_km"] < 30)
            & (t["PULocationID"] != t["DOLocationID"]) & t["odd"])
    return t.loc[keep, ["PULocationID", "DOLocationID", "period", "trip_km", "trip_min"]]


def cell_intercepts(trips: pd.DataFrame, min_trips: int = MIN_TRIPS, min_iqr: float = MIN_IQR_KM) -> pd.DataFrame:
    """Uma linha por célula válida: intercepto e inclinação da reta direta e o intercepto da inversa."""
    rows = []
    for (pu, do, per), g in trips.groupby(["PULocationID", "DOLocationID", "period"], sort=False):
        if len(g) < min_trips:
            continue
        km, t = g["trip_km"].to_numpy(float), g["trip_min"].to_numpy(float)
        q1, q3 = np.percentile(km, [25, 75])
        if q3 - q1 < min_iqr:
            continue
        a, b = median_line(km, t)
        g0, d = median_line(t, km)  # km ≈ γ + δ t  →  t ≈ (km − γ)/δ
        b_rev = 1.0 / d if d > 1e-9 else np.inf
        a_rev = float(np.median(t) - b_rev * np.median(km)) if np.isfinite(b_rev) else np.nan
        rows.append({"pu": int(pu), "do": int(do), "period": int(per), "n": len(g), "km_med": float(np.median(km)),
                     "alpha": a, "beta": b, "alpha_rev": a_rev, "beta_rev": b_rev})
    return pd.DataFrame(rows, columns=["pu", "do", "period", "n", "km_med", "alpha", "beta", "alpha_rev",
                                       "beta_rev"])


def fit_a_line(cells: pd.DataFrame, u_cell: np.ndarray, value: str = "a_cell") -> tuple[float, float]:
    """a₀ e a₁ por mínimos quadrados ponderados pelas viagens: fixo da célula ≈ a₀(1 − ū) + a₁ū.

    Ajusta direto nas células, com o ū de cada uma (média da origem e do destino), que é a forma do modelo. Uma
    média por zona antes do ajuste misturaria o u das zonas parceiras e achataria a reta (o teste sintético
    mostrou o viés).
    """
    a = cells[value].to_numpy(float)
    u = np.asarray(u_cell, float)
    w = cells["n"].to_numpy(float)
    ok = np.isfinite(a) & np.isfinite(u)
    M = np.column_stack([1 - u[ok], u[ok]]) * np.sqrt(w[ok])[:, None]
    c = np.linalg.lstsq(M, a[ok] * np.sqrt(w[ok]), rcond=None)[0]
    return float(c[0]), float(c[1])


def _solve_fixed_a(Z: np.ndarray, y: np.ndarray, w: np.ndarray, a0: float, a1: float) -> np.ndarray:
    """BVLS com as duas colunas do fixo (1 − u, u) presas em a₀ e a₁. Z vem de ``density.columns``."""
    yy = y - a0 * Z[:, 9] - a1 * Z[:, 10]
    lo = np.zeros(9)
    lo[:4] = F.MIN_PACE
    sw = np.sqrt(w)
    res = lsq_linear(Z[:, :9] * sw[:, None], yy * sw, bounds=(lo, np.full(9, np.inf)), method="bvls")
    return np.array([*res.x, a0, a1])


def fit_fixed_a(groups: list[Dn.Group], theta0: np.ndarray, a0: float, a1: float) -> dict:
    """Estágio 2: ponto fixo de rotas + BVLS com a(ū) preso, dos dois pontos de partida do §23."""
    y = np.concatenate([g.cells["tmean"].to_numpy(float) for g in groups])
    w = np.concatenate([np.minimum(g.cells["n"].to_numpy(float), F.W_CAP) for g in groups])
    starts = {
        "osm": np.array([*theta0[:4], 0, 0, 0, 0, 0, a0, a1], float),
        "meio": np.array([*theta0[:4], 15 / 60, 15 / 60, 4 / 60, 4 / 60, 8 / 60, a0, a1], float),
    }
    best, history = None, []
    for name, coef in starts.items():
        for it in range(1, F.MAX_ITER + 1):
            new = _solve_fixed_a(np.vstack([g.stack(coef, True) for g in groups]), y, w, a0, a1)
            change = float(np.max(np.abs(new - coef) / np.maximum(np.abs(coef), 1e-3)))
            history.append({"start": name, "iter": it, "max_rel_change": round(change, 4)})
            coef = new if it < 3 else 0.5 * (coef + new)
            if change < F.TOL:
                break
        coef = _solve_fixed_a(np.vstack([g.stack(coef, True) for g in groups]), y, w, a0, a1)
        mse = Dn._mse(groups, coef, True)
        history.append({"start": name, "final_mse": round(mse, 4)})
        if best is None or mse < best[0]:
            best = (mse, coef)
    return {"coef": best[1], "train_mse": best[0], "history": history}
