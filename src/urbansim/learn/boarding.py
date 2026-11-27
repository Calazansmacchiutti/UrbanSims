"""Modelo 2 do E44: tempo de parar e embarcar (PLANO §21.4).

Alvo: ``pickup − on_scene`` de cada viagem (min), entre 0 e 15 min (o resto é erro de carimbo; a fração fica no
relatório). Regressão quantílica linear (Koenker e Bassett, 1978) na mediana e no p90, condicionada ao local da
zona de embarque e ao período. As características do local vêm só da camada 1 (média por zona das feições dos
cruzamentos), então existem em qualquer cidade.

A empresa (HV0003 Uber, HV0005 Lyft) entra como indicadora para não contaminar os outros coeficientes; na
aplicação usa-se a mistura de empresas **de Manhattan** (nada da cidade de teste), como média das previsões
ponderada pela participação de cada empresa.
"""

from __future__ import annotations

import numpy as np

from urbansim.learn import data as D

ZONE_COLS = (
    "n_comercio_r250",
    "n_alimentacao_r250",
    "n_hotel_r250",
    "n_escritorio_r250",
    "n_estacionamento_r250",
    "n_meio_fio_r250",
    "n_estacao_trilhos_r250",
)
MAX_MIN = 15.0
QUANTILES = (0.5, 0.9)


def zone_table(net, fv, zmap) -> dict[int, np.ndarray]:
    """Por zona: log(1 + média das contagens a 250 m) de cada feição, e a fração de cruzamentos em arterial ou mais."""
    from urbansim.learn import signals as S

    st = S.structure_features(net)
    means = D.zone_means(fv.arrays, zmap, ZONE_COLS)
    out = {}
    for z, nodes in zmap.items():
        arterial = float((st[nodes, 1] >= 3).mean())
        out[z] = np.concatenate([np.log1p(means[z]), [arterial]])
    return out


def design(zone_feat: dict[int, np.ndarray], zones: np.ndarray, periods: np.ndarray, company: np.ndarray, companies):
    Z = np.vstack([zone_feat[int(z)] for z in zones])
    per = np.column_stack([(periods == p).astype(float) for p in range(1, len(D.PERIOD_NAMES))])
    comp = np.column_stack([(company == c).astype(float) for c in companies[1:]])
    return np.column_stack([Z, per, comp])


def clean(trips):
    b = trips["board_min"]
    ok = b.notna() & (b >= 0) & (b <= MAX_MIN)
    return trips[ok], {"dropped_share": round(float(1 - ok.mean()), 4), "n": int(ok.sum())}


def fit(trips, zone_feat, companies, n_sample: int = 60_000, seed: int = 0) -> dict:
    from sklearn.linear_model import QuantileRegressor

    t = trips.sample(min(n_sample, len(trips)), random_state=seed)
    X = design(zone_feat, t["PULocationID"].to_numpy(), t["period"].to_numpy(), t["hvfhs_license_num"].to_numpy(), companies)
    y = t["board_min"].to_numpy(float)
    models = {}
    for q in QUANTILES:
        models[q] = QuantileRegressor(quantile=q, alpha=0.0, solver="highs").fit(X, y)
    return models


def predict_zone(models, zone_feat, zones, period: int, companies, shares) -> dict[float, np.ndarray]:
    """Quantis previstos por zona num período, com a mistura de empresas ``shares``."""
    out = {}
    for q, m in models.items():
        acc = np.zeros(len(zones))
        for c, s in zip(companies, shares, strict=True):
            X = design(zone_feat, np.asarray(zones), np.full(len(zones), period), np.full(len(zones), c), companies)
            acc += s * m.predict(X)
        out[q] = acc
    return out


def zone_quantiles(trips, min_n: int = 200) -> dict:
    """Quantis observados por (zona, período) com pelo menos ``min_n`` embarques."""
    g = trips.groupby(["PULocationID", "period"])["board_min"]
    n = g.size()
    q50 = g.quantile(0.5)
    q90 = g.quantile(0.9)
    keep = n[n >= min_n].index
    return {k: (float(q50[k]), float(q90[k]), int(n[k])) for k in keep}


def rel_err(pred: np.ndarray, obs: np.ndarray) -> dict:
    r = pred / obs - 1.0
    return {"median_abs_rel_err": round(float(np.median(np.abs(r))), 4), "median_bias": round(float(np.median(r)), 4),
            "n": int(len(obs))}
