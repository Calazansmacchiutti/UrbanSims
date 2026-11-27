"""Builds the project dashboard (PLANO §19): one static site with a tab per kind of result.

Every number comes from a result file already in the repo:
- ``docs/resultados/*/resultado.json``: N*, CI, curves;
- ``pareado.json``: A/B gates;
- ``verificacao/resultado.json``: theory checks;
- ``nyc_validacao`` and ``tlc_dispersao.json``: real data;
- ``networks/``: versioned street networks;
- ``replay_*.html``: replays, re-rendered in the new theme.

The site opens offline as plain files and can be served by GitHub Pages as is.
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path

import numpy as np
import yaml

from urbansim.site import terms

ASSETS = ("theme.css", "charts.js", "app.js")
MARK = "const DATA = "


def _profiles() -> dict:
    from urbansim.sizing.profiles import PROFILES

    return {k: p.sla.as_viewer_dict() for k, p in PROFILES.items()}


def _split(dirname: str, profiles) -> tuple[str, str, str] | None:
    """'centro_movel_ride_hailing_ab_plataforma' -> ('centro_movel', 'ride_hailing', 'ab_plataforma')."""
    for prof in sorted(profiles, key=len, reverse=True):
        key = f"_{prof}"
        if key in dirname:
            scen, rest = dirname.split(key, 1)
            return scen, prof, rest.lstrip("_")
    return None


def _curve(curve: list[dict]) -> list[dict]:
    out = []
    for p in curve:
        out.append(
            {
                "n": p["n"],
                "p90": p.get("p90_wait_min"),
                "p90_hw": p.get("p90_hw"),
                "ab": p.get("abandon_rate"),
                "ab_hw": p.get("abandon_hw"),
                "util": p.get("utilization"),
            }
        )
    return out


def _sizing_entry(scen, prof, suite, name, r) -> dict:
    return {
        "scenario": scen,
        "profile": prof,
        "suite": suite,
        "variant": name,
        "label": terms.variant(name),
        "n_star": r["n_star"],
        "ci": r.get("ci"),
        "replicas": r.get("replicas"),
        "converged": r.get("converged"),
        "floor": r.get("reference_floor"),
        "window": r.get("window"),
        "load": r.get("load"),
        "n_runs": r.get("n_runs"),
        "unit": terms.UNITS.get(r.get("unit", ""), r.get("unit", "")),
        "curve": _curve(r.get("curve", [])),
    }


def collect_sizing(results: Path, profiles) -> tuple[list[dict], list[dict]]:
    sizing, ab = [], []
    for d in sorted(p for p in results.iterdir() if p.is_dir()):
        parts = _split(d.name, profiles)
        if parts is None:
            continue
        scen, prof, suite = parts
        res = d / "resultado.json"
        if res.exists():
            r = json.loads(res.read_text(encoding="utf-8"))
            if "n_star" in r:
                sizing.append(_sizing_entry(scen, prof, suite, "parado", r))
            else:
                for name, v in r.items():
                    if isinstance(v, dict) and "n_star" in v:
                        sizing.append(_sizing_entry(scen, prof, suite, name, v))
        par = d / "pareado.json"
        if par.exists():
            p = json.loads(par.read_text(encoding="utf-8"))
            gates = []
            for g in p["gates"]:
                dl = g["delta"]
                gates.append(
                    {
                        "id": g["id"],
                        "question": terms.GATES.get(g["id"], g["question"]),
                        "a": g["a"],
                        "b": g["b"],
                        "a_label": terms.variant(g["a"]),
                        "b_label": terms.variant(g["b"]),
                        "direction": g["direction"],
                        "direction_label": terms.DIRECTIONS.get(g["direction"], g["direction"]),
                        "veto_of": g.get("veto_of"),
                        "rel": dl["rel"],
                        "abs": dl["abs"],
                        "n_a": dl["n_a"],
                        "n_b": dl["n_b"],
                        "seeds": dl["seeds"],
                        "edge_share": dl.get("edge_share", 0.0),
                        "result": terms.result(g["resultado"]),
                    }
                )
            ab.append({"scenario": scen, "profile": prof, "suite": suite, "gates": gates})
    return sizing, ab


def _scenario_places(scenarios: Path) -> dict[str, str]:
    out = {}
    for f in scenarios.glob("*.yaml"):
        try:
            y = yaml.safe_load(f.read_text(encoding="utf-8"))
        except yaml.YAMLError:
            continue
        net = (y or {}).get("network") or {}
        if isinstance(y, dict) and net.get("kind") == "osm":
            out[net["place"]] = y.get("name", f.stem)
    return out


def collect_cities(networks: Path, scenarios: Path) -> list[dict]:
    idx = networks / "index.json"
    if not idx.exists():
        return []
    index = json.loads(idx.read_text(encoding="utf-8"))
    places = _scenario_places(scenarios)
    cities = []
    for slug, versions in index.items():
        v = sorted(versions, key=lambda r: r["created_at"])[-1]
        folder = networks / slug / v["id"]
        z = np.load(folder / "rede.npz")
        x, y = z["node_x_km"], z["node_y_km"]
        x, y = x - x.min(), y - y.min()
        seen, seg = set(), []
        for a, b in zip(z["edge_u"].tolist(), z["edge_v"].tolist(), strict=True):
            if (b, a) in seen or (a, b) in seen:
                continue
            seen.add((a, b))
            seg += [
                round(float(x[a]), 3),
                round(float(y[a]), 3),
                round(float(x[b]), 3),
                round(float(y[b]), 3),
            ]
        man = json.loads((folder / "manifesto.json").read_text(encoding="utf-8"))
        speeds = z["edge_speed_kmh"]
        cities.append(
            {
                "slug": slug,
                "name": man.get("osm_display_name") or v.get("query", slug),
                "query": v.get("query"),
                "version": v["id"],
                "created": v["created_at"],
                "nodes": v["n_nodes"],
                "edges": v["n_edges"],
                "km": v["km_total"],
                "speed_median": float(np.median(speeds)),
                "extent": [round(float(x.max()), 3), round(float(y.max()), 3)],
                "segments": seg,
                "scenario": places.get(slug),
            }
        )
    return cities


def replay_payload(html: str) -> dict | None:
    i = html.find(MARK)
    if i < 0:
        return None
    j = html.find(";\n", i)
    return json.loads(html[i + len(MARK) : j])


def collect_replays(results: Path, out: Path, profiles) -> list[dict]:
    from urbansim.analysis.replay import replay_html

    rows = []
    dest = out / "replays"
    dest.mkdir(parents=True, exist_ok=True)
    for f in sorted(results.glob("*/replay*.html")):
        data = replay_payload(f.read_text(encoding="utf-8"))
        if data is None:
            continue
        data = terms.replay_data(data)
        parts = _split(f.parent.name, profiles) or (f.parent.name, "", "")
        name = f"{f.parent.name}__{f.stem}.html"
        (dest / name).write_text(replay_html(data), encoding="utf-8")
        runs = data["runs"]
        rows.append(
            {
                "file": f"replays/{name}",
                "title": data["title"],
                "scenario": parts[0],
                "suite": parts[2],
                "road": bool(data.get("streets")),
                "sides": [r["label"] for r in runs],
                "n": [r["n_vehicles"] for r in runs],
                "kb": round((dest / name).stat().st_size / 1024),
            }
        )
    return rows


LEVELS = (("0", "Affine"), ("1", "km by road class"), ("2", "+ crossings & turns"), ("6", "+ signals (OSM tag)"),
          ("7", "+ signals (classifier)"))
PERIODS = {"madrugada": "Night 0–6", "manha": "Morning 6–10", "meio_dia": "Midday 10–16", "tarde": "Evening 16–20",
           "noite": "Late 20–24"}
PARAMS = {"v_expressa_kmh": "expressway km/h", "v_arterial_kmh": "arterial km/h", "v_coletora_kmh": "collector km/h",
          "v_local_kmh": "local km/h", "semaforo_s": "signal s", "cruz_igual_s": "uncontrolled crossing s",
          "conv_cruzando_s": "crossing turn s", "fixo_min": "fixed min"}


def _err(e: dict) -> dict:
    t = e["tmean"]
    return {"err": t["median_abs_rel_err"], "short": t["short_bias"]}


def collect_friction(e44: Path) -> dict | None:
    """E44: compact summary of the three models learned in New York (PLANO §21)."""
    a, tr = _load(e44 / "atrito.json"), _load(e44 / "atrito_transferencia.json")
    sig, emb = _load(e44 / "semaforo.json"), _load(e44 / "embarque.json")
    if a is None:
        return None
    man = []
    for k, label in PERIODS.items():
        r = a["periods"][k]
        lv = {code: _err(r["levels"][code]["test"]) for code, _ in LEVELS if code in r["levels"]}
        rd = r["levels"]["6"]["readable"]
        man.append({"period": label, "single": _err(r["control_single_factor"]["test"]), "levels": lv,
                    "params": {PARAMS[p]: rd[p] for p in PARAMS if p in rd},
                    "plausible": r["levels"]["6"]["plausibility"]["all_ok"]})
    out = {"levels": [list(x) for x in LEVELS], "manhattan": man,
           "overall": {k: v["tmean"] for k, v in a["overall_test"].items() if isinstance(v, dict)},
           "level5": {"test": a["level5"]["test"]["tmean"], "base": a["level5"]["base_level"]}}
    if tr:
        out["transfer"] = {
            city: [{"period": PERIODS[k], "single": _err(r["control_single_factor"]["test"]),
                    "levels": {c: _err(r["levels"][c]["test"]) for c, _ in LEVELS if c in r["levels"]}}
                   for k, r in d.items()]
            for city, d in tr["destinations"].items() if isinstance(d, dict)}
    if sig:
        v = sig["variants"]["com_poi"]
        out["signals"] = {"manhattan_cv": v["manhattan_cv"], "manhattan_rule": v["manhattan_rule"],
                          "cities": {c: {k: r[k] for k in ("vs_osm_tag", "rule_vs_osm_tag", "predicted_signalized",
                                                            "tagged_signalized", "intersections")}
                                     for c, r in v["cities"].items() if isinstance(r, dict)},
                          "chicago_official": v.get("chicago_official_check", {}).get("official_range")}
    if emb:
        out["boarding"] = {"companies": emb["companies"], "n": emb["clean"]["n"],
                           "manhattan": emb["manhattan_test_days"], "brooklyn": emb["T4_brooklyn"]}
    return out


def _git_commit(root: Path) -> str | None:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def build_site(root: Path | str = ".", out: Path | str = "site", with_replays: bool = True) -> Path:
    root, out = Path(root), Path(out)
    results = root / "docs" / "resultados"
    profiles = _profiles()
    out.mkdir(parents=True, exist_ok=True)
    assets = out / "assets"
    assets.mkdir(exist_ok=True)
    pkg = resources.files("urbansim.site")
    for name in ASSETS:
        (assets / name).write_text(pkg.joinpath("assets", name).read_text(encoding="utf-8"), encoding="utf-8")

    sizing, ab = collect_sizing(results, profiles)
    data = {
        "meta": {
            "title": "UrbanSim",
            "tagline": "Fleet sizing for on-demand mobility · discrete-event simulation",
            "generated": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
            "commit": _git_commit(root),
            "author": "Calazans Macchiutti",
            "home": "https://calazansmacchiutti.github.io/",
        },
        "sla": profiles,
        "scenarios": {k: {"label": v[0], "desc": v[1]} for k, v in terms.SCENARIOS.items()},
        "suites": {k: {"label": v[0], "desc": v[1]} for k, v in terms.SUITES.items()},
        "behaviors": {k: {"label": terms.BEHAVIORS[k], "note": v} for k, v in terms.BEHAVIOR_NOTES.items()},
        "sizing": sizing,
        "ab": ab,
        "verification": _load(results / "verificacao" / "resultado.json"),
        "nyc": _load(results / "nyc_validacao" / "resultado.json"),
        "tlc": _load(results / "tlc_dispersao.json"),
        "friction": collect_friction(results / "e44"),
        "cities": collect_cities(root / "networks", root / "scenarios"),
        "replays": collect_replays(results, out, profiles) if with_replays else [],
    }
    (out / "data.js").write_text(
        "window.URBANSIM = " + json.dumps(data, separators=(",", ":"), ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    (out / "index.html").write_text(pkg.joinpath("index.html").read_text(encoding="utf-8"), encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    return out / "index.html"
