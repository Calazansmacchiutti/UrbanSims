"""E41: English labels and the dashboard build (PLANO §19)."""

import json

from urbansim.site import terms
from urbansim.site.build import build_site, replay_payload


def test_variant_labels():
    assert terms.variant("parado") == "Stay put"
    assert terms.variant("plataforma_v2_historico") == "Platform v2 · history forecast"
    assert terms.variant("segue_oportunidade_historico_recusa") == (
        "Follow opportunity · history forecast · drivers reject far pickups"
    )


def test_titles_and_network_text():
    assert terms.title("base · manada contra equilíbrio · N = 79 · réplica 0") == (
        "Base grid · Herding vs equilibrium · N = 79 · seed 0"
    )
    assert terms.title("parado · N = 90") == "Stay put · N = 90"
    assert terms.network(
        "rede real de Cachoeirinha (versão f0612278a808, 2065 cruzamentos, 688 km de ruas, velocidade do OSM × 1.0)"
    ).startswith("Real street network of Cachoeirinha (version f0612278a808, 2,065 intersections")
    assert terms.result("não passa") == "fail"


def test_build_site_reads_every_result(tmp_path):
    index = build_site(".", tmp_path / "site", with_replays=False)
    text = (tmp_path / "site" / "data.js").read_text(encoding="utf-8")
    data = json.loads(text[len("window.URBANSIM = ") : -2])
    assert index.exists() and (tmp_path / "site" / "assets" / "app.js").exists()
    base = next(r for r in data["sizing"] if r["scenario"] == "base" and r["suite"] == "")
    assert base["n_star"] == 113 and base["curve"]
    assert {a["suite"] for a in data["ab"]} == {"ab_plataforma", "ab_recente_recusa"}
    assert data["verification"]["V2"]["pass"] and data["nyc"]["validation"]["D"]["pass"]
    fr = data["friction"]
    assert fr["overall"]["6"]["median_abs_rel_err"] < fr["overall"]["0"]["median_abs_rel_err"]
    assert set(fr["transfer"]) == {"Brooklyn", "Queens"} and fr["signals"]["chicago_official"]
    assert {c["slug"] for c in data["cities"]} >= {"cachoeirinha-rs", "london-westminster", "nyc-manhattan"}
    assert "não passa" not in text and "passa" not in json.dumps(
        [g["result"] for a in data["ab"] for g in a["gates"]]
    )


def test_replay_payload_roundtrip():
    from urbansim.analysis.replay import replay_html

    html = replay_html({"title": "x", "runs": [], "horizon": 1})
    assert replay_payload(html) == {"title": "x", "runs": [], "horizon": 1}
    assert "/*__THEME__*/" not in html and "--accent" in html
