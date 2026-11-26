"""E39: processo de Cox log-gaussiano no gerador de demanda (PLANO §18)."""

import dataclasses
import math

import numpy as np
import pytest
from pydantic import ValidationError

from urbansim import SimConfig
from urbansim.world.demand import cox_multiplier, cox_vmr, fit_cox, generate_requests
from urbansim.world.network import GridNetwork

BASE = SimConfig(
    grid_size=11, cell_km=0.5, horizon_min=6000, demand_per_hour=600, demand_profile=(1.0,), seed=4
)
NET = GridNetwork(BASE.grid_size, BASE.cell_km, BASE.speed_kmh)


def _counts(cfg, width_min):
    reqs = generate_requests(cfg, NET, np.random.default_rng(np.random.SeedSequence(cfg.seed).spawn(3)[0]))
    t = np.array([r.requested_at for r in reqs])
    bins = np.arange(0, cfg.horizon_min + width_min, width_min)
    return np.histogram(t, bins)[0][:-1]


def _vmr(c):
    return c.var(ddof=1) / c.mean()


def test_off_means_identical_poisson():
    assert cox_multiplier(BASE) is None
    a = generate_requests(BASE, NET, np.random.default_rng(1))
    b = generate_requests(
        dataclasses.replace(BASE, cox_cv=0.0, cox_tau_min=5.0), NET, np.random.default_rng(1)
    )
    assert [(r.requested_at, r.origin) for r in a] == [(r.requested_at, r.origin) for r in b]


def test_multiplier_has_mean_one_and_the_asked_cv():
    cfg = dataclasses.replace(BASE, horizon_min=200_000, cox_cv=0.3, cox_tau_min=0.0)
    m = cox_multiplier(cfg)
    assert m.mean() == pytest.approx(1.0, abs=0.01)
    assert m.std() / m.mean() == pytest.approx(0.3, rel=0.05)
    assert np.array_equal(m, cox_multiplier(cfg))  # mesma semente, mesmo multiplicador
    assert not np.array_equal(m, cox_multiplier(dataclasses.replace(cfg, seed=5)))


def test_correlation_follows_tau():
    cfg = dataclasses.replace(BASE, horizon_min=200_000, cox_cv=0.3, cox_tau_min=4.0)
    x = np.log(cox_multiplier(cfg))
    r1 = np.corrcoef(x[:-1], x[1:])[0, 1]
    assert r1 == pytest.approx(math.exp(-1 / 4.0), abs=0.02)


def test_mean_count_is_preserved():
    poisson = _counts(BASE, 60).mean()
    cox = _counts(dataclasses.replace(BASE, cox_cv=0.3, cox_tau_min=3.0), 60).mean()
    assert poisson == pytest.approx(600, rel=0.02)
    assert cox == pytest.approx(600, rel=0.03)


@pytest.mark.parametrize("width", [1, 5])
def test_generated_dispersion_matches_the_formula(width):
    cfg = dataclasses.replace(BASE, cox_cv=0.3, cox_tau_min=3.0)
    got = _vmr(_counts(cfg, width))
    expected = cox_vmr(10.0, 0.3, 3.0, 1.0, width)
    assert got == pytest.approx(expected, rel=0.15)
    assert _vmr(_counts(BASE, width)) == pytest.approx(1.0, abs=0.12)  # sem Cox: Poisson


def test_without_memory_dispersion_does_not_grow_with_the_window():
    """Controle negativo: com τ = 0 o VMR de 5 min fica igual ao de 1 min; só a correlação faz crescer."""
    assert cox_vmr(10.0, 0.3, 0.0, 1.0, 5) == pytest.approx(cox_vmr(10.0, 0.3, 0.0, 1.0, 1))
    assert cox_vmr(10.0, 0.3, 3.0, 1.0, 5) > cox_vmr(10.0, 0.3, 3.0, 1.0, 1)


def test_fit_recovers_the_parameters():
    v1, v5 = cox_vmr(183.3, 0.0743, 1.52, 1.0, 1), cox_vmr(183.3, 0.0743, 1.52, 1.0, 5)
    cv, tau = fit_cox(183.3, v1, v5, 5)
    assert cv == pytest.approx(0.0743, rel=1e-3) and tau == pytest.approx(1.52, rel=1e-3)
    cv, tau = fit_cox(183.3, 2.01, 3.32, 5)  # dado da TLC
    assert cv == pytest.approx(0.074, abs=0.001) and tau == pytest.approx(1.5, abs=0.1)


def test_yaml_cox_block():
    from urbansim.experiments.scenario import parse_scenario

    sc = parse_scenario("name: x\ndemand: {per_hour: 120, cox: {cv: 0.074, tau_min: 1.5}}\n")
    cfg = sc.to_config()
    assert (cfg.cox_cv, cfg.cox_tau_min, cfg.cox_step_min) == (0.074, 1.5, 1.0)
    with pytest.raises(ValidationError):
        parse_scenario("name: x\ndemand: {cox: {cv: -0.1}}\n")
