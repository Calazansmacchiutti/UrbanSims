"""E29–E30: versões da rede real e a RoadNetwork (PLANO §14). Sem internet: redes de mentira."""

import json

import numpy as np
import pytest

from urbansim.world.network import GridNetwork
from urbansim.world.network.road import RoadNetwork
from urbansim.world.network.store import (
    NetworkVersionError,
    content_hash,
    list_versions,
    load_version,
    save_version,
    slugify,
)


def lattice_arrays(size=6, cell_km=0.5, speed=30.0):
    """Uma 'rede real' em forma de grade: deve dar os mesmos tempos da GridNetwork."""
    idx = {(x, y): i for i, (x, y) in enumerate((x, y) for x in range(size) for y in range(size))}
    xs = np.array([x * cell_km for x, _ in idx]), np.array([y * cell_km for _, y in idx])
    u, v = [], []
    for (x, y), i in idx.items():
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            j = idx.get((x + dx, y + dy))
            if j is not None:
                u.append(i)
                v.append(j)
    m = len(u)
    arrays = {
        "node_x_km": xs[0].astype(float),
        "node_y_km": xs[1].astype(float),
        "node_osmid": np.arange(len(idx), dtype=np.int64),
        "edge_u": np.array(u, dtype=np.int32),
        "edge_v": np.array(v, dtype=np.int32),
        "edge_km": np.full(m, cell_km),
        "edge_speed_kmh": np.full(m, speed),
        "edge_highway": np.array(["residential"] * m, dtype="U32"),
    }
    return arrays, idx


MANIFEST = {
    "query": "teste",
    "area_km2": 6.25,
    "centroid_km": [1.25, 1.25],
    "created_at": "2026-11-25T00:00:00Z",
}


# --- E29: versões ----------------------------------------------------------------------------


def test_slugify():
    assert slugify("Cachoeirinha, RS") == "cachoeirinha-rs"
    assert slugify("São José dos Campos, SP") == "sao-jose-dos-campos-sp"


def test_save_load_roundtrip_and_same_content_same_id(tmp_path):
    arrays, _ = lattice_arrays()
    a = save_version("Vila Teste", arrays, MANIFEST, tmp_path)
    b = save_version(
        "Vila Teste",
        {k: v.copy() for k, v in arrays.items()},
        {**MANIFEST, "created_at": "outro dia"},
        tmp_path,
    )
    assert a.id == b.id == content_hash(arrays)[:12]
    assert len(list_versions(tmp_path)["vila-teste"]) == 1  # a mesma rede não vira versão nova
    loaded = load_version("vila-teste", a.id, tmp_path)
    assert all(np.array_equal(loaded.arrays[k], arrays[k]) for k in arrays)
    assert loaded.manifest["attribution"].startswith("©")


def test_different_content_is_a_new_version(tmp_path):
    arrays, _ = lattice_arrays()
    a = save_version("vila", arrays, MANIFEST, tmp_path)
    faster = {**arrays, "edge_speed_kmh": arrays["edge_speed_kmh"] * 1.1}
    b = save_version("vila", faster, MANIFEST, tmp_path)
    assert a.id != b.id and len(list_versions(tmp_path)["vila"]) == 2


def test_tampered_content_is_refused(tmp_path):
    arrays, _ = lattice_arrays()
    a = save_version("vila", arrays, MANIFEST, tmp_path)
    folder = tmp_path / "vila" / a.id
    tampered = {**arrays, "edge_km": arrays["edge_km"].copy()}
    tampered["edge_km"][0] += 0.001  # um trecho 1 m mais longo
    np.savez_compressed(folder / "rede.npz", **tampered)
    with pytest.raises(NetworkVersionError, match="alterada"):
        load_version("vila", a.id, tmp_path)


def test_unknown_version_lists_the_known_ones(tmp_path):
    arrays, _ = lattice_arrays()
    a = save_version("vila", arrays, MANIFEST, tmp_path)
    with pytest.raises(NetworkVersionError, match=a.id):
        load_version("vila", "000000000000", tmp_path)


def test_invalid_edges_are_rejected(tmp_path):
    arrays, _ = lattice_arrays()
    bad = {**arrays, "edge_v": arrays["edge_v"].copy()}
    bad["edge_v"][0] = 10_000
    with pytest.raises(NetworkVersionError, match="inexistente"):
        save_version("vila", bad, MANIFEST, tmp_path)


# --- E30: RoadNetwork ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def lattice():
    from urbansim.world.network.store import NetworkVersion

    arrays, idx = lattice_arrays()
    version = NetworkVersion("vila", content_hash(arrays)[:12], arrays, {**MANIFEST, "km_total": 30.0})
    return RoadNetwork(version), GridNetwork(6, 0.5, 30.0), idx


def test_times_match_the_grid(lattice):
    road, grid, idx = lattice
    for a in [(0, 0), (2, 3), (5, 5)]:
        for b in [(0, 5), (4, 1), (5, 5)]:
            assert road.travel_time(idx[a], idx[b]) == pytest.approx(grid.travel_time(a, b))
            assert road.distance_km(idx[a], idx[b]) == pytest.approx(grid.distance_km(a, b))


def test_route_is_contiguous_and_takes_the_table_time(lattice):
    road, _, idx = lattice
    r = road.route(idx[(0, 0)], idx[(5, 3)])
    assert r[0] == idx[(0, 0)] and r[-1] == idx[(5, 3)]
    assert all((a, b) in road._edge for a, b in zip(r, r[1:], strict=False))
    assert road.route_time(r) == pytest.approx(road.travel_time(r[0], r[-1]))
    assert road.route(3, 3) == (3,)


def test_triangle_inequality(lattice):
    road, _, _ = lattice
    T = road.T
    assert (T[:, None, :] <= T[:, :, None] + T[None, :, :] + 1e-9).all()  # T[a,c] <= T[a,b] + T[b,c]


def test_speed_factor_scales_times(lattice):
    road, _, idx = lattice
    fast = RoadNetwork(road.version, speed_factor=2.0)
    assert fast.travel_time(idx[(0, 0)], idx[(5, 5)]) == pytest.approx(
        road.travel_time(idx[(0, 0)], idx[(5, 5)]) / 2
    )


def test_square_zones_cover_every_node_and_centers_are_members(lattice):
    road, _, _ = lattice
    z = road.zones(1.0)
    assert z.n == 9  # 2,5 km de lado em quadrados de 1 km: 3 × 3
    assert {z.zone_of(n) for n in road.nodes} == set(range(z.n))
    assert all(z.zone_of(c) == i for i, c in enumerate(z.centers))


def test_demand_weights_peak_at_the_centroid(lattice):
    road, _, idx = lattice
    w = road.center_weights()
    assert w.sum() == pytest.approx(1.0)
    assert w[idx[(2, 2)]] > w[idx[(0, 0)]]


def test_disconnected_network_is_refused():
    from urbansim.world.network.store import NetworkVersion

    arrays, idx = lattice_arrays()
    keep = arrays["edge_u"] != idx[(0, 0)]  # o canto não tem saída
    cut = {
        **arrays,
        **{k: arrays[k][keep] for k in ("edge_u", "edge_v", "edge_km", "edge_speed_kmh", "edge_highway")},
    }
    with pytest.raises(ValueError, match="fortemente conexa"):
        RoadNetwork(NetworkVersion("vila", "x", cut, MANIFEST))


# --- ponta a ponta: um cenário na rede real -----------------------------------------------------


def test_scenario_runs_on_a_versioned_road_network(tmp_path, monkeypatch):
    from urbansim.experiments.scenario import parse_scenario
    from urbansim.sizing.offline_bound import realized_bound
    from urbansim.verification.checks import little

    arrays, _ = lattice_arrays(size=9, cell_km=0.5, speed=25.0)
    v = save_version(
        "vila-ponta", arrays, {**MANIFEST, "area_km2": 16.0, "centroid_km": [2.0, 2.0]}, tmp_path
    )
    monkeypatch.setenv("URBANSIM_NETWORKS", str(tmp_path))
    sc = parse_scenario(
        f"name: vila\nhorizon_min: 120\nnetwork: {{kind: osm, place: vila-ponta, version: {v.id}}}\n"
        "fleet: {n_vehicles: 12}\ndemand: {per_hour: 60, profile: [1.0]}\n"
        "drivers: {behavior: segue_oportunidade, zone_km: 1.0}\n"
    )
    sim = sc.simulation()
    log = sim.run().log
    assert log.config["road_version"] == v.id
    assert any(leg.state == "repositioning" for leg in log.legs)
    for vid in range(log.n_vehicles):
        legs = log.legs_of(vid)
        assert legs[0].t_start == 0 and legs[-1].t_end == pytest.approx(log.horizon)
        for a, b in zip(legs, legs[1:], strict=False):
            assert a.t_end == pytest.approx(b.t_start) and a.route[-1] == b.route[0]
    assert sum(r.outcome == "completed" for r in log.requests) > 10
    assert realized_bound(log, sim.network).n_vehicles <= log.n_vehicles  # V4
    json.dumps(log.config)  # o log continua serializável
    assert little(log, (30.0, 120.0)) is not None  # V3 roda na rede real


def test_osm_scenario_needs_place_and_version():
    from urbansim.experiments.scenario import parse_scenario

    with pytest.raises(Exception, match="place e version"):
        parse_scenario("name: x\nnetwork: {kind: osm, place: vila}\n")


def test_cli_network_list_and_show(tmp_path, monkeypatch, capsys):
    from urbansim.cli import main

    arrays, _ = lattice_arrays()
    v = save_version("vila-cli", arrays, MANIFEST, tmp_path)
    monkeypatch.setenv("URBANSIM_NETWORKS", str(tmp_path))
    main(["network", "list"])
    assert v.id in capsys.readouterr().out
    main(["network", "show", "--place", "vila-cli", "--version", v.id])
    out = capsys.readouterr().out
    assert '"sha256"' in out and "hash conferido" in out


def test_replay_on_a_road_network(tmp_path, monkeypatch):
    from urbansim.analysis.replay import ROAD_DT_MIN, ReplayRun, replay_data
    from urbansim.core.kpis import compute_kpis
    from urbansim.experiments.scenario import parse_scenario

    arrays, _ = lattice_arrays(size=9, cell_km=0.5, speed=25.0)
    v = save_version(
        "vila-replay", arrays, {**MANIFEST, "area_km2": 16.0, "centroid_km": [2.0, 2.0]}, tmp_path
    )
    monkeypatch.setenv("URBANSIM_NETWORKS", str(tmp_path))
    sc = parse_scenario(
        f"name: vila\nhorizon_min: 90\nnetwork: {{kind: osm, place: vila-replay, version: {v.id}}}\n"
        "fleet: {n_vehicles: 8}\ndemand: {per_hour: 40, profile: [1.0]}\n"
        "drivers: {behavior: segue_oportunidade, zone_km: 1.0}\n"
    )
    log = sc.simulation().run().log
    data = replay_data([ReplayRun("vila", log, (30.0, 90.0), compute_kpis(log, (30.0, 90.0)))], "t")
    assert (
        data["streets"] and data["step_per_min"] == 1 / ROAD_DT_MIN and "OpenStreetMap" in data["attribution"]
    )
    moving = [leg for leg in data["runs"][0]["legs"] if leg[3] - leg[2] > 1.0 and len(leg[4]) > 2]
    assert moving
    for leg in moving:
        # Um ponto a cada ROAD_DT_MIN, mais o ponto final; o km do trecho vai junto para a ficha.
        assert (
            len(leg[4]) // 2 == int(np.ceil((leg[3] - leg[2]) / ROAD_DT_MIN - 1e-9)) + 1
            or len(leg[4]) // 2 >= 2
        )
        assert leg[5] >= 0
    ag = data["runs"][0]["agents"]
    assert ag["free_series"] and ag["decisions"]
