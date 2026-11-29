"""Replay (M0.7): exporta EventLogs para um HTML autocontido que mostra a frota andando.

A posição de um veículo num instante t sai do trecho ativo: ele percorre a rota do trecho em
velocidade constante, a partir de t_start. ``position_at`` é a referência em Python da mesma
interpolação que o visualizador faz em JavaScript.

Esquema v2 (E12): com motoristas agentes, cada réplica traz também as decisões, a geometria das
zonas e a série de carros livres no centro e na periferia. Logs sem agentes continuam abrindo.

Ver docs/VISUALIZACAO.md §3 e §6.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

import numpy as np

from urbansim.agents.zones import ZoneGrid
from urbansim.core.eventlog import EventLog, Leg
from urbansim.core.kpis import KPIs

SCHEMA = 2
STATES = ("idle", "to_pickup", "occupied", "repositioning")
# Paradas (E45b): no visualizador, o carro parado com passageiro aparece como ocupado.
VIEW_STATE = {"boarding": "occupied", "alighting": "occupied", "accepting": "to_pickup"}
FREE_STATES = ("idle", "repositioning")

# Rede real (PLANO §14.3): coordenadas em unidades de ROAD_UNIT_KM, e cada trecho reamostrado a cada
# ROAD_DT_MIN minutos, para o visualizador interpolar como na grade (passos de tempo iguais).
ROAD_UNIT_KM = 0.1
ROAD_DT_MIN = 0.25


def _road(cfg: dict):
    if cfg.get("road_version") is None:
        return None
    from urbansim.world.network.road import load_road_network

    return load_road_network(cfg["road_place"], cfg["road_version"], cfg.get("road_speed_factor", 1.0),
                             cfg.get("road_friction"), cfg.get("road_friction_period"))


def _u(net, node) -> list[float]:
    x, y = net.xy[node] / ROAD_UNIT_KM
    return [round(float(x), 2), round(float(y), 2)]


def road_points(net, leg: Leg, dt: float = ROAD_DT_MIN) -> list[float]:
    """Posições do trecho a cada ``dt`` min (coordenadas em unidades), pelo tempo de cada passo da rota."""
    route = leg.route
    if len(route) == 1:
        return _u(net, route[0])
    cum = np.concatenate([[0.0], np.cumsum(net.step_times(route))])
    xy = np.array([net.xy[n] for n in route]) / ROAD_UNIT_KM
    dur = min(leg.t_end - leg.t_start, float(cum[-1]))
    ts = np.append(np.arange(0.0, dur, dt), dur)
    xs, ys = np.interp(ts, cum, xy[:, 0]), np.interp(ts, cum, xy[:, 1])
    return [round(float(c), 2) for pair in zip(xs, ys, strict=True) for c in pair]


def road_free_by_area(log: EventLog, t: float, net, zones, central: set[int]) -> tuple[int, int]:
    """Na rede real: livres no centro e na periferia, pela zona do nó em que o carro está em t."""
    center = periphery = 0
    for leg in log.legs:
        if leg.state not in FREE_STATES or not leg.t_start <= t < leg.t_end:
            continue
        node = leg.route[0]
        if len(leg.route) > 1:
            cum = np.cumsum(net.step_times(leg.route))
            node = (
                leg.route[int(np.searchsorted(cum, t - leg.t_start, side="right"))]
                if cum[-1] > t - leg.t_start
                else leg.route[-1]
            )
        if zones.zone_of(node) in central:
            center += 1
        else:
            periphery += 1
    return center, periphery


def central_zones(zones: ZoneGrid, size: int) -> list[int]:
    """Zonas do 'centro': centro a até size/5 nós (Chebyshev) do meio da grade. No cenário base, 3 × 3."""
    mid, r = (size - 1) / 2, size / 5
    return [z for z, (x, y) in enumerate(zones.centers) if max(abs(x - mid), abs(y - mid)) <= r]


def free_by_area(log: EventLog, t: float, zones: ZoneGrid, central: set[int]) -> tuple[int, int]:
    """Carros livres (parados ou reposicionando) no centro e na periferia no instante t.

    Referência em Python da conta que o visualizador faz em JavaScript. A zona é a do nó mais
    próximo da posição interpolada.
    """
    cfg = log.config
    center = periphery = 0
    for leg in log.legs:
        if leg.state not in FREE_STATES or not leg.t_start <= t < leg.t_end:
            continue
        x, y = position_at(leg, t, cfg["speed_kmh"], cfg["cell_km"])
        z = zones.zone_of((int(x + 0.5), int(y + 0.5)))
        if z in central:
            center += 1
        else:
            periphery += 1
    return center, periphery


def position_at(leg: Leg, t: float, speed_kmh: float, cell_km: float) -> tuple[float, float]:
    """Posição (x, y) em coordenadas da grade no instante t, com t_start ≤ t ≤ t_end."""
    if not leg.t_start - 1e-9 <= t <= leg.t_end + 1e-9:
        raise ValueError(f"t = {t} fora do trecho [{leg.t_start}, {leg.t_end}]")
    route = leg.route
    if len(route) == 1:
        return float(route[0][0]), float(route[0][1])
    steps = (t - leg.t_start) * speed_kmh / 60.0 / cell_km
    steps = max(0.0, min(steps, len(route) - 1))
    i = min(int(steps), len(route) - 2)
    f = steps - i
    (x0, y0), (x1, y1) = route[i], route[i + 1]
    return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f


@dataclass
class ReplayRun:
    label: str
    log: EventLog
    window: tuple[float, float]
    kpis: KPIs
    sla: dict[str, float] = field(default_factory=dict)  # p.ex. {"p90_wait_min": 7, "abandon_rate": 0.05}


def replay_data(runs: list[ReplayRun], title: str, curve: list[dict] | None = None) -> dict:
    """Estrutura compacta que o visualizador lê."""
    if not runs:
        raise ValueError("precisa de ao menos uma réplica")
    cfg = runs[0].log.config
    net = _road(cfg)
    out_runs = []
    for run in runs:
        if net is None:
            legs = [
                [
                    leg.vehicle_id,
                    STATES.index(VIEW_STATE.get(leg.state, leg.state)),
                    round(leg.t_start, 4),
                    round(leg.t_end, 4),
                    [c for node in leg.route for c in node],
                ]
                for leg in run.log.legs
            ]
        else:
            legs = [
                [
                    leg.vehicle_id,
                    STATES.index(VIEW_STATE.get(leg.state, leg.state)),
                    round(leg.t_start, 4),
                    round(leg.t_end, 4),
                    road_points(net, leg),
                    round(leg.km, 4),
                ]
                for leg in run.log.legs
            ]
        reqs = []
        for r in run.log.requests:
            if r.t_pickup is not None:
                end, outcome = r.t_pickup, "p"
            elif r.t_abandon is not None:
                end, outcome = r.t_abandon, "a"
            else:
                end, outcome = run.log.horizon, "w"
            ox, oy = (r.origin[0], r.origin[1]) if net is None else _u(net, r.origin)
            reqs.append([round(r.t_request, 4), ox, oy, round(end, 4), outcome])
        out_runs.append(
            {
                "label": run.label,
                "n_vehicles": run.log.n_vehicles,
                "policy": run.log.policy,
                "window": list(run.window),
                "kpis": run.kpis.as_dict(),
                "sla": run.sla,
                "legs": legs,
                "requests": reqs,
                "agents": _agents_block(run.log) if net is None else _road_agents_block(run.log, net),
            }
        )
    data = {
        "schema": SCHEMA,
        "title": title,
        "grid_size": cfg["grid_size"],
        "cell_km": cfg["cell_km"],
        "speed_kmh": cfg["speed_kmh"],
        "horizon": runs[0].log.horizon,
        "runs": out_runs,
        "curve": curve or [],
    }
    if net is not None:
        extent = net.xy.max(axis=0) / ROAD_UNIT_KM
        seen, streets = set(), []
        for a, b in net._edge:
            if (b, a) in seen:
                continue
            seen.add((a, b))
            streets += _u(net, a) + _u(net, b)
        data.update(
            {
                "grid_size": int(np.ceil(extent.max())) + 1,
                "extent": [round(float(extent[0]), 2), round(float(extent[1]), 2)],
                "cell_km": ROAD_UNIT_KM,
                "step_per_min": 1.0 / ROAD_DT_MIN,
                "streets": streets,
                "network_desc": net.describe(),
                "attribution": net.version.manifest.get("attribution", ""),
            }
        )
    return data


def _road_agents_block(log: EventLog, net) -> dict | None:
    """Como ``_agents_block``, na rede real. O mapa de calor usa quadrados completos de zone_km (índice x + lado·y)."""
    if log.agents is None:
        return None
    zone_km = log.agents["zone_km"]
    zones = net.zones(zone_km)
    cx, cy = net.center_km
    radius = np.sqrt(net.area_km2) / 5
    central = [
        z
        for z, c in enumerate(zones.centers)
        if max(abs(net.xy[c, 0] - cx), abs(net.xy[c, 1] - cy)) <= radius
    ]
    cset = set(central)
    k = zone_km / ROAD_UNIT_KM
    per_side = int(np.ceil((net.xy.max() + 1e-9) / zone_km))
    full = {z: int(cxi) + per_side * int(cyi) for z, (cxi, cyi) in enumerate(zones.cells)}
    series = [[t, *road_free_by_area(log, t, net, zones, cset)] for t in range(int(log.horizon))]
    mem = log.agents["memory_min"]
    decisions = [
        [
            round(d.t, 4),
            d.vehicle_id,
            1 if d.action == "goto" else 0,
            *(_u(net, d.target) if d.target is not None else (-1, -1)),
            d.zone_from,
            d.zone_to,
            round(d.demand_from * mem),
            round(d.demand_to * mem),
            -1 if d.supply_from is None else d.supply_from,
            -1 if d.supply_to is None else d.supply_to,
        ]
        for d in log.decisions or []
    ]
    return {
        "behavior": log.agents["behavior"],
        "memory_min": mem,
        "zone_k": k,
        "zones_per_side": per_side,
        "central": sorted({full[z] for z in central}),
        "free_series": series,
        "decisions": decisions,
    }


def _agents_block(log: EventLog) -> dict | None:
    """Decisões, zonas e série de livres centro × periferia. None para logs sem agentes."""
    if log.agents is None:
        return None
    cfg = log.config
    zones = ZoneGrid(cfg["grid_size"], cfg["cell_km"], log.agents["zone_km"])
    central = central_zones(zones, cfg["grid_size"])
    cset = set(central)
    series = [[t, *free_by_area(log, t, zones, cset)] for t in range(int(log.horizon))]
    mem = log.agents["memory_min"]
    decisions = [
        [
            round(d.t, 4),
            d.vehicle_id,
            1 if d.action == "goto" else 0,
            *(d.target if d.target is not None else (-1, -1)),
            d.zone_from,
            d.zone_to,
            round(d.demand_from * mem),  # pedidos vistos nos últimos memory_min
            round(d.demand_to * mem),
            -1 if d.supply_from is None else d.supply_from,
            -1 if d.supply_to is None else d.supply_to,
        ]
        for d in log.decisions or []
    ]
    return {
        "behavior": log.agents["behavior"],
        "memory_min": mem,
        "zone_k": zones.k,
        "zones_per_side": zones.per_side,
        "central": central,
        "free_series": series,  # [minuto, livres no centro, livres na periferia]
        "decisions": decisions,  # [t, veículo, 1=ir/0=ficar, alvo x, alvo y, zona de, zona para,
        #  pedidos vistos lá, pedidos vistos no destino, livres vistos lá, livres no destino (-1 = não vê)]
    }


def replay_html(data: dict) -> str:
    """The self-contained replay page for a payload, in the project theme (PLANO §19)."""
    template = (
        resources.files("urbansim.analysis").joinpath("replay_template.html").read_text(encoding="utf-8")
    )
    theme = resources.files("urbansim.site").joinpath("assets", "theme.css").read_text(encoding="utf-8")
    payload = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    return template.replace("/*__THEME__*/", theme).replace("/*__DATA__*/null", payload)


def export_replay(
    runs: list[ReplayRun], path: str | Path, title: str, curve: list[dict] | None = None
) -> Path:
    from urbansim.site import terms

    html = replay_html(terms.replay_data(replay_data(runs, title, curve)))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path
