"""E34: leitura do dado da TLC, zonas → cruzamentos, traço de pedidos e ajuste de velocidade. Dados de mentira."""

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("pyarrow")
gpd = pytest.importorskip("geopandas")

from shapely.geometry import box  # noqa: E402
from test_road_network import MANIFEST, lattice_arrays  # noqa: E402

from urbansim.world import tlc  # noqa: E402
from urbansim.world.network.road import RoadNetwork  # noqa: E402
from urbansim.world.network.store import NetworkVersion, content_hash  # noqa: E402

CRS = "EPSG:32618"
ORIGIN = (580.0, 4500.0)  # km, UTM 18N


@pytest.fixture(scope="module")
def net():
    arrays, _ = lattice_arrays(size=6, cell_km=0.5, speed=30.0)  # 2,5 km × 2,5 km
    m = {**MANIFEST, "crs": CRS, "origin_utm_km": list(ORIGIN), "km_total": 30.0}
    return RoadNetwork(NetworkVersion("vila", content_hash(arrays)[:12], arrays, m))


@pytest.fixture(scope="module")
def zones_file(tmp_path_factory):
    """Zona 1 = metade oeste, zona 2 = metade leste, zona 3 = fora da rede."""
    x0, y0 = ORIGIN[0] * 1000, ORIGIN[1] * 1000
    gdf = gpd.GeoDataFrame(
        {"LocationID": [1, 2, 3]},
        geometry=[
            box(x0 - 100, y0 - 100, x0 + 1200, y0 + 2600),
            box(x0 + 1200, y0 - 100, x0 + 2600, y0 + 2600),
            box(x0 + 9000, y0, x0 + 9500, y0 + 500),
        ],
        crs=CRS,
    )
    path = tmp_path_factory.mktemp("zonas") / "zonas.shp"
    gdf.to_file(path)
    return path


def test_zone_nodes_cover_the_network_and_are_deterministic(net, zones_file):
    zn = tlc.zone_nodes(net, zones_file, {1, 2, 3})
    assert set(zn) == {1, 2}  # a zona 3 não tem cruzamentos
    assert sum(len(v) for v in zn.values()) == len(net.nodes)
    assert all((net.xy[zn[1], 0] < 1.2).all() for _ in [0]) and (net.xy[zn[2], 0] > 1.2).all()
    again = tlc.zone_nodes(net, zones_file, {1, 2, 3})
    assert all(np.array_equal(zn[k], again[k]) for k in zn)


def _fake_trips(n=400, seed=0):
    rng = np.random.default_rng(seed)
    t0 = pd.Timestamp("2026-09-09 16:00")
    req = t0 + pd.to_timedelta(np.sort(rng.uniform(0, 240, n)), unit="min")
    wait = rng.uniform(1, 8, n)
    trip = rng.uniform(5, 20, n)
    return pd.DataFrame(
        {
            "request_datetime": req,
            "on_scene_datetime": req + pd.to_timedelta(wait, unit="min"),
            "pickup_datetime": req + pd.to_timedelta(wait + 1, unit="min"),
            "PULocationID": rng.choice([1, 2, 3], n, p=[0.6, 0.39, 0.01]),
            "DOLocationID": rng.choice([1, 2, 3, 99], n, p=[0.5, 0.4, 0.05, 0.05]),
            "trip_miles": trip * 0.2,
            "trip_time": (trip * 60).astype(int),
        }
    )


def test_load_trips_keeps_internal_trips_and_derives_minutes(tmp_path):
    df = _fake_trips()
    path = tmp_path / "fhvhv.parquet"
    df.to_parquet(path)
    got = tlc.load_trips(path, {1, 2, 3})
    expected = df[df.PULocationID.isin({1, 2, 3}) & df.DOLocationID.isin({1, 2, 3})]
    assert len(got) == len(expected)
    assert got.wait_min.to_numpy() == pytest.approx(
        ((expected.on_scene_datetime - expected.request_datetime).dt.total_seconds() / 60).to_numpy()
    )
    assert got.trip_min.to_numpy() == pytest.approx(expected.trip_time.to_numpy() / 60)


def test_window_and_trace(net, zones_file):
    zn = tlc.zone_nodes(net, zones_file, {1, 2, 3})
    df = _fake_trips()
    df["wait_min"], df["trip_min"] = 0.0, df.trip_time / 60
    w = tlc.window(df, "2026-09-09", 18, 19)
    assert len(w) and (w.request_datetime.dt.hour == 18).all()
    t0 = pd.Timestamp("2026-09-09 16:00")
    reqs, oz, dropped = tlc.trace_requests(df, t0, zn, np.random.default_rng(1))
    assert len(reqs) + dropped == len(df)
    times = [r.requested_at for r in reqs]
    assert times == sorted(times) and times[0] >= 0 and times[-1] < 240
    for r in reqs:  # o cruzamento sorteado está na zona do pedido
        assert r.origin in set(zn[oz[r.id]]) and r.patience is None
    # Controle: embaralhar as origens mantém o multiconjunto de zonas de origem e muda a sequência.
    inside = df[df.PULocationID.isin([1, 2]) & df.DOLocationID.isin([1, 2])]
    a, za, _ = tlc.trace_requests(inside, t0, zn, np.random.default_rng(2))
    b, zb, _ = tlc.trace_requests(inside, t0, zn, np.random.default_rng(2), shuffle_origins=True)
    from collections import Counter

    ca, cb = Counter(za.values()), Counter(zb.values())
    # só mudam os descartes de origem = destino sorteados (cerca de 5% das viagens na mesma zona)
    assert all(abs(ca[z] - cb[z]) <= max(5, 0.05 * ca[z]) for z in (1, 2))
    assert [za[i] for i in range(min(len(a), len(b)))] != [zb[i] for i in range(min(len(a), len(b)))]


def test_speed_factor_recovers_a_known_slowdown(net, zones_file):
    zn = tlc.zone_nodes(net, zones_file, {1, 2})
    rng = np.random.default_rng(0)
    rows = []
    for _ in range(300):  # viagens observadas exatamente 2,5 vezes mais lentas que o fluxo livre
        a, b = rng.choice([1, 2], 2)
        o, d = int(rng.choice(zn[a])), int(rng.choice(zn[b]))
        if o != d:
            rows.append({"PULocationID": a, "DOLocationID": b, "trip_min": net.travel_time(o, d) * 2.5})
    df = pd.DataFrame(rows)
    free, obs = tlc.free_flow_times(df, net, zn, np.random.default_rng(5))
    f = tlc.fit_speed_factor(free, obs)
    # O sorteio do cruzamento dentro da zona embaralha os pares, mas a mediana fica perto de 1 / 2,5.
    assert 0.3 < f < 0.55
