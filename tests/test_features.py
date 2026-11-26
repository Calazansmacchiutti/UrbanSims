"""Camada 1 do PLANO §20 (E42): feições por cruzamento, sem rede (pontos sintéticos)."""

import numpy as np
import pytest

from urbansim.world.network import features as ft
from urbansim.world.network.store import NetworkVersion


def _net():
    # quatro cruzamentos numa linha, a 1 km um do outro; o do meio (1) liga a três
    arrays = {
        "node_x_km": np.array([0.0, 1.0, 2.0, 1.0]),
        "node_y_km": np.array([0.0, 0.0, 0.0, 1.0]),
        "edge_u": np.array([0, 1, 1, 2, 1, 3], dtype=np.int32),
        "edge_v": np.array([1, 0, 2, 1, 3, 1], dtype=np.int32),
    }
    return NetworkVersion("teste", "abc", arrays, {"query": "Teste"})


def _points(**kw):
    pts = {f: np.zeros((0, 2)) for f in ft.FEATURES}
    pts.update({k: np.array(v, dtype=float) for k, v in kw.items()})
    return pts


def test_union_tags_true_wins_and_lists_merge():
    u = ft.union_tags()
    assert u["shop"] is True
    assert set(u["highway"]) >= {"traffic_signals", "stop", "give_way", "crossing", "bus_stop"}
    assert set(u["amenity"]) >= {"parking", "school", "hospital", "restaurant"}


def test_matches_reads_any_tag_and_ignores_missing():
    assert ft.matches({"highway": "traffic_signals"}, ft.GROUPS["controle"]["semaforo"])
    assert not ft.matches({"highway": "stop"}, ft.GROUPS["controle"]["semaforo"])
    assert ft.matches({"shop": "bakery"}, ft.GROUPS["comercio"]["comercio"])
    assert not ft.matches({"shop": float("nan")}, ft.GROUPS["comercio"]["comercio"])
    assert ft.matches({"public_transport": "station"}, ft.GROUPS["trilhos"]["estacao_trilhos"])


def test_control_counts_go_to_the_nearest_junction_within_30m():
    net = _net()
    xy = np.column_stack([net.arrays["node_x_km"], net.arrays["node_y_km"]])
    # dois sinais no cruzamento 1 (a 10 e 20 m), um longe de tudo (0,5 km)
    c = ft.node_counts(xy, _points(semaforo=[[1.01, 0.0], [1.0, 0.02], [0.5, 0.0]]))
    assert c["n_semaforo"].tolist() == [0, 2, 0, 0]


def test_generator_counts_by_radius():
    net = _net()
    xy = np.column_stack([net.arrays["node_x_km"], net.arrays["node_y_km"]])
    c = ft.node_counts(xy, _points(comercio=[[0.1, 0.0], [0.4, 0.0], [2.0, 0.2]]))
    assert c["n_comercio_r250"].tolist() == [1, 0, 1, 0]
    assert c["n_comercio_r500"].tolist() == [2, 0, 1, 0]


def test_save_load_roundtrip_and_hash_check(tmp_path):
    net = _net()
    xy = np.column_stack([net.arrays["node_x_km"], net.arrays["node_y_km"]])
    pts = _points(semaforo=[[1.0, 0.0]], comercio=[[0.1, 0.0], [5.0, 5.0]])
    inside = {f: np.ones(len(p), bool) for f, p in pts.items()}
    inside["comercio"] = np.array([True, False])  # o segundo é da folga, fora do município
    arrays = ft.build_arrays(xy, pts, np.array([0.5, 0.2, 0.5, 0.1]), inside)
    fv = ft.save_features(net, arrays, {"query": "Teste", "area_km2": 4.0}, root=tmp_path)
    assert fv.manifest["counts_inside"]["comercio"] == 1
    again = ft.load_features("teste", "abc", root=tmp_path)
    assert again.id == fv.id
    # mesmo conteúdo, mesmo id
    assert ft.save_features(net, arrays, {"query": "Teste", "area_km2": 4.0}, root=tmp_path).id == fv.id
    cov = ft.coverage(net, again)
    assert cov["n_junctions"] == 1
    assert cov["rows"]["semaforo"]["share_nodes"] == 1.0  # o único cruzamento de 3 vias tem sinal
    assert cov["rows"]["comercio"]["total"] == 1
    assert "semaforo" in ft.coverage_markdown([cov])
    # adulterar o conteúdo quebra o hash
    npz = tmp_path / "teste" / "abc" / "feicoes" / fv.id / "feicoes.npz"
    data = dict(np.load(npz))
    data["n_semaforo"] = data["n_semaforo"] + 1
    np.savez_compressed(npz, **data)
    with pytest.raises(ft.FeatureVersionError):
        ft.load_features("teste", "abc", fv.id, root=tmp_path)
