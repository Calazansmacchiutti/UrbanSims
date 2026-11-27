"""E44d: tempo de embarque, com dados sintéticos de quantis conhecidos."""

import numpy as np
import pandas as pd
import pytest

from urbansim.learn import boarding as B


def synthetic(n=6000, seed=0):
    rng = np.random.default_rng(seed)
    zone_feat = {1: np.array([0.0] * 7 + [0.0]), 2: np.array([2.0] * 7 + [1.0])}
    z = rng.choice([1, 2], n)
    comp = rng.choice(["HV0003", "HV0005"], n)
    # exponencial: mediana = ln2·escala; a zona 2 e a HV0005 embarcam mais devagar
    scale = 0.6 + 0.6 * (z == 2) + 0.4 * (comp == "HV0005")
    t = pd.DataFrame({"PULocationID": z, "period": 0, "hvfhs_license_num": comp, "board_min": rng.exponential(scale)})
    return t, zone_feat


def test_quantile_regression_recovers_zone_and_company_effects():
    t, zf = synthetic()
    comps = ["HV0003", "HV0005"]
    m = B.fit(t, zf, comps, n_sample=6000)
    p = B.predict_zone(m, zf, [1, 2], 0, comps, [1.0, 0.0])
    assert p[0.5][0] == pytest.approx(np.log(2) * 0.6, rel=0.15)
    assert p[0.5][1] == pytest.approx(np.log(2) * 1.2, rel=0.15)
    assert p[0.9][1] == pytest.approx(np.log(10) * 1.2, rel=0.15)
    lyft = B.predict_zone(m, zf, [1], 0, comps, [0.0, 1.0])[0.5][0]
    assert lyft > p[0.5][0]


def test_clean_drops_negative_and_long():
    t = pd.DataFrame({"board_min": [-1.0, 0.5, 20.0, np.nan, 3.0]})
    kept, info = B.clean(t)
    assert len(kept) == 2 and info["dropped_share"] == pytest.approx(0.6)


def test_zone_quantiles_min_count():
    t = pd.DataFrame({"PULocationID": [1] * 300 + [2] * 10, "period": 0, "board_min": np.arange(310) / 100})
    q = B.zone_quantiles(t, min_n=200)
    assert list(q) == [(1, 0)] and q[(1, 0)][2] == 300


def test_single_company_fit():
    t, zf = synthetic()
    t = t[t["hvfhs_license_num"] == "HV0005"]
    m = B.fit(t, zf, ["HV0005"], n_sample=4000)
    p = B.predict_zone(m, zf, [1, 2], 0, ["HV0005"], [1.0])
    assert p[0.5][1] == pytest.approx(np.log(2) * 1.6, rel=0.15)
