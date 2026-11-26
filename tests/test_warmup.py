from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from urbansim.analysis.warmup import mser, resolve_window
from urbansim.core.engine import Simulation
from urbansim.core.kpis import compute_kpis
from urbansim.experiments.scenario import load_scenario

ROOT = Path(__file__).resolve().parents[1]


def test_mser_finds_known_transient():
    rng = np.random.default_rng(0)
    t = np.arange(1000)
    # Transiente que decai até t ≈ 100, depois ruído estacionário em torno de 5.
    x = 5 + 20 * np.exp(-t / 25) + rng.normal(0, 1, len(t))
    cut = mser(x)
    assert 60 <= cut <= 200


def test_mser_barely_cuts_stationary_series():
    x = np.random.default_rng(1).normal(0, 1, 1000)
    assert mser(x) <= 100


def test_mser_short_series_returns_zero():
    assert mser([1.0, 2.0, 3.0]) == 0


def test_peak_window_comes_from_scenario():
    sc = load_scenario(ROOT / "scenarios" / "base.yaml")
    log = Simulation(sc.to_config(n_vehicles=10), sc.policy()).run().log
    assert resolve_window(sc, log) == (120.0, 180.0)


def test_kpis_stable_when_warmup_is_extended():
    sc = load_scenario(ROOT / "scenarios" / "estacionario.yaml")
    base, longer = [], []
    for seed in range(6):
        log = Simulation(sc.to_config(seed=seed), sc.policy()).run().log
        t0, t1 = resolve_window(sc, log)
        base.append(compute_kpis(log, (t0, t1)))
        longer.append(compute_kpis(log, (t0 + 60, t1)))

    def mean(ks, f):
        return np.mean([getattr(k, f) for k in ks])

    assert mean(base, "served_rate") == pytest.approx(mean(longer, "served_rate"), abs=0.02)
    assert mean(base, "mean_wait_min") == pytest.approx(mean(longer, "mean_wait_min"), rel=0.10)
    assert mean(base, "utilization") == pytest.approx(mean(longer, "utilization"), abs=0.02)


def test_detected_warmup_drops_initial_transient():
    # Frota começa toda livre: sem aquecimento, a utilização medida fica abaixo da do regime.
    sc = load_scenario(ROOT / "scenarios" / "estacionario.yaml")
    sc = sc.model_copy(update={"horizon_min": 480.0})
    gaps = []
    for seed in range(4):
        log = Simulation(replace(sc.to_config(seed=seed)), sc.policy()).run().log
        t0, _ = resolve_window(sc, log)
        assert t0 > 0
        gaps.append(compute_kpis(log, (t0, log.horizon)).utilization - compute_kpis(log).utilization)
    assert np.mean(gaps) > 0
