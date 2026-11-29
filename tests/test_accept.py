"""E45c (PLANO §27.8): atraso de aceite no motor, em rede de mentira (sem internet)."""

from dataclasses import replace

import pytest
from test_agents import ToCorner

from urbansim import SimConfig, Simulation
from urbansim.agents import DriversConfig
from urbansim.policies.dispatch import NearestVehiclePolicy

D = 0.7


def _legs_by_vehicle(log):
    out = {}
    for lg in sorted(log.legs, key=lambda lg: (lg.vehicle_id, lg.t_start)):
        out.setdefault(lg.vehicle_id, []).append(lg)
    return out


def test_idle_car_waits_d_and_passenger_wait_grows_by_d():
    # Demanda rala e frota folgada: a fila não muda com o atraso, então cada espera cresce exatamente d.
    cfg = SimConfig(n_vehicles=30, horizon_min=240.0, demand_per_hour=3.0, seed=2)
    base = Simulation(cfg, NearestVehiclePolicy()).run().log
    late = Simulation(replace(cfg, accept_delay_min=D), NearestVehiclePolicy()).run().log
    w0 = {r.request_id: r.wait for r in base.requests if r.wait is not None}
    w1 = {r.request_id: r.wait for r in late.requests if r.wait is not None}
    common = set(w0) & set(w1)
    assert len(common) >= 5
    assert all(abs(w1[k] - w0[k] - D) < 1e-9 for k in common)
    assigned = {r.request_id: r.t_assigned for r in late.requests}
    acc = [lg for lg in late.legs if lg.state == "accepting"]
    assert acc
    for lg in acc:
        assert lg.km == 0 and abs(lg.t_start - assigned[lg.request_id]) < 1e-12 and abs(lg.duration - D) < 1e-12
    for legs in _legs_by_vehicle(late).values():
        for a, b in zip(legs, legs[1:], strict=False):
            if a.state == "accepting":
                # carro já no ponto: a busca dura zero e não entra na linha do tempo
                assert b.state in ("to_pickup", "occupied") and b.t_start == a.t_end


def test_repositioning_car_accepts_while_finishing_block():
    cfg = SimConfig(horizon_min=180, n_vehicles=25, demand_per_hour=120, seed=0, accept_delay_min=D)
    log = Simulation(cfg, NearestVehiclePolicy(), drivers=DriversConfig(behavior=ToCorner(), zone_km=2.0)).run().log
    assigned = {r.request_id: r.t_assigned for r in log.requests}
    checked = 0
    for legs in _legs_by_vehicle(log).values():
        for i, lg in enumerate(legs):
            if lg.state != "to_pickup" or i == 0:
                continue
            prev = legs[i - 1]
            first = legs[i - 2] if prev.state == "accepting" and i >= 2 else prev
            if first.state != "repositioning":
                continue
            t_a = assigned[lg.request_id]
            assert abs(lg.t_start - max(t_a + D, first.t_end)) < 1e-9  # atraso total = max(d, quadra)
            checked += 1
    assert checked >= 5


def test_off_keeps_config_and_scenario_sources():
    from urbansim.experiments.scenario import Scenario

    log = Simulation(SimConfig(n_vehicles=3, horizon_min=30.0), NearestVehiclePolicy()).run().log
    assert "accept_delay_min" not in log.config
    assert Scenario(name="x", accept={"delay_min": 0.4}).to_config(n_vehicles=2).accept_delay_min == 0.4
    with pytest.raises(ValueError):
        Scenario(name="x", accept={"delay_min": 0.4, "period": "tarde"})
    with pytest.raises(ValueError):
        Scenario(name="x", accept={})
