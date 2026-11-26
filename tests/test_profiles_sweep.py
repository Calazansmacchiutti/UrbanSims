import math

import pytest

from urbansim.experiments.scenario import parse_scenario
from urbansim.sizing.profiles import PROFILES, SLA, get_profile
from urbansim.sizing.sweep import Evaluator, sweep

SMALL = """
name: pequeno
horizon_min: 120
network: {size: 11, cell_km: 0.5, speed_kmh: 25}
demand: {per_hour: %s, profile: [1.0], patience_min: 10}
measurement: {warmup: {method: fixed, min: 30}}
"""


def test_profiles_match_decisions_doc():
    assert set(PROFILES) == {"ride_hailing", "transporte_sob_demanda", "locadora"}
    rh = get_profile("ride_hailing")
    assert (rh.sla.p90_wait_max_min, rh.sla.abandon_max) == (7.0, 0.05)
    tsd = get_profile("transporte_sob_demanda")
    assert (tsd.sla.p90_wait_max_min, tsd.sla.abandon_max) == (15.0, 0.10)
    assert get_profile("locadora").sla.utilization_min == 0.60
    with pytest.raises(ValueError):
        get_profile("taxi")


def test_profiles_report_missing_modules():
    assert get_profile("ride_hailing").missing() == []
    assert any("pooling" in m for m in get_profile("transporte_sob_demanda").missing())
    assert any("recarga" in m for m in get_profile("locadora").missing())


@pytest.mark.parametrize(
    "kpis, ok",
    [
        ({"p90_wait_min": 6.9, "abandon_rate": 0.04, "utilization": 0.5}, True),
        ({"p90_wait_min": 7.1, "abandon_rate": 0.04, "utilization": 0.5}, False),
        ({"p90_wait_min": 6.0, "abandon_rate": 0.06, "utilization": 0.5}, False),
        ({"p90_wait_min": math.nan, "abandon_rate": 1.0, "utilization": 0.0}, False),
    ],
)
def test_sla_check(kpis, ok):
    assert SLA(7.0, 0.05).meets(kpis) is ok


def test_locadora_needs_utilization():
    sla = get_profile("locadora").sla
    assert not sla.meets({"p90_wait_min": 3.0, "abandon_rate": 0.0, "utilization": 0.4})
    assert sla.meets({"p90_wait_min": 3.0, "abandon_rate": 0.0, "utilization": 0.7})


@pytest.mark.parametrize("demand", [40, 80, 120])
def test_service_curve_is_monotone_within_ci(demand):
    sc = parse_scenario(SMALL % demand)
    points = sweep(Evaluator(sc), range(4, 41, 6), replicas=8)
    for a, b in zip(points, points[1:], strict=False):
        sa, sb = a.estimates["served_rate"], b.estimates["served_rate"]
        assert sb.mean >= sa.mean - max(sa.half_width, sb.half_width, 1e-9), (
            f"atendimento caiu de {a.n} para {b.n}"
        )
        pa, pb = a.estimates["p90_wait_min"], b.estimates["p90_wait_min"]
        if math.isfinite(pa.half_width) and math.isfinite(pb.half_width):
            assert pb.mean <= pa.mean + max(pa.half_width, pb.half_width), f"espera subiu de {a.n} para {b.n}"
    assert points[-1].mean("served_rate") > points[0].mean("served_rate")


def test_evaluator_caches_and_parallel_equals_sequential():
    sc = parse_scenario(SMALL % 60)
    seq = Evaluator(sc)
    par = Evaluator(sc, workers=2)
    try:
        a = sweep(seq, [10, 14], replicas=3)
        b = sweep(par, [10, 14], replicas=3)
    finally:
        par.close()
    assert [p.estimates for p in a] == [p.estimates for p in b]
    n = seq.n_runs
    sweep(seq, [10, 14], replicas=3)
    assert seq.n_runs == n == 6  # nada simulado de novo
