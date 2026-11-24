"""Teste de referência: o log de um cenário fixo não pode mudar sem intenção.

Gravado no fim da E2, antes da migração para o DecisionScheduler (E3). Se uma mudança de
modelo alterar o log de propósito, atualize os hashes e explique no commit.
"""

import pytest

from urbansim import SimConfig, Simulation
from urbansim.policies.dispatch import BatchHungarianPolicy, NearestVehiclePolicy

CFG = SimConfig(horizon_min=180, n_vehicles=25, demand_per_hour=120)

GOLDEN = {
    "nearest": "60acea0a95c5be1dfb63fd8b51a191d1636b589d33a3acac8da094849bb1c24f",
    "batch": "4d52bb436c2d1d11b07b1f6d73ca69dfc4c1f3b38b2ca085d3ae541007937ecc",
}


@pytest.mark.parametrize(
    "name, make",
    [("nearest", NearestVehiclePolicy), ("batch", lambda: BatchHungarianPolicy(batch_interval=1.0))],
)
def test_log_matches_golden(name, make):
    assert Simulation(CFG, make()).run().log.digest() == GOLDEN[name]
