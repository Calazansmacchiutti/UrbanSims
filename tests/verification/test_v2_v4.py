from pathlib import Path

import pytest

from urbansim.core.engine import Simulation
from urbansim.experiments.scenario import load_scenario
from urbansim.sizing.offline_bound import realized_bound
from urbansim.verification.checks import V2_SLOPE_RANGE, v2_pickup_scaling

pytestmark = pytest.mark.verification
ROOT = Path(__file__).resolve().parents[2]


def test_v2_pickup_distance_scales_as_inverse_sqrt_of_idle():
    res = v2_pickup_scaling()
    assert len(res.bins) >= 5
    assert res.passed, f"inclinação {res.slope:.3f} fora de {V2_SLOPE_RANGE}"


@pytest.mark.parametrize("n", [40, 80, 120])
def test_v4_realized_rechaining_never_exceeds_fleet(n):
    sc = load_scenario(ROOT / "scenarios" / "base.yaml")
    for seed in range(3):
        sim = Simulation(sc.to_config(n_vehicles=n, seed=seed), sc.policy())
        log = sim.run().log
        used = len({r.vehicle_id for r in log.requests if r.t_pickup is not None})
        bound = realized_bound(log, sim.network).n_vehicles
        assert bound <= used <= n
