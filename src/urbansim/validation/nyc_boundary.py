"""Manhattan como região aberta (E45d2, PLANO §28): monta a condição de contorno a partir da TLC.

É a montagem da camada 2 (dado). O motor só recebe pedidos e um ``BoundaryFlows`` (§28.8); numa cidade sem viagens,
uma montagem estrutural entra no lugar desta, sem mexer no motor.

Para um dia e a janela [H0, H1):

- **pedidos**: os de dentro da ilha (como no §16) e os que saem dela. O destino de um pedido de saída é o portão de
  menor custo: tempo no grafo do embarque até o portão, mais a distância em linha reta do portão ao centróide da
  zona de destino, à velocidade mediana das corridas que saem. Para a zona 265 ("Outside of NYC"), que não tem
  polígono, o portão é o mais rápido pelo grafo entre Holland, Lincoln, George Washington e Henry Hudson;
- **nascimentos ocupados**: cada corrida de fora que termina na ilha dentro da janela. O carro nasce livre num
  cruzamento sorteado na zona do desembarque, na hora do desembarque;
- **nascimentos vazios** (o termo latente):
  - ``return`` (retorno com atraso, §28.3): cada corrida que saiu da ilha entre H0 − 4 h e H1 devolve ρ carro no seu
    portão, depois do atraso (a duração da corrida mais a volta mediana da zona, E45d0). Isso dá uma intensidade por
    portão e minuto; os carros saem de um processo de Cox com o CV e a memória do E39;
  - ``constant`` (o controle): o mesmo ρ vezes as saídas do dia, espalhado igualmente pelas 24 horas, com os
    portões na proporção das saídas do dia.
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np

from urbansim.core.boundary import Birth, BoundaryFlows
from urbansim.core.entities import Request
from urbansim.validation import nyc

E45D0 = Path("docs/resultados/e45/e45d0.json")
OUTSIDE_NYC = 265
HUDSON = ("Holland Tunnel", "Lincoln Tunnel", "George Washington Bridge Lower Level", "Henry Hudson Parkway")
COX_CV, COX_TAU, COX_STEP = 0.0742, 1.53, 1.0  # E39, calibrado na TLC
LOOKBACK_H = 4  # saídas que ainda podem voltar dentro da janela (p90 do atraso: 64–124 min; Newark e Queens mais)
STREAM_BIRTHS = 4646


@lru_cache(maxsize=1)
def e45d0() -> dict:
    return json.loads(E45D0.read_text("utf-8"))


@lru_cache(maxsize=1)
def _month():
    """Viagens com uma ponta em Manhattan (todas as do mês), mais tabelas de apoio."""
    import pandas as pd
    import pyarrow.dataset as ds

    from urbansim.world import tlc

    d = tlc.tlc_dir()
    lookup = pd.read_csv(d / "taxi_zone_lookup.csv")
    man = sorted(int(i) for i in lookup.loc[lookup["Borough"] == "Manhattan", "LocationID"])
    cols = ["request_datetime", "on_scene_datetime", "pickup_datetime", "dropoff_datetime", "PULocationID",
            "DOLocationID", "trip_miles", "trip_time"]
    f = ds.field("PULocationID").isin(man) | ds.field("DOLocationID").isin(man)
    df = ds.dataset(d / f"fhvhv_tripdata_{nyc.MONTH}.parquet").to_table(columns=cols, filter=f).to_pandas()
    pu, do = df["PULocationID"].isin(man), df["DOLocationID"].isin(man)
    df["kind"] = np.where(pu & do, "intra", np.where(pu, "leave", "enter"))
    df["wait_min"] = (df["on_scene_datetime"] - df["request_datetime"]).dt.total_seconds() / 60.0
    enter = df[df["kind"] == "enter"]
    back = (enter.groupby("PULocationID")["trip_time"].median() / 60.0).to_dict()
    back_all = float(enter["trip_time"].median() / 60.0)
    lv = df[(df["kind"] == "leave") & (df["trip_time"] > 0) & (df["trip_miles"] > 0)]
    v_out = float(np.median(lv["trip_miles"] * 1.609344 / (lv["trip_time"] / 3600.0)))
    return df, set(man), back, back_all, v_out


@lru_cache(maxsize=1)
def _centroids() -> dict[int, tuple[float, float]]:
    import geopandas as gpd

    from urbansim.world import tlc
    from urbansim.world.network.store import load_version

    v = load_version(nyc.PLACE, nyc.VERSION)
    x0, y0 = v.manifest["origin_utm_km"]
    gdf = gpd.read_file(next((tlc.tlc_dir() / "taxi_zones").rglob("*.shp"))).to_crs(v.manifest["crs"])
    c = gdf.geometry.centroid
    return {int(z): (p.x / 1000 - x0, p.y / 1000 - y0) for z, p in zip(gdf["LocationID"], c, strict=True)}


def gates() -> list[dict]:
    return e45d0()["gates"]["gates"]


class GateChooser:
    """O portão de menor custo para sair da ilha, do nó de embarque até a zona de destino."""

    def __init__(self, net, v_out_kmh: float) -> None:
        self.net, self.v = net, v_out_kmh
        g = gates()
        self.nodes = np.array([q["node"] for q in g])
        self.names = [q["names"][0] for q in g]
        self.xy = np.array([[q["x_km"], q["y_km"]] for q in g])
        self.hudson = np.array([any(h in q["names"] for h in HUDSON) for q in g])
        self.cen = _centroids()
        self._out: dict[int, np.ndarray] = {}

    def out_min(self, zone: int) -> np.ndarray:
        if zone not in self._out:
            if zone in self.cen:
                cx, cy = self.cen[zone]
                self._out[zone] = np.hypot(self.xy[:, 0] - cx, self.xy[:, 1] - cy) / self.v * 60.0
            else:  # 265 e zonas desconhecidas: só os portões do Hudson e do norte, pelo grafo
                self._out[zone] = np.where(self.hudson, 0.0, np.inf)
        return self._out[zone]

    def choose(self, origin_node: int, zone: int) -> int:
        inside = self.net.T[origin_node, self.nodes]
        return int(np.argmin(inside + self.out_min(zone)))


def build(day: str, seed: int, net, zn: dict, profile: str = "return", rho: float | None = None):
    """Pedidos, zona de origem por pedido, ``BoundaryFlows`` e um resumo, para o dia ``day``."""
    import pandas as pd

    if profile not in ("return", "constant"):
        raise ValueError(f"perfil latente desconhecido: {profile}")
    df, man, back, back_all, v_out = _month()
    rho = e45d0()["balance"]["rho_weekdays_by_day"] if rho is None else rho
    t0 = pd.Timestamp(day) + pd.Timedelta(hours=nyc.H0)
    t1 = pd.Timestamp(day) + pd.Timedelta(hours=nyc.H1)
    horizon = (t1 - t0).total_seconds() / 60.0
    rng = np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(7,)))
    chooser = GateChooser(net, v_out)

    def node_in(zone):
        nodes = zn.get(int(zone))
        return None if nodes is None or len(nodes) == 0 else int(nodes[rng.integers(len(nodes))])

    # 1. pedidos: dentro e saindo, pela hora do pedido
    w = df[(df["request_datetime"] >= t0) & (df["request_datetime"] < t1) & df["kind"].isin(["intra", "leave"])]
    w = w.sort_values("request_datetime", kind="stable")
    reqs, origin_zone, exits, dropped = [], {}, set(), 0
    gate_count = np.zeros(len(chooser.nodes), int)
    for t, a, b, k in zip(((w["request_datetime"] - t0).dt.total_seconds() / 60.0).to_numpy(),
                          w["PULocationID"].to_numpy(int), w["DOLocationID"].to_numpy(int), w["kind"].to_numpy(),
                          strict=True):
        o = node_in(a)
        if o is None:
            dropped += 1
            continue
        if k == "intra":
            dnode = node_in(b)
            if dnode is None or dnode == o:
                dropped += 1
                continue
        else:
            gi = chooser.choose(o, int(b))
            gate_count[gi] += 1
            dnode = int(chooser.nodes[gi])
            if dnode == o:
                dropped += 1
                continue
        rid = len(reqs)
        reqs.append(Request(id=rid, requested_at=float(t), origin=o, destination=dnode, patience=None))
        origin_zone[rid] = int(a)
        if k == "leave":
            exits.add(rid)

    # 2. nascimentos ocupados: corridas de fora que terminam na ilha dentro da janela
    births = []
    e = df[(df["kind"] == "enter") & (df["dropoff_datetime"] >= t0) & (df["dropoff_datetime"] < t1)]
    for t, z in zip(((e["dropoff_datetime"] - t0).dt.total_seconds() / 60.0).to_numpy(),
                    e["DOLocationID"].to_numpy(int), strict=True):
        nd = node_in(z)
        if nd is not None:
            births.append(Birth(float(t), nd, "occupied"))
    n_occ = len(births)

    # 3. nascimentos vazios: intensidade por portão e minuto, depois Cox
    day0 = pd.Timestamp(day)
    if profile == "return":
        lv = df[(df["kind"] == "leave") & (df["pickup_datetime"] >= t0 - pd.Timedelta(hours=LOOKBACK_H))
                & (df["pickup_datetime"] < t1)]
        lag = lv["trip_time"].to_numpy(float) / 60.0 + lv["DOLocationID"].map(lambda z: back.get(z, back_all)).to_numpy()
        t_back = (lv["pickup_datetime"] - t0).dt.total_seconds().to_numpy() / 60.0 + lag
        # portão de cada saída: o de menor custo a partir de um cruzamento sorteado na zona de embarque
        g_idx = []
        for a, b in zip(lv["PULocationID"].to_numpy(int), lv["DOLocationID"].to_numpy(int), strict=True):
            o = node_in(a)
            g_idx.append(-1 if o is None else chooser.choose(o, int(b)))
        g_idx = np.array(g_idx)
        keep = (t_back >= 0) & (t_back < horizon) & (g_idx >= 0)
        lam = np.zeros((len(chooser.nodes), int(math.ceil(horizon))))
        np.add.at(lam, (g_idx[keep], t_back[keep].astype(int)), rho)
    else:
        dl = df[(df["kind"] == "leave") & (df["pickup_datetime"] >= day0) & (df["pickup_datetime"] < day0 + pd.Timedelta(days=1))]
        share = gate_count / max(1, gate_count.sum())
        per_min = rho * len(dl) / (24 * 60)
        lam = np.outer(share, np.full(int(math.ceil(horizon)), per_min))
    srng = np.random.default_rng(np.random.SeedSequence(seed, spawn_key=(STREAM_BIRTHS,)))
    sigma = math.sqrt(math.log1p(COX_CV**2))
    phi = math.exp(-COX_STEP / COX_TAU)
    x = np.empty(lam.shape[1])
    x[0] = srng.standard_normal()
    for i in range(1, len(x)):
        x[i] = phi * x[i - 1] + math.sqrt(1 - phi**2) * srng.standard_normal()
    mult = np.exp(sigma * x - sigma**2 / 2)
    counts = srng.poisson(lam * mult[None, :])
    for gi, m in zip(*np.nonzero(counts), strict=True):
        for _ in range(int(counts[gi, m])):
            births.append(Birth(float(m + srng.random()), int(chooser.nodes[gi]), "empty"))
    flows = BoundaryFlows(births=tuple(births), exit_requests=frozenset(exits), gates=tuple(int(n) for n in chooser.nodes))
    info = {"day": day, "profile": profile, "rho": rho, "requests": len(reqs), "exit_requests": len(exits),
            "births_occupied": n_occ, "births_empty": len(births) - n_occ, "latent_expected": float(lam.sum()),
            "dropped": dropped, "v_out_kmh": round(v_out, 1),
            "gate_share_exits": {chooser.names[i]: round(float(c / max(1, gate_count.sum())), 4)
                                 for i, c in enumerate(gate_count) if c}}
    return reqs, origin_zone, flows, info


def tlc_targets(day: str) -> dict:
    """Alvos da TLC no dia: espera média 18h–19h (dentro + saindo, e só dentro) e fluxos de borda por hora."""
    import pandas as pd

    df, *_ = _month()
    t0 = pd.Timestamp(day) + pd.Timedelta(hours=nyc.H0)
    out = {}
    m0, m1 = t0 + pd.Timedelta(minutes=nyc.M0), t0 + pd.Timedelta(minutes=nyc.M1)
    w = df[(df["request_datetime"] >= m0) & (df["request_datetime"] < m1)]
    for name, kinds in (("mean_wait_18_19", ["intra", "leave"]), ("mean_wait_18_19_intra", ["intra"])):
        out[name] = float(w[w["kind"].isin(kinds)]["wait_min"].mean())  # sem filtro, como o alvo do §16
    hours = range(nyc.H0, nyc.H1)
    t1 = pd.Timestamp(day) + pd.Timedelta(hours=nyc.H1)
    # espera média por hora do pedido, dentro + saindo, sem filtro (alvo da calibração por hora, PLANO §29.4)
    a = df[df["kind"].isin(["intra", "leave"]) & (df["request_datetime"] >= t0) & (df["request_datetime"] < t1)]
    out["wait_by_hour"] = {h: float(a[a["request_datetime"].dt.hour == h]["wait_min"].mean()) for h in hours}
    ent = df[(df["kind"] == "enter") & (df["dropoff_datetime"] >= t0) & (df["dropoff_datetime"] < t1)]
    # saídas pedidas na janela, pela hora do embarque (o mesmo conjunto que a simulação recebe)
    lv = df[(df["kind"] == "leave") & (df["request_datetime"] >= t0) & (df["request_datetime"] < t1)]
    out["enter_by_hour"] = {h: int((ent["dropoff_datetime"].dt.hour == h).sum()) for h in hours}
    out["leave_pickups_by_hour"] = {h: int((lv["pickup_datetime"].dt.hour == h).sum()) for h in hours}
    return out
