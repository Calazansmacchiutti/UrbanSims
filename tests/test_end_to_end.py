"""Ponta a ponta: cenário pequeno, do YAML ao relatório com gráficos e replays."""

import json

from urbansim.cli import main


def test_size_writes_full_report(tmp_path):
    scenario = tmp_path / "mini.yaml"
    scenario.write_text(
        "name: mini\n"
        "horizon_min: 120\n"
        "network: {size: 11, cell_km: 0.5, speed_kmh: 25}\n"
        "demand: {per_hour: 60, profile: [0.6, 1.4], patience_min: 10}\n"
        "measurement: {window: {start: '01:00', end: '02:00'}, warmup: {method: fixed, min: 60}}\n",
        encoding="utf-8",
    )
    main(["size", str(scenario), "--profile", "ride_hailing", "--out", str(tmp_path)])
    out = tmp_path / "mini_ride_hailing"
    for name in ("relatorio.md", "p90.svg", "abandono.svg", "replay_limiar.html", "resultado.json"):
        assert (out / name).exists(), name
    res = json.loads((out / "resultado.json").read_text(encoding="utf-8"))
    assert res["ci"][0] <= res["n_star"] <= res["ci"][1]
    assert res["realized_bound_max"] <= res["n_star"]
    md = (out / "relatorio.md").read_text(encoding="utf-8")
    assert rf"N\* = {res['n_star']}" in md and "Premissas" in md


def test_run_and_verify_commands_execute(capsys, tmp_path):
    main(["run", "scenarios/base.yaml", "--vehicles", "20", "--save", "--out", str(tmp_path)])
    assert any(tmp_path.glob("*.log.json"))
    main(["replay", "scenarios/base.yaml", "--vehicles", "20", "--compare", "30", "--out", str(tmp_path)])
    assert any(tmp_path.glob("*replay*.html"))
    printed = capsys.readouterr().out
    assert "janela de medição" in printed and "replay salvo" in printed


def test_compare_writes_report_with_price_of_anarchy(tmp_path):
    scenario = tmp_path / "mini.yaml"
    scenario.write_text(
        "name: mini\n"
        "horizon_min: 120\n"
        "network: {size: 11, cell_km: 0.5, speed_kmh: 25}\n"
        "demand: {per_hour: 60, profile: [0.6, 1.4], patience_min: 10}\n"
        "drivers: {zone_km: 1.5}\n"
        "measurement: {window: {start: '01:00', end: '02:00'}, warmup: {method: fixed, min: 60}}\n",
        encoding="utf-8",
    )
    main(["compare", str(scenario), "--behaviors", "segue_oportunidade,plataforma", "--out", str(tmp_path)])
    out = tmp_path / "mini_ride_hailing_agentes"
    res = json.loads((out / "resultado.json").read_text(encoding="utf-8"))
    assert set(res) == {"segue_oportunidade", "plataforma"}
    for r in res.values():
        assert r["ci"][0] <= r["n_star"] <= r["ci"][1] and r["realized_bound_max"] <= r["n_star"]
    md = (out / "relatorio.md").read_text(encoding="utf-8")
    assert "Preço da anarquia" in md and "segue_oportunidade" in md
    assert (out / "replay_oportunidade_x_plataforma.html").exists()


def test_replay_compare_behavior(capsys, tmp_path):
    main(
        [
            "replay",
            "scenarios/base.yaml",
            "--vehicles",
            "30",
            "--behavior",
            "segue_demanda",
            "--compare-behavior",
            "segue_oportunidade",
            "--profile",
            "ride_hailing",
            "--out",
            str(tmp_path),
        ]
    )
    html = next(tmp_path.glob("*segue_demanda30_segue_oportunidade30*.html")).read_text(encoding="utf-8")
    assert '"behavior":"segue_oportunidade"' in html
