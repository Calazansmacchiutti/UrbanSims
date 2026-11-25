"""E20: IC pareado da diferença de N* (PLANO §10.2), com controle negativo (braços despareados)."""

import numpy as np
import pytest

from urbansim.sizing.paired import Gate, PairedDelta, SeedGrid, gate_outcome, nstar_per_row, paired_delta
from urbansim.sizing.profiles import SLA

SLA7 = SLA(p90_wait_max_min=7.0, abandon_max=0.05)


def _grid(n_star_mean: float, seed_effect: np.ndarray, noise: float = 0.05, rng_seed: int = 0) -> SeedGrid:
    """p90 cai 0,5 min por carro; cada semente desloca a curva (efeito comum aos braços)."""
    rng = np.random.default_rng(rng_seed)
    sizes = list(range(int(n_star_mean) - 8, int(n_star_mean) + 9))
    p90 = [
        [
            7.0 - 0.5 * (n - n_star_mean) + seed_effect[s] + rng.normal(0, noise)
            for s in range(len(seed_effect))
        ]
        for n in sizes
    ]
    zeros = [[0.0] * len(seed_effect) for _ in sizes]
    return SeedGrid(
        sizes,
        list(range(len(seed_effect))),
        {"p90_wait_min": p90, "abandon_rate": zeros, "utilization": zeros},
    )


EFFECT = np.random.default_rng(7).normal(0, 2.0, 40)  # variação grande entre sementes


def test_variant_against_itself_is_exactly_zero():
    g = _grid(75, EFFECT)
    d = paired_delta("x", g, "x", g, SLA7)
    assert d.rel == (0.0, 0.0, 0.0) and d.abs == (0.0, 0.0, 0.0)
    assert gate_outcome(d, "menor") == "empate"


def test_pairing_narrows_the_interval():
    a, b = _grid(77, EFFECT, rng_seed=1), _grid(75, EFFECT, rng_seed=2)
    paired = paired_delta("a", a, "b", b, SLA7)
    unpaired = paired_delta("a", a, "b", b, SLA7, paired=False)  # controle negativo
    width = lambda d: d.abs[2] - d.abs[1]  # noqa: E731
    assert paired.abs[0] == pytest.approx(-2, abs=1)
    assert width(paired) < 0.5 * width(unpaired)
    assert gate_outcome(paired, "menor") == "passa"
    assert gate_outcome(unpaired, "menor") != "passa"


def test_nstar_per_row_matches_first_size_meeting_the_target():
    g = _grid(75, np.zeros(10), noise=0.0)
    (n,), edge = nstar_per_row(g, SLA7, np.arange(10)[None, :])
    assert n == 75 and edge == 0


def test_edge_is_reported():
    g = _grid(75, np.zeros(10), noise=0.0)
    tight = SeedGrid(g.sizes[:3], g.seeds, {k: v[:3] for k, v in g.kpis.items()})  # nunca chega à meta
    d = paired_delta("a", tight, "b", tight, SLA7, bootstrap=50)
    assert d.edge_share == 1.0 and d.warnings


@pytest.mark.parametrize(
    "rel, direction, expected",
    [
        ((-0.03, -0.05, -0.015), "menor", "passa"),
        ((-0.01, -0.02, 0.0), "menor", "não passa"),
        ((0.0, -0.008, 0.009), "menor", "empate"),
        ((0.0, -0.008, 0.009), "maior", "empate"),
        ((0.03, 0.015, 0.05), "maior", "passa"),
        ((0.03, 0.015, 0.05), "menor", "não passa"),
    ],
)
def test_gate_outcome(rel, direction, expected):
    d = PairedDelta("a", "b", 75, 75, 40, rel, (0, 0, 0), 0.0)
    assert gate_outcome(d, direction) == expected


def test_gate_defaults():
    assert Gate("Q1", "?", "a", "b").direction == "menor"


def test_load_variants_reads_and_validates_gates(tmp_path):
    from urbansim.sizing.compare import load_variants

    f = tmp_path / "v.yaml"
    f.write_text(
        "reference: b\nvariants: {a: {behavior: plataforma}, b: {behavior: plataforma, demand_view: modelo}}\n"
        "gates:\n"
        "  - {id: Q1, pergunta: 'b ganha?', a: a, b: b}\n"
        "  - {id: Q1c, pergunta: controle, a: b, b: a, sentido: maior, veto_de: Q1}\n",
        encoding="utf-8",
    )
    vs = load_variants(f)
    assert [g.id for g in vs.gates] == ["Q1", "Q1c"]
    assert vs.gates[1].direction == "maior" and vs.gates[1].veto_of == "Q1"
    f.write_text(
        "variants: {plataforma: {}}\ngates: [{id: X, pergunta: '?', a: plataforma, b: z}]\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="variantes"):
        load_variants(f)


def test_compare_reports_ab_gates(tmp_path):
    import json

    from urbansim.cli import main

    scenario = tmp_path / "mini.yaml"
    scenario.write_text(
        "name: mini\nhorizon_min: 120\nnetwork: {size: 11, cell_km: 0.5, speed_kmh: 25}\n"
        "demand: {per_hour: 60, profile: [0.6, 1.4], patience_min: 10}\n"
        "measurement: {window: {start: '01:00', end: '02:00'}, warmup: {method: fixed, min: 60}}\n",
        encoding="utf-8",
    )
    variants = tmp_path / "ab.yaml"
    variants.write_text(
        "reference: v1\nvariants:\n  v1: {behavior: plataforma}\n  v1_de_novo: {behavior: plataforma}\n"
        "gates:\n  - {id: Q0, pergunta: a mesma variante, a: v1, b: v1_de_novo}\n",
        encoding="utf-8",
    )
    main(["compare", str(scenario), "--variants", str(variants), "--out", str(tmp_path)])
    out = tmp_path / "mini_ride_hailing_ab"
    md = (out / "relatorio.md").read_text(encoding="utf-8")
    assert "## Teste A/B" in md and "| Q0 |" in md and "**empate**" in md  # a mesma variante empata
    pareado = json.loads((out / "pareado.json").read_text(encoding="utf-8"))
    assert pareado["gates"][0]["delta"]["rel"] == [0.0, 0.0, 0.0]


def test_compare_several_designs_writes_summary(tmp_path):
    from urbansim.cli import main

    base = (
        "horizon_min: 120\nnetwork: {size: 11, cell_km: 0.5, speed_kmh: 25}\n"
        "demand: {per_hour: 60, profile: [0.6, 1.4], patience_min: 10}\n"
        "measurement: {window: {start: '01:00', end: '02:00'}, warmup: {method: fixed, min: 60}}\n"
    )
    a, b = tmp_path / "um.yaml", tmp_path / "dois.yaml"
    a.write_text("name: um\n" + base, encoding="utf-8")
    b.write_text("name: dois\n" + base.replace("per_hour: 60", "per_hour: 40"), encoding="utf-8")
    variants = tmp_path / "ab.yaml"
    variants.write_text(
        "reference: v1\nvariants:\n  v1: {behavior: plataforma}\n  v2: {behavior: plataforma, demand_view: historico}\n"
        "gates:\n  - {id: Q1, pergunta: v2 ganha, a: v1, b: v2}\n",
        encoding="utf-8",
    )
    main(["compare", str(a), str(b), "--variants", str(variants), "--out", str(tmp_path)])
    md = (tmp_path / "ab_ride_hailing_resumo" / "resumo.md").read_text(encoding="utf-8")
    assert "| Q1 |" in md and "`um`" in md and "`dois`" in md
    svg = (tmp_path / "ab_ride_hailing_resumo" / "floresta.svg").read_text(encoding="utf-8")
    assert svg.startswith("<svg") and svg.count("<circle") >= 2 + 2  # dois pontos e a legenda


def test_ab_summary_from_saved_reports_matches_live_summary(tmp_path):
    from urbansim.cli import main

    base = (
        "horizon_min: 120\nnetwork: {size: 11, cell_km: 0.5, speed_kmh: 25}\n"
        "demand: {per_hour: 60, profile: [0.6, 1.4], patience_min: 10}\n"
        "measurement: {window: {start: '01:00', end: '02:00'}, warmup: {method: fixed, min: 60}}\n"
    )
    a, b = tmp_path / "um.yaml", tmp_path / "dois.yaml"
    a.write_text("name: um\n" + base, encoding="utf-8")
    b.write_text("name: dois\n" + base.replace("per_hour: 60", "per_hour: 40"), encoding="utf-8")
    variants = tmp_path / "ab.yaml"
    variants.write_text(
        "reference: v1\nvariants:\n  v1: {behavior: plataforma}\n  v2: {behavior: plataforma, demand_view: historico}\n"
        "gates:\n  - {id: Q1, pergunta: v2 ganha, a: v1, b: v2}\n",
        encoding="utf-8",
    )
    main(["compare", str(a), str(b), "--variants", str(variants), "--out", str(tmp_path)])
    live = (tmp_path / "ab_ride_hailing_resumo" / "resumo.md").read_text(encoding="utf-8")
    main(
        [
            "ab-summary",
            str(tmp_path / "um_ride_hailing_ab"),
            str(tmp_path / "dois_ride_hailing_ab"),
            "--out",
            str(tmp_path / "relido"),
        ]
    )
    again = (tmp_path / "relido" / "resumo.md").read_text(encoding="utf-8")
    table = lambda md: md[md.index("## Gates") : md.index("## Relatórios")]  # noqa: E731
    assert table(again) == table(live)
    svg = lambda p: (p / "floresta.svg").read_text(encoding="utf-8")  # noqa: E731
    assert svg(tmp_path / "relido") == svg(tmp_path / "ab_ride_hailing_resumo")


@pytest.mark.parametrize(
    "rel, expected",
    [((-0.01, -0.03, 0.005), "passa"), ((0.0, -0.03, 0.02), "não passa"), ((0.0, 0.0, 0.01), "não passa")],
)
def test_non_inferiority_gate(rel, expected):
    d = PairedDelta("a", "b", 75, 75, 40, rel, (0, 0, 0), 0.0)
    assert gate_outcome(d, "nao_pior") == expected
