"""E44c: o ponto fixo recupera parâmetros conhecidos num grafo sintético."""

import numpy as np
import pandas as pd
import pytest

from urbansim.learn import friction as F
from urbansim.learn import paths as P


def synthetic(n=8, seed=1):
    """Grade n×n com avenidas (primary) a cada 3 linhas e o resto residencial; semáforo nas avenidas."""
    rng = np.random.default_rng(seed)
    xy = np.array([[x * 0.2, y * 0.1] for y in range(n) for x in range(n)], dtype=float)
    u, v, hw = [], [], []
    for y in range(n):
        for x in range(n):
            i = n * y + x
            for j, horiz in ((i + 1, True), (i + n, False)):
                if (horiz and x == n - 1) or (not horiz and y == n - 1):
                    continue
                kind = "primary" if (horiz and y % 3 == 0) or (not horiz and x % 3 == 0) else "residential"
                u += [i, j]
                v += [j, i]
                hw += [kind, kind]
    u, v, hw = np.array(u), np.array(v), np.array(hw)
    km = np.hypot(*(xy[v] - xy[u]).T)
    sig = np.array([1.0 if (i % n) % 3 == 0 and (i // n) % 3 == 0 else 0.0 for i in range(n * n)])
    tg = P.build_turn_graph(xy, u, v, km, hw, sig)
    lab = rng.integers(0, 12, n * n)
    zones = {z: np.flatnonzero(lab == z) for z in range(12) if (lab == z).any()}
    sampled = {z: rng.choice(nodes, 10) for z, nodes in zones.items()}
    return tg, sampled


TRUE = np.array([60 / 50, 60 / 25, 60 / 20, 60 / 15, 20 / 60, 8 / 60, 2 / 60, 10 / 60])
A_TRUE = 2.3


def cells_from(design, theta, a):
    X = design.features(theta)
    y = X @ theta + a
    return pd.DataFrame(
        {"pu": design.pairs[:, 0], "do": design.pairs[:, 1], "n": 100, "tmean": y, "tmed": y, "km_med": 1.0}
    )


def test_fixed_point_recovers_known_parameters():
    tg, sampled = synthetic()
    pairs = np.array([(a, b) for a in sampled for b in sampled if a != b])
    design = F.PairDesign(tg, sampled, pairs)
    cells = cells_from(design, TRUE, A_TRUE)
    theta0 = np.array([1.0, 1.0, 1.0, 1.0, 0, 0, 0, 0])
    fit = F.fit_period(design, cells, level=3, period=0, theta0=theta0)
    pred = F.predict(design, fit, cells)
    np.testing.assert_allclose(pred, cells["tmean"], rtol=0.02)
    assert fit.intercept == pytest.approx(A_TRUE, abs=0.3)
    assert fit.theta[4] == pytest.approx(TRUE[4], rel=0.25)  # semáforo
    assert fit.iterations <= F.MAX_ITER


def test_level_zero_is_affine_on_route_km():
    tg, sampled = synthetic()
    pairs = np.array([(a, b) for a in sampled for b in sampled if a != b])
    design = F.PairDesign(tg, sampled, pairs)
    theta_route = np.array([1.0, 1.0, 1.0, 1.0, 0, 0, 0, 0])
    km = design.features(theta_route)[:, :4].sum(axis=1)
    cells = pd.DataFrame({"pu": pairs[:, 0], "do": pairs[:, 1], "n": 50, "tmean": 1.5 + 3.0 * km, "tmed": 0, "km_med": 1})
    fit = F.fit_period(design, cells, level=0, period=0, theta0=theta_route)
    assert fit.theta[0] == pytest.approx(3.0, rel=1e-6) and fit.intercept == pytest.approx(1.5, abs=1e-6)


def test_readable_and_plausibility():
    r = F.readable(TRUE, 1.0)
    assert r["v_expressa_kmh"] == pytest.approx(50.0) and r["semaforo_s"] == pytest.approx(20.0)
    ok = F.plausibility(TRUE, 3, used_km=np.ones(4) * 10)
    assert ok["all_ok"]
    bad = TRUE.copy()
    bad[4] = 3.0  # 180 s por semáforo
    assert not F.plausibility(bad, 3, used_km=np.ones(4) * 10)["semaforo"]["ok"]


def test_errors_short_bias_sign():
    cells = pd.DataFrame({"tmean": [10.0, 10.0], "tmed": [8.0, 8.0], "km_med": [1.0, 5.0]})
    e = F.errors(np.array([11.0, 9.0]), cells)
    assert e["tmean"]["short_bias"] == pytest.approx(0.1)
    assert e["tmean"]["median_abs_rel_err"] == pytest.approx(0.1)


def test_fit_roundtrip_through_dict():
    fit = F.Fit(3, 2, TRUE.copy(), 1.25, 4, [], None)
    back = F.fit_from_dict(fit.as_dict())
    np.testing.assert_array_equal(back.theta, TRUE)
    assert back.intercept == 1.25 and back.level == 3 and back.route is None
    f0 = F.fit_from_dict(F.Fit(0, 1, TRUE.copy(), 0.5, 1, [], TRUE * 2).as_dict())
    np.testing.assert_array_equal(f0.route_theta(), TRUE * 2)


def test_merged_level_shares_one_coefficient():
    tg, sampled = synthetic()
    pairs = np.array([(a, b) for a in sampled for b in sampled if a != b])
    design = F.PairDesign(tg, sampled, pairs)
    th = TRUE.copy()
    th[6] = th[5]  # verdade com p1 = p2
    cells = cells_from(design, th, A_TRUE)
    fit = F.fit_period(design, cells, level=6, period=0, theta0=np.array([1.0, 1, 1, 1, 0, 0, 0, 0]))
    assert fit.theta[5] == fit.theta[6]
    np.testing.assert_allclose(F.predict(design, fit, cells), cells["tmean"], rtol=0.02)
    assert "cruz_igual+cruz_menor" in F.plausibility(fit.theta, 6, np.ones(4) * 10)


def test_features_are_memoized():
    tg, sampled = synthetic()
    design = F.PairDesign(tg, sampled, np.array([(0, 1), (1, 2)]))
    a = design.features(TRUE)
    assert design.features(TRUE.copy()) is a
