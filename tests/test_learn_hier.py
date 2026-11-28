"""E44p: a média comum, os priors, a faixa de 80% e a escolha de λ (§25.5)."""

import numpy as np
from test_learn_density import TRUE

from urbansim.learn import hier as H
from urbansim.learn import paths as P


def test_tight_tau_follows_data_wide_tau_follows_prior():
    th = np.array([0.30, 0.35, 0.40])  # semáforo em min: 18, 21, 24 s
    m_tight, sd_tight = H.posterior_mu(th, 0.01, 4)
    assert abs(m_tight - 0.35) < 0.01 and sd_tight < 0.01
    m_wide, _ = H.posterior_mu(np.array([1.5, 1.5, 1.5]), 50.0, 4)
    mode_prior = H.S_MEDIAN * np.exp(-H.S_SDLOG**2)  # moda da lognormal
    assert abs(m_wide - mode_prior) < 0.01


def test_uniform_prior_truncates_to_support():
    m, _ = H.posterior_mu(np.array([0.6, 0.7, 0.8]), 0.01, 8)  # conversão acima de 30 s
    assert m <= 0.5 + 1e-9
    m, _ = H.posterior_mu(np.array([0.5, 0.5, 0.5]), 0.01, 0)  # ritmo de 120 km/h, fora de 8–60 km/h
    assert abs(m - H.PACE_LO) < 1e-6


def test_fit_mu_shapes_and_fixed_time():
    theta = np.vstack([TRUE, TRUE * 1.1, TRUE * 0.9])
    mu, sd = H.fit_mu(theta, 0.05)
    assert mu.shape == (11,) and sd.shape == (11,)
    assert abs(mu[10] - TRUE[10]) < 0.2


def test_samples_respect_bounds_and_interval_covers():
    rng = np.random.default_rng(0)
    n = 500
    X = np.zeros((n, len(P.COLUMNS)))
    X[:, :4] = rng.uniform(0, 3, (n, 4))
    X[:, 4:] = rng.integers(0, 15, (n, 4))
    u = rng.uniform(0, 1, n)
    mu = TRUE.copy()
    s = H.sample_theta(mu, np.zeros(11), 0.2, n=300)
    assert np.all(s >= H.LOWER)
    lohi = H.interval(X, u, s)
    assert np.all(lohi[0] <= lohi[1])
    point = H.times_from_X(X, u, mu)
    assert H.coverage(lohi, point) > 0.9


def test_choose_lambda_prefers_small_when_boroughs_agree():
    rng = np.random.default_rng(1)
    n = 400
    X = np.zeros((n, len(P.COLUMNS)))
    X[:, :4] = rng.uniform(0, 3, (n, 4))
    X[:, 4:] = rng.integers(0, 15, (n, 4))
    u = rng.uniform(0, 1, n)
    y = H.times_from_X(X, u, TRUE)
    theta = {b: TRUE for b in ("A", "B", "C")}
    r = H.choose_lambda(theta, {b: (X, u, y) for b in theta})
    assert r["lambda"] == min(H.LAMBDAS)
