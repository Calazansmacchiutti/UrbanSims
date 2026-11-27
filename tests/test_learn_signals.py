"""E44d: classificador de semáforo, nas partes que não dependem de dado real."""

from types import SimpleNamespace

import numpy as np
import pytest

from urbansim.learn import signals as S


def tiny_net():
    # cruz: 0 no centro; N–S primária de mão dupla; L–O residencial de mão única (1 → 0 → 2 não; 3 → 0 → 4)
    xy_x = np.array([0.0, 0.0, 0.0, 1.0, -1.0])
    xy_y = np.array([0.0, 1.0, -1.0, 0.0, 0.0])
    u = np.array([0, 1, 0, 2, 3, 0])
    v = np.array([1, 0, 2, 0, 0, 4])
    hw = np.array(["primary"] * 4 + ["residential"] * 2)
    sp = np.array([50.0] * 4 + [25.0] * 2)
    return SimpleNamespace(
        arrays={"node_x_km": xy_x, "node_y_km": xy_y, "edge_u": u, "edge_v": v, "edge_highway": hw, "edge_speed_kmh": sp}
    )


def test_structure_features_of_a_cross():
    X = S.structure_features(tiny_net())
    grau, rmax, rmin, nart, ow, ang, vmax = X[0]
    assert grau == 4 and rmax == 4 and rmin == 1 and nart == 2
    assert ow == pytest.approx(0.5)  # 2 das 4 ligações são de mão única
    assert ang == pytest.approx(90.0) and vmax == 50.0
    assert X[1][0] == 1  # ponta de rua


def test_rule_baseline():
    X = np.array([[4, 4, 1, 2, 0, 90, 50], [4, 1, 1, 0, 0, 90, 25], [3, 4, 4, 3, 0, 90, 50]], dtype=float)
    assert S.rule_baseline(X).tolist() == [1, 0, 0]


def test_spatial_folds_keep_blocks_together():
    xy = np.array([[0.1, 0.1], [0.9, 0.2], [1.5, 0.1], [0.2, 0.95]])
    f = S.spatial_folds(xy, block_km=1.0, k=5, seed=0)
    assert f[0] == f[1] == f[3]


def test_precision_recall_and_threshold():
    y = np.array([1, 1, 0, 0])
    pr = S.precision_recall(y, np.array([1, 0, 1, 0]))
    assert pr["precision"] == 0.5 and pr["recall"] == 0.5
    t = S.choose_threshold(y, np.array([0.9, 0.8, 0.3, 0.1]))
    assert 0.3 < t <= 0.8


def test_completed_signal_keeps_tags_and_fills_intersections():
    fv = SimpleNamespace(arrays={"n_semaforo": np.array([1, 0, 0, 0])})
    p = S.completed_signal(fv, np.array([0.2, 0.7, 0.7, 0.4]), np.array([4, 4, 2, 3]))
    assert p.tolist() == [1.0, 0.7, 0.0, 0.4]


def _shifted(pi_train, pi_new, n=40_000, seed=0):
    """Duas gaussianas com p(x | y) fixo; só a taxa de base muda. Posterior exato sob pi_train."""
    rng = np.random.default_rng(seed)
    y = (rng.random(n) < pi_new).astype(int)
    x = rng.normal(np.where(y == 1, 1.0, -1.0), 1.0)
    lr = np.exp(2 * x)  # p(x|1)/p(x|0) para médias ±1 e variância 1
    post = pi_train * lr / (pi_train * lr + (1 - pi_train))
    return y, post


def test_adjust_prior_identity_and_direction():
    p = np.array([0.1, 0.5, 0.9])
    assert np.allclose(S.adjust_prior(p, 0.7, 0.7), p)
    lower = S.adjust_prior(p, 0.7, 0.2)
    assert (lower < p).all() and S.adjust_prior(np.array([0.7]), 0.7, 0.2)[0] == pytest.approx(0.2)


@pytest.mark.parametrize("pi_new", [0.13, 0.21, 0.51])
def test_em_recovers_a_lower_base_rate(pi_new):
    y, post = _shifted(0.77, pi_new)
    est, it = S.em_prior(post, 0.77)
    assert est == pytest.approx(y.mean(), abs=0.02) and it < 1000
    adj = S.adjust_prior(post, 0.77, est)
    assert adj.mean() == pytest.approx(est, abs=1e-4)


def test_bbse_recovers_base_rate():
    y_tr, p_tr = _shifted(0.77, 0.77, seed=1)
    y_new, p_new = _shifted(0.77, 0.2, seed=2)
    est = S.bbse_prior(y_tr, (p_tr >= 0.5).astype(int), (p_new >= 0.5).astype(int))
    assert est == pytest.approx(y_new.mean(), abs=0.02)
