"""English labels for the internal (Portuguese) identifiers, in one place (PLANO §19).

The engine, scenarios and result files keep their original names; everything a viewer reads goes through here.
"""

from __future__ import annotations

import re

BEHAVIORS = {
    "parado": "Stay put",
    "segue_demanda": "Follow demand",
    "segue_oportunidade": "Follow opportunity",
    "plataforma_v2": "Platform v2",  # model forecast + incoming cars + wait-based targets + 15-min travel cap
    "plataforma": "Platform",
}

SUFFIXES = {
    "memoria": "raw memory",
    "historico": "history forecast",
    "modelo": "model forecast",
    "uniforme": "uniform control",
    "embaralhado": "shuffled control",
    "recente": "recency forecast",
    "recusa": "drivers reject far pickups",
    "B": "+ counts incoming cars",
    "BC": "+ incoming cars + wait-based targets",
}

BEHAVIOR_NOTES = {
    "parado": "Drivers wait where they dropped off the last passenger.",
    "segue_demanda": "Drivers move to the zone with the most recent requests (they do not see other drivers).",
    "segue_oportunidade": "Drivers pick a zone by expected earnings: demand per free car, with a logit choice.",
    "plataforma": "A central platform repositions free cars by solving a transport problem every round.",
}

SCENARIOS = {
    "base": (
        "Base grid",
        "Synthetic 10 × 10 km city (21 × 21 grid, 500 m blocks), 120 requests/h with a peak in the third hour, demand concentrated downtown.",
    ),
    "centro_movel": (
        "Moving center",
        "Base grid, but the demand center walks from one corner to the other: tests forecasts that rely on history.",
    ),
    "demanda_baixa": (
        "Low demand",
        "Base grid with half the requests (60/h): small fleets, where one car is a larger share.",
    ),
    "despacho_lote": (
        "Batch dispatch",
        "Base grid, with requests assigned in batches every minute by the Hungarian algorithm.",
    ),
    "estacionario": (
        "Stationary",
        "Constant demand, no peak: used for the Little's law check and MSER-5 warm-up detection.",
    ),
    "cachoeirinha": (
        "Cachoeirinha, BR",
        "Real OpenStreetMap network of Cachoeirinha (RS, Brazil): 2,065 intersections, 688 km of streets, 53 requests/h.",
    ),
    "londres_westminster": (
        "Westminster, London",
        "Real OpenStreetMap network of the City of Westminster: 2,041 intersections, 514 km of streets, 120 requests/h (example demand, not calibrated).",
    ),
}

SUITES = {
    "": ("Fleet sizing", "Minimum fleet N* for the service target, drivers standing still."),
    "agentes": ("Driver behavior", "N* for each driver behavior, same demand and seeds."),
    "variantes_plataforma": (
        "Platform variants",
        "Ladder of platform components (forecast, incoming cars, target exponent, travel cap).",
    ),
    "ab_plataforma": (
        "A/B · smarter platform",
        "Paired A/B of the platform v2 and of demand forecasts, with shuffled and uniform controls.",
    ),
    "ab_recente_recusa": (
        "A/B · recency & refusals",
        "Paired A/B of the recency forecast and of drivers refusing far pickups.",
    ),
}

RESULTS = {
    "passa": "pass",
    "não passa": "fail",
    "nao passa": "fail",
    "empate": "tie",
    "nao_pior": "non-inferior",
}

DIRECTIONS = {
    "menor": "B needs fewer cars than A",
    "maior": "B needs more cars than A",
    "nao_pior": "B needs no more cars than A",
}

GATES = {
    "Q1": "Does the platform v2 beat the first platform (E15)?",
    "Q2m": "Does the demand forecast pay off for drivers?",
    "Q2m-u": "… and does it beat the uniform control?",
    "Q2m-e": "… and does it beat the shuffled control?",
    "Q2p": "Does the demand forecast pay off for the platform?",
    "Q2p-u": "… and does it beat the uniform control?",
    "Q2p-e": "… and does it beat the shuffled control?",
    "Q3": "Does central coordination pay off (history forecast)?",
    "Q3o": "Does central coordination pay off (model forecast)?",
    "Q3r": "Does coordination pay off with the recency forecast?",
    "Q3d": "Does coordination pay off when drivers refuse far pickups?",
    "E1": "Does the recency forecast fix the moving center? (drivers)",
    "E1p": "… and for the platform?",
    "E2": "Is the recency forecast no worse? (drivers)",
    "E2p": "… and for the platform?",
    "E3": "Does the recency forecast beat raw memory?",
    "D2a": "Do refusals of far pickups cost cars? (drivers)",
    "D2p": "… and with the platform?",
}

PHRASES = {
    "manada contra equilíbrio": "Herding vs equilibrium",
    "motoristas sozinhos contra a plataforma": "Drivers alone vs the platform",
    "frota pequena contra N*": "Small fleet vs N*",
    "N*−1 contra N*": "N*−1 vs N*",
}

UNITS = {"motoristas ativos na janela": "active drivers in the measurement window"}


def variant(name: str) -> str:
    """'segue_oportunidade_historico_recusa' -> 'Follow opportunity · history forecast · drivers reject far pickups'."""
    for key, label in BEHAVIORS.items():
        if name == key or name.startswith(key + "_"):
            rest = [p for p in name[len(key) :].split("_") if p]
            return " · ".join([label, *(SUFFIXES.get(p, p) for p in rest)])
    return name


def scenario(name: str) -> str:
    return SCENARIOS.get(name, (name.replace("_", " ").capitalize(), ""))[0]


def result(text: str) -> str:
    return RESULTS.get(text, text)


def _piece(p: str) -> str:
    p = p.strip()
    if p in PHRASES:
        return PHRASES[p]
    if p in SCENARIOS:
        return scenario(p)
    m = re.fullmatch(r"réplica (\d+)", p)
    if m:
        return f"seed {m.group(1)}"
    if " contra " in p:
        a, b = p.split(" contra ", 1)
        return f"{_piece(a)} vs {_piece(b)}"
    if re.fullmatch(r"[a-z0-9_]+", p):
        return variant(p)
    return p


def title(text: str) -> str:
    """Translates the ' · '-separated titles and labels written by the replay and compare commands."""
    return " · ".join(_piece(p) for p in text.split("·"))


_ROAD = re.compile(
    r"rede real de (?P<place>.+) \(versão (?P<v>\w+), (?P<n>\d+) cruzamentos, (?P<km>\d+) km de ruas, "
    r"velocidade do OSM × (?P<f>[\d.]+)\)"
)
_GRID = re.compile(
    r"grade sintética (?P<s>\d+) × \d+ nós, quadra de (?P<c>[\d.]+) km \((?P<side>\d+) km de lado\), "
    r"(?P<v>[\d.]+) km/h sem congestionamento"
)


def network(text: str) -> str:
    m = _ROAD.fullmatch(text)
    if m:
        return (
            f"Real street network of {m['place']} (version {m['v']}, {int(m['n']):,} intersections, "
            f"{int(m['km']):,} km of streets, OSM speed × {m['f']})"
        )
    m = _GRID.fullmatch(text)
    if m:
        return f"Synthetic {m['s']} × {m['s']} grid, {m['c']} km blocks ({m['side']} km across), {m['v']} km/h free flow"
    return text


def attribution(text: str) -> str:
    return (
        "© OpenStreetMap contributors, ODbL (openstreetmap.org/copyright)"
        if "OpenStreetMap" in text
        else text
    )


def replay_data(data: dict) -> dict:
    """English titles, labels and network text for a replay payload (``analysis.replay.replay_data``)."""
    data = dict(data)
    data["title"] = title(data.get("title", ""))
    if "network_desc" in data:
        data["network_desc"] = network(data["network_desc"])
        data["attribution"] = attribution(data.get("attribution", ""))
    runs = []
    for run in data["runs"]:
        run = dict(run)
        run["label"] = title(run["label"])
        if run.get("agents"):
            run["agents"] = {**run["agents"], "behavior_label": variant(run["agents"]["behavior"])}
        runs.append(run)
    data["runs"] = runs
    return data
