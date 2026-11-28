import numpy as np

from urbansim.learn import profile as Pr


def _design(n=3000, collinear=False, seed=0):
    rng = np.random.default_rng(seed)
    km = rng.uniform(0.2, 3.0, size=(n, 4))
    u = rng.uniform(0, 1, n)
    S = rng.poisson(6, n).astype(float)
    C = rng.poisson(10, n).astype(float)
    V = rng.poisson(2, n).astype(float)
    if collinear:
        S = 3.0 + 0.0 * S  # semáforos constantes: s e a não se separam
    Z = np.column_stack([km, S * (1 - u), S * u, C * (1 - u), C * u, V, 1 - u, u])
    coef = np.array([1.5, 1.0, 1.2, 2.0, 0.3, 0.45, 0.05, 0.08, 0.6, 1.0, 2.0])
    y = Z @ coef + rng.normal(0, 0.5, n)
    return Z, y, np.ones(n), coef


def test_solve_fixed_recovers_and_respects_fixed_value():
    Z, y, w, coef = _design()
    est = Pr.solve_fixed(Z, y, w)
    assert np.allclose(est, coef, atol=0.08)
    fixed = Pr.solve_fixed(Z, y, w, 10, 3.0)
    assert fixed[10] == 3.0
    assert np.all(fixed[:4] >= 0.5)


def test_identified_profile_is_narrow_and_collinear_is_wide():
    Z, y, w, _ = _design()
    m0 = Pr.wmse(Z, y, w, Pr.solve_fixed(Z, y, w))
    mse, _ = Pr.profile(Z, y, w, 10, Pr.GRID["a1"])
    b = Pr.band(Pr.GRID["a1"], mse, m0)
    assert b is not None and b[1] - b[0] <= 0.5
    assert Pr.coverage(b, Pr.PLAUSIBLE["a1"]) < 0.5

    Zc, yc, wc, _ = _design(collinear=True)
    m0c = Pr.wmse(Zc, yc, wc, Pr.solve_fixed(Zc, yc, wc))
    msec, _ = Pr.profile(Zc, yc, wc, 10, Pr.GRID["a1"])
    assert Pr.coverage(Pr.band(Pr.GRID["a1"], msec, m0c), Pr.PLAUSIBLE["a1"]) > 0.5


def test_ridge_points_to_collinear_pair():
    Zc, _, wc, _ = _design(collinear=True)
    r = Pr.ridge(Zc, wc)
    weak = r["weakest"]
    # com S constante, s₁·3 + a₁ é o que se determina: o vetor fraco mistura s₁ e a₁ com sinais opostos
    assert abs(weak["s1"]) > 0.2 and abs(weak["a1"]) > 0.05
    assert np.sign(weak["s1"]) != np.sign(weak["a1"])
    assert r["condition"] > 1e3


def test_coverage_and_band_edges():
    assert Pr.coverage(None, (0, 5)) == 0.0
    assert Pr.coverage((-1.0, 10.0), (0, 5)) == 1.0
    assert Pr.coverage((1.0, 2.0), (0, 5)) == 0.2
    assert Pr.band([0, 1, 2], np.array([5.0, 5.0, 5.0]), 1.0) is None


def test_detour_terciles():
    u = np.linspace(0, 1, 300)
    ratio = 1.0 + 0.3 * (u > 2 / 3)
    d = Pr.detour_terciles(u, ratio)
    assert abs(d["diff_top_minus_bottom"] - 0.3) < 1e-9
    assert sum(d["n"]) == 300
