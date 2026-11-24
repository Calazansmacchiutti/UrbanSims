"""V6: equilíbrio dos motoristas em duas zonas."""

import math

import numpy as np
import pytest

from urbansim.agents import (
    GoTo,
    Observation,
    SegueDemanda,
    SegueOportunidade,
    Stay,
    ZoneView,
    expected_times,
    logit_choice,
)
from urbansim.verification.v6 import RATIO, V6B_REL_TOL, static_market, v6a_static, v6b_simulation

pytestmark = pytest.mark.verification


def _obs(rates, supply, travel, here=0):
    views = tuple(
        ZoneView(z, (z, 0), r, s, t) for z, (r, s, t) in enumerate(zip(rates, supply, travel, strict=True))
    )
    return Observation(0.0, 0, (here, 0), here, 0.0, views)


def test_expected_time_is_travel_plus_queue_over_rate():
    t = expected_times(_obs((1.0, 0.5, 0.0), (3, None, 2), (0.0, 4.0, 1.0)))
    assert t[0] == pytest.approx(4.0)  # (3 + 1) / 1
    assert t[1] == pytest.approx(4.0 + 1 / 0.5)  # não vê a oferta: fila de um
    assert math.isinf(t[2])  # zona sem pedidos


def test_logit_goes_to_best_when_cold_and_spreads_when_hot():
    rng = np.random.default_rng(0)
    times = np.array([5.0, 6.0, math.inf])
    cold = [logit_choice(times, 0.01, rng) for _ in range(200)]
    assert set(cold) == {0}
    hot = [logit_choice(times, 100.0, rng) for _ in range(2000)]
    assert 2 not in hot and abs(np.mean(hot) - 0.5) < 0.05
    assert logit_choice(np.array([math.inf, math.inf]), 1.0, rng) is None


def test_behaviors_stay_without_demand_and_move_to_better_zone():
    rng = np.random.default_rng(0)
    assert isinstance(SegueDemanda(0.01).on_idle(_obs((0.0, 0.0), (None, None), (0.0, 3.0)), rng), Stay)
    go = SegueOportunidade(0.01).on_idle(_obs((0.1, 1.0), (0, 0), (0.0, 3.0)), rng)
    assert isinstance(go, GoTo) and go.zone == 1  # aqui 10 min; lá 3 + 1 = 4 min
    # A mesma situação, mas a zona boa já tem 9 livres: lá 3 + 10 = 13 min, melhor ficar.
    assert isinstance(SegueOportunidade(0.01).on_idle(_obs((0.1, 1.0), (0, 9), (0.0, 3.0)), rng), Stay)


def test_v6a_static_market_reaches_wardrop_split():
    r = v6a_static()
    assert r.supply_aware == (30, 10) and r.demand_only == (40, 0)
    assert r.passed


@pytest.mark.parametrize("rates, n", [((2.0, 1.0, 1.0), 40), ((5.0, 1.0), 30)])
def test_static_market_split_is_proportional_to_rates(rates, n):
    counts = static_market(rates, n, sees_supply=True)
    expected = n * np.array(rates) / sum(rates)
    assert np.all(np.abs(counts - expected) <= 1.0)


def test_v6b_supply_aware_drivers_split_three_to_one():
    r = v6b_simulation()
    for i in range(len(r.rates)):
        assert abs(r.ratio("segue_oportunidade", i) - RATIO) <= V6B_REL_TOL * RATIO
        # Sem comportamento próprio, os carros não se dividem pela demanda: a razão fica longe de 3.
        assert r.ratio("parado", i) < 2.0
    assert r.passed
