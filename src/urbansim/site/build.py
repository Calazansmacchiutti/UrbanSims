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


LEVELS = (
    ("0", "Affine"),
    ("1", "km by road class"),
    ("2", "+ crossings & turns"),
    ("6", "+ signals (OSM tag)"),
    ("7", "+ signals (classifier)"),
)
PERIODS = {
    "madrugada": "Night 0–6",
    "manha": "Morning 6–10",
    "meio_dia": "Midday 10–16",
    "tarde": "Evening 16–20",
    "noite": "Late 20–24",
}
PARAMS = {
    "v_expressa_kmh": "expressway km/h",
    "v_arterial_kmh": "arterial km/h",
    "v_coletora_kmh": "collector km/h",
    "v_local_kmh": "local km/h",
    "semaforo_s": "signal s",
    "cruz_igual_s": "uncontrolled crossing s",
    "conv_cruzando_s": "crossing turn s",
    "fixo_min": "fixed min",
}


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
        man.append(
            {
                "period": label,
                "single": _err(r["control_single_factor"]["test"]),
                "levels": lv,
                "params": {PARAMS[p]: rd[p] for p in PARAMS if p in rd},
                "plausible": r["levels"]["6"]["plausibility"]["all_ok"],
            }
        )
    out = {
        "levels": [list(x) for x in LEVELS],
        "manhattan": man,
        "overall": {k: v["tmean"] for k, v in a["overall_test"].items() if isinstance(v, dict)},
        "level5": {"test": a["level5"]["test"]["tmean"], "base": a["level5"]["base_level"]},
    }
    if tr:
        out["transfer"] = {
            city: [
                {
                    "period": PERIODS[k],
                    "single": _err(r["control_single_factor"]["test"]),
                    "levels": {c: _err(r["levels"][c]["test"]) for c, _ in LEVELS if c in r["levels"]},
                }
                for k, r in d.items()
            ]
            for city, d in tr["destinations"].items()
            if isinstance(d, dict)
        }
    if sig:
        v = sig["variants"]["com_poi"]
        out["signals"] = {
            "manhattan_cv": v["manhattan_cv"],
            "manhattan_rule": v["manhattan_rule"],
            "cities": {
                c: {
                    k: r[k]
                    for k in (
                        "vs_osm_tag",
                        "rule_vs_osm_tag",
                        "predicted_signalized",
                        "tagged_signalized",
                        "intersections",
                    )
                }
                for c, r in v["cities"].items()
                if isinstance(r, dict)
            },
            "chicago_official": v.get("chicago_official_check", {}).get("official_range"),
        }
    if emb:
        out["boarding"] = {
            "companies": emb["companies"],
            "n": emb["clean"]["n"],
            "manhattan": emb["manhattan_test_days"],
            "brooklyn": emb["T4_brooklyn"],
        }
    return out


def _at_z(r: dict, key: str, scale: dict, z: float) -> float:
    """Value of a u0→u1 parameter at activity z, on that fold's own scale."""
    u = min(max((z - scale["lo"]) / (scale["hi"] - scale["lo"]), 0.0), 1.0)
    return r[f"{key}_u0"] + (r[f"{key}_u1"] - r[f"{key}_u0"]) * u


def collect_friction2(e44: Path) -> dict | None:
    """E44, round two (PLANO §22–§26): what was tried to make friction transfer, and what the engine gets."""
    dens, perf = _load(e44 / "densidade.json"), _load(e44 / "perfil.json")
    hier, frozen, fixo = (
        _load(e44 / "hier.json"),
        _load(e44 / "hier_congelado.json"),
        _load(e44 / "fixo.json"),
    )
    if dens is None or hier is None:
        return None
    models = {
        "controle2_fator_treino": "single factor",
        "3d": "activity model (3d)",
        "controle1_3f_conjunto": "pooled 3f",
        "teto_fator_destino": "ceiling: factor refit at destination",
    }
    transfer = {}
    for b in ("Brooklyn", "Queens", "Manhattan"):
        rows = dens["folds"][b]["periods"]
        transfer[b] = {
            "train": dens["folds"][b]["train"],
            "decides": dens["folds"][b]["decides"],
            "periods": [{"period": PERIODS[r["period"]], **{m: _err(r[m]) for m in models}} for r in rows],
        }
    bronx = hier["boroughs"]["Bronx"]
    out = {"models": models, "transfer": transfer, "bronx": [], "staten": []}
    for b, key in (("Bronx", "bronx"), ("Staten Island", "staten")):
        for r in hier["boroughs"][b]["periods"]:
            out[key].append(
                {
                    "period": PERIODS[r["period"]],
                    "cells": r["n_test_cells_20"],
                    "coverage": r["coverage80"],
                    "hier": _err(r["hier"]),
                    **{m: _err(r[m]) for m in models if m != "3d" and m in r},
                }
            )
    out["bronx_verdict"] = bronx["verdict"]
    if perf:
        z = 2.5
        out["folds_disagree"] = [
            {
                "fold": f"trained {' + '.join(dens['folds'][b]['train'])}",
                "points": [
                    {
                        "period": PERIODS[r["period"]],
                        "signal_s": _at_z(r["readable_opt"], "semaforo_s", dens["folds"][b]["scale"], z),
                        "fixed_min": _at_z(r["readable_opt"], "fixo_min", dens["folds"][b]["scale"], z),
                    }
                    for r in perf["folds"][b]["periods"]
                ],
            }
            for b in ("Brooklyn", "Manhattan", "Queens")
        ]
        out["ridge_cond"] = {
            b: [
                round(r["ridge"]["condition"], 1)
                for r in perf["folds"][b]["periods"]
                if "condition" in r.get("ridge", {})
            ]
            for b in perf["folds"]
        }
    if fixo and "verdict" in fixo:
        out["fixed_stage1"] = {
            b: [
                {
                    "period": PERIODS[r["period"]],
                    "a0": r["stage1"]["a0"],
                    "a1": r["stage1"]["a1"],
                    "err": r["3e"]["tmean"]["median_abs_rel_err"],
                    "err3d": r["3d"]["tmean"]["median_abs_rel_err"],
                }
                for r in f["periods"]
            ]
            for b, f in fixo["folds"].items()
        }
    if frozen:
        out["mu"] = [
            {
                "period": PERIODS[k],
                "lambda": v["lambda"],
                **{
                    p: v["mu_readable"][p]
                    for p in ("semaforo_s_u0", "semaforo_s_u1", "fixo_min_u0", "fixo_min_u1")
                },
            }
            for k, v in frozen["periods"].items()
        ]
    tb, t2b, t6 = (
        _load(e44 / "taxa_base.json"),
        _load(e44 / "escala_t2b.json"),
        _load(e44 / "overture_t6.json"),
    )
    if tb:
        out["base_rate"] = {
            c: {k: r[k] for k in ("true_rate", "uncorrected_mean_prob", "em_rate")}
            for c, r in tb["cities"].items()
        }
    if t2b:
        out["t2b"] = {b: {src: v["verdict"] for src, v in d.items()} for b, d in t2b["destinations"].items()}
    if t6:
        out["t6"] = {
            "nyc_corr": t6["nyc"]["zone_corr_pooled"],
            "cities": {c: r["k_over_k_ny"] for c, r in t6["cities"].items() if "k_over_k_ny" in r},
        }
    c5 = _load(e44 / "conjunto5.json")
    if c5:
        out["engine"] = {
            "boroughs": c5["boroughs"],
            "periods": [
                {
                    "period": PERIODS[k],
                    "params": v["readable"],
                    "plausible": v["plausibility"]["all_ok"],
                    "even_days": {b: _err(e["conjunto5"]) for b, e in v["even_days"].items()},
                }
                for k, v in c5["periods"].items()
            ],
        }
    return out


def _fix_name(s: str) -> str:
    # alguns nomes de ponte ficaram com o travessão perdido (U+FFFD) na leitura do OSM
    return s.replace("�", "–")


def collect_calibration(results: Path) -> dict | None:
    """E45–E46 (PLANO §27–§29): Manhattan with the learned friction, an open boundary and the saturation cliff."""
    e45, e46 = results / "e45", results / "e46"
    d2 = _load(e45 / "e45d2.json")
    if d2 is None:
        return None
    a, b, c, d0 = (_load(e45 / f) for f in ("e45a.json", "e45b.json", "e45c.json", "e45d0.json"))
    pts = lambda xs: [{"n": n, "w": w} for n, w in sorted(xs)]  # noqa: E731
    cliff = {
        "closed_16sep": pts(c["estimate"]["bisection"]) if c else [],
        "open_return": pts(d2["calibrate_return"]["bisection"]),
        "open_constant": pts(d2["calibrate_constant"]["bisection"]),
    }
    arm_b = _load(e46 / "e46_B.json")
    if arm_b:
        cliff["radius_B"] = [
            {"n": r["n"], "w": r["mean_wait_18_19"], "pickup": r["mean_pickup_min_18_19"]}
            for r in arm_b["cliff_seed0"]
        ]
    info = d2["build_info_cal_return"]
    bal = d0["balance"] if d0 else None
    return {
        "tests": {
            "e45a": {"pass": a["sim"]["pass"], "short_bias": a["sim"]["short_bias"]} if a else None,
            "e45b": {"local": b["local"]["pass"], "sim": b["sim"]["pass"]} if b else None,
            "e45c": c["check"] if c else None,
            "td": {p: d2[f"td_{p}"] for p in ("return", "constant")},
            "te": {p: d2[f"te_{p}"] for p in ("return", "constant")},
            "tc": d2["tc"],
        },
        "cliff": cliff,
        "target_09sep": d2["calibrate_return"]["target_mean_wait_18_19"],
        "boundary": {
            "gates": len(d0["gates"]["gates"]) if d0 else None,
            "rho": bal["rho_weekday_mean_day"] if bal else None,
            "deficit_per_weekday": bal["deficit_per_weekday"] if bal else None,
            "negative_days": sum(x.get("net", 0) < 0 for x in bal["by_day"]) if bal else None,
            "days": len(bal["by_day"]) if bal else None,
            "lag_by_borough": bal["by_borough"] if bal else None,
            "window": bal["window_16_20"] if bal else None,
            "requests": info["requests"],
            "exit_requests": info["exit_requests"],
            "births_occupied": info["births_occupied"],
            "births_empty": info["births_empty"],
            "gate_share": {_fix_name(k): v for k, v in info["gate_share_exits"].items()},
        },
        "arm_b": None
        if not arm_b
        else {
            "N0": arm_b["calibrate"]["N0"],
            "mae": arm_b["calibrate"]["top3_mae_3seeds"],
            "target_by_hour": arm_b["calibrate"]["target_wait_by_hour"],
            "by_hour_at_N0": next(
                (r["wait_by_hour"] for r in arm_b["cliff_seed0"] if r["n"] == arm_b["calibrate"]["N0"]), None
            ),
            "tf": arm_b.get("tf"),
            "tg": arm_b.get("tg"),
            "tc": arm_b.get("tc"),
        },
    }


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
        "friction2": collect_friction2(results / "e44"),
        "calibration": collect_calibration(results),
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
