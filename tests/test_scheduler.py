import pytest
import simpy

from urbansim import SimConfig, Simulation
from urbansim.core.scheduler import DecisionScheduler, DecisionTiming
from urbansim.policies.dispatch import BatchHungarianPolicy, NearestVehiclePolicy

CFG = SimConfig(horizon_min=60, n_vehicles=10, demand_per_hour=60)


class EveryFiveMinutes(NearestVehiclePolicy):
    """Política autoagendada: decide em 3, 8, 13, ... com a lógica do guloso."""

    name = "self5"
    first_decision_at = 3.0

    @property
    def timing(self):
        return DecisionTiming.SELF_SCHEDULED

    def decide(self, state):
        pairs, _ = super().decide(state)
        return pairs, state.now + 5.0


def test_existing_policies_keep_their_timing():
    assert NearestVehiclePolicy().timing is DecisionTiming.ON_EVENT
    assert BatchHungarianPolicy(batch_interval=2.0).timing is DecisionTiming.PERIODIC


def test_periodic_decides_on_the_grid():
    sim = Simulation(CFG, BatchHungarianPolicy(batch_interval=2.0))
    sim.run()
    times = sim.scheduler.decision_times
    assert times[:3] == [2.0, 4.0, 6.0] and len(times) == 29  # 2, 4, ..., 58


def test_self_scheduled_policy_decides_when_it_asks():
    sim = Simulation(CFG, EveryFiveMinutes())
    res = sim.run()
    assert sim.scheduler.decision_times[:3] == [3.0, 8.0, 13.0]
    assigned = [r.t_assigned for r in res.log.requests if r.t_assigned is not None]
    assert assigned and all((t - 3.0) % 5.0 == pytest.approx(0.0) for t in assigned)


def test_on_event_decides_at_arrivals_and_dropoffs():
    sim = Simulation(CFG, NearestVehiclePolicy())
    res = sim.run()
    kinds = {round(e.t, 9) for e in res.log.events if e.kind in ("request_created", "dropoff")}
    assert kinds == {round(t, 9) for t in sim.scheduler.decision_times}


def test_invalid_schedules_are_rejected():
    env = simpy.Environment()
    with pytest.raises(ValueError):
        DecisionScheduler(env, DecisionTiming.PERIODIC, lambda: None, interval=None)
    s = DecisionScheduler(env, DecisionTiming.SELF_SCHEDULED, lambda: env.now)  # não avança o relógio
    s.start()
    with pytest.raises(ValueError, match="futuro"):
        env.run(until=1)
