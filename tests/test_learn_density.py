"""E44k: o ajuste conjunto com densidade recupera parâmetros conhecidos e respeita os limites."""

import numpy as np
import pandas as pd

from urbansim.learn import density as Dn
from urbansim.learn import paths as P

TRUE = np.array([60 / 50, 60 / 25, 60 / 20, 60 / 15, 10 / 60, 30 / 60, 2 / 60, 9 / 60, 8 / 60, 1.0, 3.0])


class FixedDesign:
    """Caminhos que não dependem de θ: o ponto fixo converge numa volta e o ajuste vira um BVLS puro."""

    def __init__(self, X, pairs):
        self.X = X
        self.index = {(int(a), int(b)): i for i, (a, b) in enumerate(pairs)}

    def features(self, theta):
        return self.X

    def rows(self, cells):
        return np.array([self.index[(int(a), int(b))] for a, b in zip(cells["pu"], cells["do"], strict=True)])


def group(seed, u_shift, n=300, coef=TRUE, noise=0.0):
    rng = np.random.default_rng(seed)
    pairs = np.column_stack([np.arange(n), np.arange(n) + 1000])
    X = np.zeros((n, len(P.COLUMNS)))
    X[:, :4] = rng.uniform(0, 3, (n, 4))
    X[:, 4:] = rng.integers(0, 15, (n, 4))
    cells = pd.DataFrame({"pu": pairs[:, 0], "do": pairs[:, 1], "n": rng.integers(20, 800, n)})
    u = np.clip(rng.uniform(-0.1, 0.6, n) + u_shift, -0.2, 1.2)
    g = Dn.Group(FixedDesign(X, pairs), cells, u, float(u.mean()))
    t = Dn.predict(g, coef)
    cells["tmean"] = t * (1 + noise * rng.standard_normal(n))
    return g


def test_recovers_density_parameters_from_two_groups():
    groups = [group(1, 0.0), group(2, 0.5)]
    r = Dn.fit(groups, TRUE[:4] * 1.3)
    assert np.allclose(r["coef"], TRUE, rtol=1e-5, atol=1e-6)
    assert r["train_mse"] < 1e-10


def test_without_density_pairs_are_tied():
    groups = [group(1, 0.0), group(2, 0.5)]
    r = Dn.fit(groups, TRUE[:4], density=False)
    c = r["coef"]
    assert c[4] == c[5] and c[6] == c[7] and c[9] == c[10]
    # com o efeito real de densidade, o modelo sem ela erra mais no treino
    assert r["train_mse"] > Dn.fit(groups, TRUE[:4])["train_mse"] + 1e-3


def test_bounds_hold():
    neg = TRUE.copy()
    neg[5] = -5 / 60  # verdade com semáforo negativo em u = 1: o ajuste não pode seguir
    groups = [group(3, 0.0, coef=neg), group(4, 0.6, coef=neg)]
    c = Dn.fit(groups, TRUE[:4])["coef"]
    assert c[4] >= 0 and c[5] >= 0 and c[6] >= 0 and c[7] >= 0 and c[8] >= 0
    assert (c[:4] >= 0.5 - 1e-12).all()


def test_floor_outside_training_range():
    g = group(5, 0.0)
    g.u = np.full(len(g.u), 3.0)  # muito além de u = 1, com s₁ < s₀ o custo extrapolado ficaria negativo
    coef = TRUE.copy()
    coef[4], coef[5] = 30 / 60, 5 / 60
    X = g.design.X
    s_lin = coef[4] * (1 - 3.0) + coef[5] * 3.0
    assert s_lin < 0
    pred = Dn.predict(g, coef)
    no_sem = coef.copy()
    no_sem[4] = no_sem[5] = 0.0
    assert np.allclose(pred, Dn.predict(g, no_sem))  # piso zero: o semáforo não subtrai tempo
    assert X[:, 4].sum() > 0


def test_scale_and_cell_u():
    s = Dn.Scale.from_values(np.arange(101))
    assert np.isclose(s.lo, 10) and np.isclose(s.hi, 90)
    assert np.isclose(s.u(50), 0.5)
    cells = pd.DataFrame({"pu": [1, 2], "do": [2, 3]})
    assert np.allclose(Dn.cell_u(cells, {1: 0.0, 2: 1.0, 3: 0.5}), [0.5, 0.75])


def test_zone_activity():
    arrays = {c: np.array([0.0, 1.0, 3.0, 5.0]) for c in Dn.ACTIVITY}
    z = Dn.zone_activity(arrays, {7: np.array([0, 1]), 8: np.array([2, 3])})
    assert np.isclose(z[7], np.log1p(1.5)) and np.isclose(z[8], np.log1p(12.0))


def test_route_theta_layout_and_readable():
    th = Dn.route_theta(TRUE, 0.5)
    assert np.isclose(th[P.COLUMNS.index("semaforo")], 0.5 * (TRUE[4] + TRUE[5]))
    assert th[P.COLUMNS.index("cruz_igual")] == th[P.COLUMNS.index("cruz_menor")]
    r = Dn.readable(TRUE)
    assert r["semaforo_s_u1"] == 30.0 and r["fixo_min_u1"] == 3.0
    assert Dn.plausibility(TRUE)["semaforo_u0"]
