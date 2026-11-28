"""E44o: os dois estágios recuperam o fixo e o semáforo de dados sintéticos com valores conhecidos (§25.3)."""

import numpy as np
import pandas as pd
from test_learn_density import TRUE, group

from urbansim.learn import density as Dn
from urbansim.learn import fixed_time as Ft


def synthetic_trips(a0=1.0, a1=3.0, pace=2.0, s=25 / 60, sig_per_km=3.0, n_cells=400, n_trips=120,
                    km_noise=0.0, seed=0):
    """Viagens de células com fixo a(u) conhecido; o semáforo cresce com a distância (sig_per_km)."""
    rng = np.random.default_rng(seed)
    rows, u_zone = [], {}
    zones = np.arange(1, 61)
    for z in zones:
        u_zone[int(z)] = float(rng.uniform(0, 1))
    for _ in range(n_cells):
        pu, do = rng.choice(zones, 2, replace=False)
        u = 0.5 * (u_zone[int(pu)] + u_zone[int(do)])
        base = rng.uniform(1.5, 6.0)
        km = base * (1 + 0.15 * rng.standard_normal(n_trips)).clip(0.6)
        t = a0 * (1 - u) + a1 * u + km * (pace + s * sig_per_km) + rng.normal(0, 0.8, n_trips)
        km_obs = km * (1 + km_noise * rng.standard_normal(n_trips))
        rows.append(pd.DataFrame({"PULocationID": pu, "DOLocationID": do, "period": 3, "trip_km": km_obs,
                                  "trip_min": t, "odd": True}))
    return pd.concat(rows, ignore_index=True), u_zone


def test_median_line_is_robust():
    rng = np.random.default_rng(1)
    x = rng.uniform(0, 5, 500)
    y = 2.0 + 3.0 * x + rng.normal(0, 0.1, 500)
    y[:40] += 30  # viagens atípicas
    a, b = Ft.median_line(x, y)
    assert abs(a - 2.0) < 0.1 and abs(b - 3.0) < 0.05


def test_stage1_recovers_fixed_line():
    trips, u_zone = synthetic_trips()
    cells = Ft.cell_intercepts(Ft.clean_trips(trips))
    cells["a_cell"] = cells["alpha"]
    u = Dn.cell_u(cells, u_zone)
    a0, a1 = Ft.fit_a_line(cells, u)
    assert abs(a0 - 1.0) <= 0.3 and abs(a1 - 3.0) <= 0.3


def test_reverse_regression_brackets_truth_with_km_noise():
    trips, u_zone = synthetic_trips(km_noise=0.08, seed=2)
    cells = Ft.cell_intercepts(Ft.clean_trips(trips))
    true_slope = 2.0 + 25 / 60 * 3.0
    # erro na distância achata a inclinação direta e infla a inversa: a verdade fica entre as duas
    assert np.median(cells["beta"]) < true_slope < np.median(cells["beta_rev"])


def test_stage2_recovers_signal_with_fixed_a():
    groups = [group(1, 0.0), group(2, 0.5)]
    r = Ft.fit_fixed_a(groups, TRUE[:4] * 1.3, TRUE[9], TRUE[10])
    assert abs(r["coef"][4] - TRUE[4]) * 60 <= 3 and abs(r["coef"][5] - TRUE[5]) * 60 <= 3
    assert r["coef"][9] == TRUE[9] and r["coef"][10] == TRUE[10]
    assert np.allclose(Dn.predict(groups[0], r["coef"]), groups[0].cells["tmean"], atol=1e-6)


def test_cell_filters():
    trips, _ = synthetic_trips(n_cells=5, n_trips=30)
    assert Ft.cell_intercepts(Ft.clean_trips(trips)).empty  # menos de 50 viagens por célula
