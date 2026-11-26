from pathlib import Path

import pytest

from urbansim import SimConfig, Simulation
from urbansim import tolerances as tol
from urbansim.analysis.warmup import resolve_window
from urbansim.experiments.scenario import DispatchSpec, load_scenario
from urbansim.verification.checks import erlang_c_wait, little, v1_erlang_c, v5_common_random_numbers

pytestmark = pytest.mark.verification


def test_erlang_c_formula_known_values():
    # M/M/1: Wq = ρ / (μ − λ). M/M/2 com a = 1: P(espera) = 1/3, Wq = (1/3) / (2 − 1).
    assert erlang_c_wait(1, 0.5, 1.0) == pytest.approx(1.0)
    assert erlang_c_wait(2, 1.0, 1.0) == pytest.approx(1 / 3)


@pytest.mark.parametrize("rho", tol.ERLANG_RHOS)
def test_v1_simulation_matches_erlang_c(rho):
    res = v1_erlang_c(rho)
    assert res.passed, f"ρ={rho}: teoria {res.theory_min:.3f}, simulação {res.simulated}"


@pytest.mark.parametrize("policy", ["nearest", "batch"])
def test_v3_little_law(policy):
    sc = load_scenario(Path(__file__).resolve().parents[2] / "scenarios" / "estacionario.yaml")
    spec = (
        DispatchSpec(policy="nearest")
        if policy == "nearest"
        else DispatchSpec(policy="batch", interval_min=1.0)
    )
    sc = sc.model_copy(update={"dispatch": spec})
    log = Simulation(sc.to_config(n_vehicles=45), sc.policy()).run().log
    res = little(log, resolve_window(sc, log))
    assert res.L > 0.5, "a fila precisa existir para o teste dizer algo"
    assert res.passed, f"L={res.L:.3f}, λW={res.lam * res.W:.3f}, erro {res.rel_error:.2%}"


def test_v5_common_random_numbers():
    assert v5_common_random_numbers(SimConfig(horizon_min=120)) == []
