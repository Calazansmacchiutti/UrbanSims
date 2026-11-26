"""E12: replay v2 com as decisões dos motoristas."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from test_agents import CFG, ToCorner

from urbansim import Simulation
from urbansim.agents import DriversConfig, ZoneGrid
from urbansim.analysis.replay import ReplayRun, central_zones, export_replay, free_by_area, replay_data
from urbansim.core.kpis import compute_kpis
from urbansim.policies.dispatch import NearestVehiclePolicy

HARNESS = Path(__file__).parent / "js" / "replay_harness.js"
TIMES = [0.0, 12.4, 47.0, 90.3, 133.3]


@pytest.fixture(scope="module")
def run():
    log = (
        Simulation(CFG, NearestVehiclePolicy(), drivers=DriversConfig(behavior=ToCorner(), zone_km=2.0))
        .run()
        .log
    )
    return ReplayRun("canto", log, (30.0, 150.0), compute_kpis(log, (30.0, 150.0)), {"p90_wait_min": 7})


def test_agents_block_schema(run):
    data = replay_data([run], "teste")
    ag = data["runs"][0]["agents"]
    assert ag["behavior"] == "canto" and ag["zone_k"] == 2 and ag["zones_per_side"] == 5
    assert len(ag["decisions"]) == len(run.log.decisions)
    assert len(ag["free_series"]) == int(run.log.horizon)
    assert all(len(d) == 11 for d in ag["decisions"])
    assert data["runs"][0]["legs"] and {leg[1] for leg in data["runs"][0]["legs"]} == {0, 1, 2, 3}
    json.dumps(data)


def test_central_zones_of_base_grid():
    z = ZoneGrid(21, 0.5, 1.5)
    assert central_zones(z, 21) == [16, 17, 18, 23, 24, 25, 30, 31, 32]  # o 3 × 3 do meio


def test_free_by_area_counts_every_free_car(run):
    zones = ZoneGrid(CFG.grid_size, CFG.cell_km, 2.0)
    central = set(central_zones(zones, CFG.grid_size))
    for t in TIMES:
        c, p = free_by_area(run.log, t, zones, central)
        free = sum(
            leg.state in ("idle", "repositioning") and leg.t_start <= t < leg.t_end for leg in run.log.legs
        )
        assert c + p == free


def _card(log, vid, t):
    trips = sum(leg.state == "occupied" and leg.t_end <= t for leg in log.legs_of(vid))
    free = sum(
        max(0.0, min(leg.t_end, t) - leg.t_start)
        for leg in log.legs_of(vid)
        if leg.state in ("idle", "repositioning")
    )
    empty = 0.0
    for leg in log.legs_of(vid):
        if leg.state in ("to_pickup", "repositioning") and leg.t_start < t:
            done = min(leg.t_end, t) - leg.t_start
            empty += min(len(leg.route) - 1, done * CFG.speed_kmh / 60 / CFG.cell_km) * CFG.cell_km
    decisions = sum(d.vehicle_id == vid and d.t <= t for d in log.decisions)
    return trips, free / t if t > 0 else 0.0, empty, decisions


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js não instalado")
def test_viewer_free_counts_and_card_match_log(run, tmp_path):
    path = export_replay([run, run], tmp_path / "r.html", "teste")
    vid = 3
    cmd = ["node", str(HARNESS), str(path), json.dumps(TIMES), str(vid)]
    result = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)
    zones = ZoneGrid(CFG.grid_size, CFG.cell_km, 2.0)
    central = set(central_zones(zones, CFG.grid_size))
    for t, panels in zip(TIMES, result["out"], strict=True):
        got = panels[0]
        assert got["free"] == list(free_by_area(run.log, t, zones, central)), f"t={t}"
        trips, share, empty, ndec = _card(run.log, vid, t)
        card = got["card"]
        assert card["trips"] == trips and card["decisions"] == ndec, f"t={t}"
        assert card["freeShare"] == pytest.approx(share) and card["emptyKm"] == pytest.approx(empty)
        assert f"Motorista {vid}" in got["cardHtml"]
    assert "foi para lá" in result["out"][-1][0]["cardHtml"] or "ficou" in result["out"][-1][0]["cardHtml"]
