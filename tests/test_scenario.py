from pathlib import Path

import pytest
from pydantic import ValidationError

from urbansim.core.engine import Simulation
from urbansim.core.kpis import compute_kpis
from urbansim.experiments.scenario import load_scenario, parse_scenario

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("name", ["base.yaml", "estacionario.yaml"])
def test_shipped_scenarios_load(name):
    sc = load_scenario(ROOT / "scenarios" / name)
    cfg = sc.to_config()
    assert cfg.n_vehicles == sc.fleet.n_vehicles
    assert isinstance(cfg.demand_profile, tuple)


def test_base_peak_window_in_minutes():
    sc = load_scenario(ROOT / "scenarios" / "base.yaml")
    assert sc.fixed_window() == (120.0, 180.0)


def test_unknown_field_is_rejected():
    with pytest.raises(ValidationError, match="extra"):
        parse_scenario("name: x\nfleet: {n_vehicles: 5, n_vehicels: 6}\n")


def test_wrong_type_is_rejected():
    with pytest.raises(ValidationError):
        parse_scenario("name: x\nfleet: {n_vehicles: '5'}\n")


def test_unquoted_clock_time_is_rejected():
    # YAML 1.1 lê 2:00 como o inteiro 120 (sexagesimal); o esquema exige a string "02:00".
    text = "name: x\nmeasurement:\n  window: {start: 2:00, end: '03:00'}\n  warmup: {method: fixed}\n"
    with pytest.raises(ValidationError):
        parse_scenario(text)


def test_window_requires_fixed_warmup_before_it():
    with pytest.raises(ValidationError, match="fixed"):
        parse_scenario("name: x\nmeasurement: {window: {start: '02:00', end: '03:00'}}\n")
    with pytest.raises(ValidationError, match="caber"):
        parse_scenario(
            "name: x\nmeasurement: {window: {start: '00:30', end: '01:00'}, warmup: {method: fixed}}\n"
        )


def test_exponential_service_needs_mean():
    with pytest.raises(ValidationError):
        parse_scenario("name: x\nservice: {kind: exponential}\n")


def test_same_file_and_seed_give_identical_result():
    sc = load_scenario(ROOT / "scenarios" / "base.yaml")

    def kpis():
        return compute_kpis(Simulation(sc.to_config(n_vehicles=30), sc.policy()).run())

    assert kpis() == kpis()
