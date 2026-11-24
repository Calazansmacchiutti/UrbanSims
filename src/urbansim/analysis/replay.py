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

from urbansim.agents.zones import ZoneGrid
from urbansim.core.eventlog import EventLog, Leg
from urbansim.core.kpis import KPIs

SCHEMA = 2
STATES = ("idle", "to_pickup", "occupied", "repositioning")
FREE_STATES = ("idle", "repositioning")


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
    out_runs = []
    for run in runs:
        legs = [
            [
                leg.vehicle_id,
                STATES.index(leg.state),
                round(leg.t_start, 4),
                round(leg.t_end, 4),
                [c for node in leg.route for c in node],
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
            reqs.append([round(r.t_request, 4), r.origin[0], r.origin[1], round(end, 4), outcome])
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
                "agents": _agents_block(run.log),
            }
        )
    return {
        "schema": SCHEMA,
        "title": title,
        "grid_size": cfg["grid_size"],
        "cell_km": cfg["cell_km"],
        "speed_kmh": cfg["speed_kmh"],
        "horizon": runs[0].log.horizon,
        "runs": out_runs,
        "curve": curve or [],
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


def export_replay(
    runs: list[ReplayRun], path: str | Path, title: str, curve: list[dict] | None = None
) -> Path:
    template = (
        resources.files("urbansim.analysis").joinpath("replay_template.html").read_text(encoding="utf-8")
    )
    data = json.dumps(replay_data(runs, title, curve), separators=(",", ":"))
    html = template.replace("/*__DATA__*/null", data.replace("</", "<\\/"))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path
