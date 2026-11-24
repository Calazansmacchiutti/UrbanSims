import json
import shutil
import subprocess
from pathlib import Path

import pytest

from urbansim import SimConfig, Simulation
from urbansim.analysis.replay import ReplayRun, export_replay, position_at, replay_data
from urbansim.core.eventlog import Leg
from urbansim.core.kpis import compute_kpis
from urbansim.policies.dispatch import NearestVehiclePolicy

CFG = SimConfig(horizon_min=120, n_vehicles=15, demand_per_hour=90)
CURVE = [
    {"n": 15, "p90_wait_min": 9.0, "abandon_rate": 0.2},
    {"n": 20, "p90_wait_min": 5.0, "abandon_rate": 0.01},
]
HARNESS = Path(__file__).parent / "js" / "replay_harness.js"


def _runs(sizes=(15, 20)):
    runs = []
    for n in sizes:
        log = Simulation(SimConfig(**{**CFG.__dict__, "n_vehicles": n}), NearestVehiclePolicy()).run().log
        runs.append(
            ReplayRun(f"N = {n}", log, (30.0, 90.0), compute_kpis(log, (30.0, 90.0)), {"p90_wait_min": 7})
        )
    return runs


def test_position_at_leg_ends_and_middle():
    leg = Leg(0, "occupied", 10.0, 22.0, ((0, 0), (1, 0), (1, 1), (1, 2)), 3.0, 1)
    # 15 km/h e quadra de 1 km: 4 min por quadra.
    assert position_at(leg, 10.0, 15.0, 1.0) == (0.0, 0.0)
    assert position_at(leg, 22.0, 15.0, 1.0) == (1.0, 2.0)
    assert position_at(leg, 12.0, 15.0, 1.0) == pytest.approx((0.5, 0.0))
    assert position_at(leg, 18.0, 15.0, 1.0) == pytest.approx((1.0, 1.0))
    with pytest.raises(ValueError):
        position_at(leg, 30.0, 15.0, 1.0)


def test_position_matches_leg_endpoints_in_simulation():
    log = _runs((15,))[0].log
    for leg in log.legs:
        if leg.truncated:
            continue
        assert position_at(leg, leg.t_end, CFG.speed_kmh, CFG.cell_km) == pytest.approx(leg.route[-1])


def test_replay_data_schema():
    data = replay_data(_runs(), "teste")
    assert {"title", "grid_size", "cell_km", "speed_kmh", "horizon", "runs", "curve"} <= data.keys()
    run = data["runs"][0]
    assert data["schema"] == 2
    assert {"label", "n_vehicles", "window", "kpis", "sla", "legs", "requests", "agents"} <= run.keys()
    assert run["agents"] is None  # log sem agentes continua abrindo
    vid, state, t0, t1, flat = run["legs"][0]
    assert state in (0, 1, 2) and t0 < t1 and len(flat) % 2 == 0
    assert all(r[4] in ("p", "a", "w") for r in run["requests"])
    json.dumps(data)  # serializável


def test_export_writes_self_contained_html(tmp_path):
    path = export_replay(_runs(), tmp_path / "r.html", "teste </script> seguro")
    html = path.read_text(encoding="utf-8")
    assert "/*__DATA__*/null" not in html
    assert html.count("</script>") == 1  # o título com </script> foi escapado


def _expected_counters(log, t):
    served = sum(r.t_pickup is not None and r.t_pickup <= t for r in log.requests)
    aband = sum(r.t_abandon is not None and r.t_abandon <= t for r in log.requests)
    waiting = sum(r.t_request <= t for r in log.requests) - served - aband
    busy = sum(leg.state in ("to_pickup", "occupied") and leg.t_start <= t < leg.t_end for leg in log.legs)
    return {"wait": waiting, "served": served, "aband": aband, "busy": busy}


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js não instalado")
def test_viewer_counters_match_log(tmp_path):
    runs = _runs()
    path = export_replay(runs, tmp_path / "r.html", "teste", curve=CURVE)
    times = [0.0, 33.3, 60.0, 101.7]
    cmd = ["node", str(HARNESS), str(path), json.dumps(times)]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    result = json.loads(proc.stdout)
    assert result["panels"] == 2 and result["curves"] == 2
    for t, panel_counts in zip(times, result["out"], strict=True):
        for run, got in zip(runs, panel_counts, strict=True):
            got = {k: got[k] for k in ("wait", "served", "aband", "busy")}
            assert got == _expected_counters(run.log, t), f"t={t} {run.label}"
