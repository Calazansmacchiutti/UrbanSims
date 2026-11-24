"""E11: interface de agente, zona mediadora e reposicionamento no motor."""

import pytest
from test_golden import CFG as GOLDEN_CFG
from test_golden import GOLDEN

from urbansim import SimConfig, Simulation
from urbansim.agents import DriverBehavior, DriversConfig, GoTo, Stay, ZoneGrid
from urbansim.core.eventlog import EventLog
from urbansim.core.kpis import compute_kpis
from urbansim.experiments.scenario import parse_scenario
from urbansim.policies.dispatch import BatchHungarianPolicy, NearestVehiclePolicy
from urbansim.sizing.offline_bound import realized_bound
from urbansim.world.network import GridNetwork

CFG = SimConfig(horizon_min=180, n_vehicles=25, demand_per_hour=120)
NET = GridNetwork(CFG.grid_size, CFG.cell_km, CFG.speed_kmh)


class ToCorner(DriverBehavior):
    """Comportamento de teste: todo carro livre fora do canto vai para (0, 0)."""

    name = "canto"

    def on_idle(self, obs, rng):
        if obs.location == (0, 0):
            return Stay("já no canto")
        return GoTo(obs.zones[0].zone, (0, 0), "canto")


def _run(policy=NearestVehiclePolicy, behavior=None, cfg=CFG):
    drivers = DriversConfig(behavior=behavior or ToCorner(), zone_km=2.0)
    return Simulation(cfg, policy(), drivers=drivers).run()


@pytest.mark.parametrize(
    "name, make",
    [("nearest", NearestVehiclePolicy), ("batch", lambda: BatchHungarianPolicy(batch_interval=1.0))],
)
def test_parado_keeps_golden_hash(name, make):
    log = Simulation(GOLDEN_CFG, make(), drivers=DriversConfig()).run().log
    assert log.agents is None and log.decisions is None
    assert log.digest() == GOLDEN[name]


@pytest.fixture(scope="module")
def corner():
    return _run()


def test_repositioning_legs_exist_and_are_contiguous(corner):
    log = corner.log
    assert any(leg.state == "repositioning" for leg in log.legs)
    for v in range(log.n_vehicles):
        legs = log.legs_of(v)
        assert legs[0].t_start == 0.0 and legs[-1].t_end == pytest.approx(log.horizon)
        for a, b in zip(legs, legs[1:], strict=False):
            assert a.t_end == pytest.approx(b.t_start)
            assert a.route[-1] == b.route[0], "teleporte entre trechos"


def test_repositioning_legs_move_one_block_per_step(corner):
    for leg in corner.log.legs:
        if leg.state != "repositioning" or leg.truncated:
            continue
        steps = len(leg.route) - 1
        assert steps >= 1
        assert leg.km == pytest.approx(steps * CFG.cell_km)
        assert leg.duration == pytest.approx(NET.travel_time(leg.route[0], leg.route[-1]))


def test_called_mid_reposition_starts_from_the_node_it_reached(corner):
    log = corner.log
    cut = 0
    for v in range(log.n_vehicles):
        legs = log.legs_of(v)
        for a, b in zip(legs, legs[1:], strict=False):
            if a.state == "repositioning" and b.state == "to_pickup":
                assert b.route[0] == a.route[-1]
                if a.route[-1] != (0, 0):
                    cut += 1
    assert cut > 0, "nenhum carro foi chamado no meio do caminho; o teste não exercitou o caso"


def test_reposition_km_counts_as_empty(corner):
    log = corner.log
    k = compute_kpis(log)
    repos = sum(leg.km for leg in log.legs if leg.state == "repositioning")
    loaded = sum(leg.km for leg in log.legs if leg.state == "occupied")
    pickup = sum(leg.km for leg in log.legs if leg.state == "to_pickup")
    assert k.reposition_km_share == pytest.approx(repos / (repos + loaded + pickup))
    assert k.empty_km_share == pytest.approx((repos + pickup) / (repos + loaded + pickup))
    busy = sum(leg.duration for leg in log.legs if leg.state in ("to_pickup", "occupied"))
    assert k.utilization == pytest.approx(busy / (log.n_vehicles * log.horizon))


def test_every_goto_decision_starts_a_reposition(corner):
    log = corner.log
    starts = {(leg.vehicle_id, leg.t_start) for leg in log.legs if leg.state == "repositioning"}
    gotos = [d for d in log.decisions if d.action == "goto"]
    assert gotos and all((d.vehicle_id, d.t) in starts for d in gotos)
    assert all(d.action == "stay" for d in log.decisions if d.at == (0, 0))
    assert log.agents["behavior"] == "canto" and log.agents["zones"]["k"] == 2


def test_requests_end_in_a_final_state_and_v4_holds(corner):
    log = corner.log
    assert {r.outcome for r in log.requests} <= {"completed", "abandoned", "onboard", "assigned", "pending"}
    assert realized_bound(log, NET).n_vehicles <= log.n_vehicles


def test_same_seed_same_log_and_roundtrip(corner, tmp_path):
    again = _run().log
    assert again.digest() == corner.log.digest()
    loaded = EventLog.load(corner.log.save(tmp_path / "log.json"))
    assert loaded.digest() == corner.log.digest()
    assert loaded.decisions == corner.log.decisions


def test_works_with_batch_dispatch():
    log = _run(lambda: BatchHungarianPolicy(batch_interval=1.0)).log
    assert any(leg.state == "repositioning" for leg in log.legs)


def test_zone_grid_of_base_scenario():
    z = ZoneGrid(21, 0.5, 1.5)
    assert (z.k, z.per_side, z.n) == (3, 7, 49)
    assert z.centers[0] == (1, 1) and z.centers[24] == (10, 10)
    assert z.zone_of((10, 10)) == 24 and z.zone_of((20, 20)) == 48
    # Zona parcial na borda: grade de 10 nós com zonas de 3.
    z = ZoneGrid(10, 1.0, 3.0)
    assert z.per_side == 4 and z.centers[3] == (9, 1)


def test_unknown_behavior_is_rejected():
    with pytest.raises(ValueError, match="comportamento desconhecido"):
        parse_scenario("name: x\ndrivers: {behavior: voar}\n")
    sc = parse_scenario("name: x\ndrivers: {behavior: parado, zone_km: 1.5}\n")
    assert sc.drivers.config().make_behavior().name == "parado"
