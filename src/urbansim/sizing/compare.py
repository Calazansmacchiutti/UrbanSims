"""N* por comportamento dos motoristas e o preço da anarquia (E15, MULTIAGENTE.md §4).

Para cada comportamento, o mesmo FleetSizer (bisseção com sementes comuns, IC por bootstrap) roda
sobre uma cópia do cenário que só troca ``drivers.behavior``. As sementes são as mesmas em todos os
comportamentos: os mesmos pedidos chegam nas mesmas horas e lugares.

Preço da anarquia = N* do motorista autônomo / N* da plataforma coordenando. Acima de 1, a falta
de coordenação custa carros; perto de 1, os motoristas sozinhos já chegam onde a plataforma chegaria.

Variantes (E18, PLANO §8): em vez de só trocar o comportamento, cada variante é um nome e o que ela
muda em ``drivers:`` (por exemplo a previsão da demanda ou um componente da plataforma). Um arquivo
YAML lista as variantes, a referência do preço da anarquia, o mínimo de réplicas e os replays.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from datetime import date
from html import escape
from pathlib import Path

import yaml

from urbansim import tolerances as tol
from urbansim.analysis.replay import ReplayRun, export_replay
from urbansim.analysis.warmup import resolve_window
from urbansim.core.kpis import compute_kpis
from urbansim.sizing.bisection import FleetSizer, SizingResult
from urbansim.sizing.paired import Gate, PairedDelta, SeedGrid, gate_outcome, paired_delta, seed_grid

BEHAVIORS = ("parado", "segue_demanda", "segue_oportunidade", "plataforma")
COLORS = {
    "parado": "#8a8f98",
    "segue_demanda": "#e0561a",
    "segue_oportunidade": "#14a3a3",
    "plataforma": "#2f6fdf",
}
AUTONOMOUS = ("segue_demanda", "segue_oportunidade")
PALETTE = ("#7a4fc9", "#c9871f", "#2f9e57", "#c23f86", "#4f7a9e", "#9e4f4f", "#1d1f24")


def with_drivers(scenario, overrides: Mapping):
    """Cópia do cenário com ``drivers`` alterado; ``platform`` é mesclado campo a campo."""
    from urbansim.experiments.scenario import DriversSpec

    d = scenario.drivers.model_dump()
    for k, v in overrides.items():
        d[k] = {**d[k], **v} if k == "platform" else tuple(v) if isinstance(v, list) else v
    return scenario.model_copy(update={"drivers": DriversSpec(**d)})


def with_behavior(scenario, behavior: str):
    return with_drivers(scenario, {"behavior": behavior})


@dataclass(frozen=True)
class VariantSet:
    variants: dict[str, dict]  # nome -> o que muda em drivers:
    reference: str = "plataforma"  # denominador do preço da anarquia
    replicas_min: int | None = None
    replays: tuple[tuple[str, str], ...] = ()  # pares lado a lado, no N* da referência
    gates: tuple[Gate, ...] = ()  # perguntas A/B registradas antes de rodar (PLANO §10.5)

    @classmethod
    def from_behaviors(cls, behaviors) -> VariantSet:
        return cls({b: {"behavior": b} for b in behaviors})


def load_variants(path: str | Path) -> VariantSet:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    variants = {name: dict(ov or {}) for name, ov in data["variants"].items()}
    ref = data.get("reference", "plataforma")
    if ref not in variants:
        raise ValueError(f"a referência '{ref}' não está entre as variantes")
    replays = tuple(tuple(pair) for pair in data.get("replays", []))
    for pair in replays:
        if len(pair) != 2 or any(v not in variants for v in pair):
            raise ValueError(f"replay inválido {pair}: cada replay é um par de variantes conhecidas")
    gates = []
    for g in data.get("gates", []):
        gate = Gate(g["id"], g["pergunta"], g["a"], g["b"], g.get("sentido", "menor"), g.get("veto_de"))
        if gate.a not in variants or gate.b not in variants:
            raise ValueError(f"gate {gate.id}: '{gate.a}' e '{gate.b}' precisam ser variantes")
        if gate.direction not in ("menor", "maior", "nao_pior"):
            raise ValueError(f"gate {gate.id}: sentido '{gate.direction}' (use menor, maior ou nao_pior)")
        gates.append(gate)
    ids = {g.id for g in gates}
    for g in gates:
        if g.veto_of is not None and g.veto_of not in ids:
            raise ValueError(f"gate {g.id}: veto_de '{g.veto_of}' não é um gate")
    return VariantSet(variants, ref, data.get("replicas_min"), replays, tuple(gates))


@dataclass(frozen=True)
class Comparison:
    scenario: str
    profile: str
    results: dict[str, SizingResult]
    reference: str = "plataforma"
    variants: dict[str, dict] | None = None  # None = cada nome é um comportamento
    grids: dict[str, SeedGrid] = field(default_factory=dict)  # KPIs por semente perto de cada N*
    ab: tuple[tuple[Gate, PairedDelta, str], ...] = ()  # gate, Δ pareada, resultado

    def overrides(self, name: str) -> dict:
        return (self.variants or {}).get(name, {"behavior": name})

    def behavior_of(self, name: str) -> str:
        return self.overrides(name).get("behavior", "parado")

    def autonomous(self) -> list[str]:
        return [n for n in self.results if self.behavior_of(n) in AUTONOMOUS]

    def price_of_anarchy(self, behavior: str) -> float | None:
        if self.reference not in self.results or behavior not in self.results:
            return None
        return self.results[behavior].n_star / self.results[self.reference].n_star

    def saving_vs_parado(self, behavior: str) -> int | None:
        if "parado" not in self.results:
            return None
        return self.results["parado"].n_star - self.results[behavior].n_star


def compare_behaviors(
    scenario,
    profile,
    behaviors=BEHAVIORS,
    workers: int = 1,
    progress: Callable[[str], None] | None = None,
    variants: VariantSet | None = None,
) -> Comparison:
    progress = progress or (lambda m: None)
    vs = variants or VariantSet.from_behaviors(behaviors)
    extra = {} if vs.replicas_min is None else {"replicas_min": vs.replicas_min}
    results, grids = {}, {}
    for name, ov in vs.variants.items():
        progress(f"{name}:")
        sizer = FleetSizer(
            with_drivers(scenario, ov),
            profile,
            workers=workers,
            progress=lambda m: progress("  " + m),
            **extra,
        )
        try:
            res = results[name] = sizer.min_fleet()
            if variants is not None:
                grids[name] = seed_grid(sizer.evaluator, res.n_star, res.replicas)
        finally:
            sizer.evaluator.close()
    ab = []
    for g in vs.gates:
        d = paired_delta(g.a, grids[g.a], g.b, grids[g.b], profile.sla)
        ab.append((g, d, gate_outcome(d, g.direction)))
    return Comparison(
        scenario.name,
        profile.name,
        results,
        vs.reference,
        None if variants is None else dict(vs.variants),
        grids,
        tuple(ab),
    )


# --- relatório -------------------------------------------------------------------


def _curves_svg(
    cmp: Comparison, key: str, title: str, limit: float | None, fmt, width=680, height=300
) -> str:
    series = {b: [p for p in r.curve if p.get(key) == p.get(key)] for b, r in cmp.results.items()}
    pts = [p for s in series.values() for p in s]
    if not pts:
        return ""
    L, R, T, B = 56, 150, 34, 40
    x0, x1 = min(p["n"] for p in pts), max(p["n"] for p in pts)
    y1 = max([*(p[key] for p in pts), limit or 0]) * 1.1 or 1.0

    def X(n):
        return L + (n - x0) / ((x1 - x0) or 1) * (width - L - R)

    def Y(v):
        return height - B - min(v, y1) / y1 * (height - T - B)

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
        f'font-family="system-ui, sans-serif" font-size="11">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{L}" y="20" font-size="14" fill="#1d1f24">{escape(title)}</text>',
    ]
    for i in range(5):
        v = y1 * i / 4
        out.append(f'<line x1="{L}" x2="{width - R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#e4e2dc"/>')
        out.append(f'<text x="{L - 6}" y="{Y(v) + 4:.1f}" text-anchor="end" fill="#6b6f78">{fmt(v)}</text>')
    step = max(1, round((x1 - x0) / 10))
    for n in range(x0, x1 + 1, step):
        out.append(
            f'<text x="{X(n):.1f}" y="{height - B + 16}" text-anchor="middle" fill="#6b6f78">{n}</text>'
        )
    out.append(
        f'<text x="{(L + width - R) / 2:.0f}" y="{height - 6}" text-anchor="middle" fill="#6b6f78">frota (veículos)</text>'
    )
    if limit is not None:
        out.append(
            f'<line x1="{L}" x2="{width - R}" y1="{Y(limit):.1f}" y2="{Y(limit):.1f}" stroke="#d23c3c" stroke-dasharray="5 4"/>'
        )
        out.append(f'<text x="{L + 4}" y="{Y(limit) - 5:.1f}" fill="#d23c3c">meta {fmt(limit)}</text>')
    for k, (b, s) in enumerate(series.items()):
        c = COLORS.get(b) or PALETTE[k % len(PALETTE)]
        line = " ".join(f"{X(p['n']):.1f},{Y(p[key]):.1f}" for p in sorted(s, key=lambda p: p["n"]))
        out.append(f'<polyline points="{line}" fill="none" stroke="{c}" stroke-width="2"/>')
        n_star = cmp.results[b].n_star
        star = next((p for p in s if p["n"] == n_star), None)
        if star:
            out.append(f'<circle cx="{X(n_star):.1f}" cy="{Y(star[key]):.1f}" r="4" fill="{c}"/>')
        ly = T + 10 + 20 * k
        out.append(
            f'<line x1="{width - R + 12}" x2="{width - R + 30}" y1="{ly}" y2="{ly}" stroke="{c}" stroke-width="3"/>'
        )
        out.append(f'<text x="{width - R + 36}" y="{ly + 4}" fill="#1d1f24">{escape(b)} · N* {n_star}</text>')
    out.append("</svg>")
    return "\n".join(out)


def _replay(scenario, sides, seed, sla, path, title, cmp: Comparison | None = None):
    """Replay lado a lado; cada lado é (N, nome do comportamento ou da variante)."""
    runs = []
    for n, b in sides:
        sc = with_drivers(scenario, cmp.overrides(b)) if cmp is not None else with_behavior(scenario, b)
        log = sc.simulation(n_vehicles=n, seed=seed).run().log
        window = resolve_window(sc, log)
        runs.append(ReplayRun(f"{b} · N = {n}", log, window, compute_kpis(log, window), sla.as_viewer_dict()))
    return export_replay(runs, path, title)


def write_comparison_report(
    cmp: Comparison,
    scenario,
    profile,
    outdir: str | Path,
    replay_seed: int = 0,
    replays_of: tuple[tuple[str, str], ...] = (),
    variants_path: str | None = None,
) -> Path:
    variants_arg = f" --variants {Path(variants_path).as_posix()}" if variants_path else ""
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    sla = profile.sla
    res = cmp.results
    (out / "p90.svg").write_text(
        _curves_svg(
            cmp,
            "p90_wait_min",
            "Espera p90 × frota, por comportamento",
            sla.p90_wait_max_min,
            lambda v: f"{v:.1f}",
        ),
        encoding="utf-8",
    )
    (out / "utilizacao.svg").write_text(
        _curves_svg(cmp, "utilization", "Utilização da frota × frota", None, lambda v: f"{v:.0%}"),
        encoding="utf-8",
    )

    replays = []
    if cmp.variants is not None:
        n = res[cmp.reference].n_star
        for a, b in replays_of:
            fname, what = f"replay_{a}_x_{b}.html", f"{a} contra {b}"
            title = f"{scenario.name} · {what} · N = {n} · réplica {replay_seed}"
            _replay(scenario, [(n, a), (n, b)], replay_seed, sla, out / fname, title, cmp)
            replays.append((fname, what, n))
    elif "segue_oportunidade" in res:
        n = res["segue_oportunidade"].n_star
        pairs = [
            ("parado", "replay_parado_x_oportunidade.html", "parado contra segue_oportunidade"),
            ("segue_demanda", "replay_demanda_x_oportunidade.html", "manada contra equilíbrio"),
            (
                "plataforma",
                "replay_oportunidade_x_plataforma.html",
                "motoristas sozinhos contra a plataforma",
            ),
        ]
        for other, fname, what in pairs:
            if other in res:
                sides = (
                    [(n, other), (n, "segue_oportunidade")]
                    if other != "plataforma"
                    else [(n, "segue_oportunidade"), (n, "plataforma")]
                )
                _replay(
                    scenario,
                    sides,
                    replay_seed,
                    sla,
                    out / fname,
                    f"{scenario.name} · {what} · N = {n} · réplica {replay_seed}",
                )
                replays.append((fname, what, n))

    rows = []
    for b, r in res.items():
        k = r.kpis_at_n_star
        poa = cmp.price_of_anarchy(b)
        sav = cmp.saving_vs_parado(b)
        rows.append(
            f"| `{b}` | **{r.n_star}** | [{r.ci[0]:.0f}, {r.ci[1]:.0f}] | {k['p90_wait_min']:.2f} | {k['utilization']:.1%} | "
            f"{k['empty_km_share']:.1%} | {k.get('reposition_km_share', 0.0):.1%} | "
            f"{_saving(sav) if b != 'parado' else '—'} | "
            f"{'—' if poa is None or b == cmp.reference else f'{poa:.2f}'} |"
        )
    reps = "\n".join(f"- `{f}`: {w}, N = {n}, mesma semente" for f, w, n in replays) or "- nenhum"
    poa_lines = []
    for b in cmp.autonomous():
        poa = cmp.price_of_anarchy(b)
        if poa is not None:
            poa_lines.append(f"- `{b}`: {res[b].n_star} / {res[cmp.reference].n_star} = **{poa:.2f}**")
    warnings = [f"- `{b}`: {w}" for b, r in res.items() for w in r.warnings]
    md = f"""# N\\* por comportamento dos motoristas: {scenario.name} · perfil `{profile.name}`

> Gerado por `urbansim compare` em {date.today():%d/%m/%Y}. Metas PROPOSTAS (DECISOES.md); precisão de N\\*
> aprovada de ±{tol.NSTAR_HALF_WIDTH:.0f} veículos (P2). Ver PLANO §6 e MULTIAGENTE.md.

Mesmo cenário, mesma demanda e mesmas sementes. Só muda quem decide para onde vai o carro livre.

| Comportamento | N\\* | IC {tol.CONFIDENCE:.0%} | p90 em N\\* (min) | Utilização | Km vazio | Km reposicionando | Carros a menos que `parado` | Preço da anarquia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
{chr(10).join(rows)}

Meta: espera p90 ≤ {sla.p90_wait_max_min} min e abandono ≤ {sla.abandon_max:.0%}.

## Preço da anarquia (N\\* do motorista autônomo / N\\* de `{cmp.reference}`)

{chr(10).join(poa_lines) or "- não calculado (falta a plataforma)"}

{_ab_section(cmp)}

## Curvas

![Espera p90](p90.svg)

![Utilização](utilizacao.svg)

## Replays

{reps}

Clique num carro para ver a ficha: o que ele observou e o que decidiu.

{_variants_table(cmp, scenario)}

Zonas de {scenario.drivers.zone_km} km; rodada de {scenario.drivers.round_min} min; reconsideração a cada
{scenario.drivers.reconsider_min:.0f} min parado; temperatura do logit {scenario.drivers.temperature_min} min.

## Avisos

{chr(10).join(warnings) or "- nenhum"}

## Como reproduzir

```bash
uv run urbansim compare scenarios/{scenario.name}.yaml --profile {profile.name} --workers 12{variants_arg}
```

{sum(r.n_runs for r in res.values())} simulações.
"""
    (out / "resultado.json").write_text(
        json.dumps({b: asdict(r) for b, r in res.items()}, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    if cmp.grids:
        (out / "pareado.json").write_text(
            json.dumps(
                {
                    "gates": [{**asdict(g), "delta": asdict(d), "resultado": o} for g, d, o in cmp.ab],
                    "grids": {k: asdict(v) for k, v in cmp.grids.items()},
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    path = out / "relatorio.md"
    path.write_text(md, encoding="utf-8")
    return path


def _pct(x: float) -> str:
    return f"{x:+.1%}".replace(".", ",")


def ab_rows(cmp: Comparison) -> list[str]:
    """Linhas da tabela A/B: uma por gate, com a Δ pareada e o resultado (vetos anotados)."""
    by_id = {g.id: out for g, _, out in cmp.ab}
    rows = []
    for g, d, out in cmp.ab:
        note = ""
        vetoes = [v for v, _, _ in cmp.ab if v.veto_of == g.id]
        if vetoes and out == "passa":
            failed = [v.id for v in vetoes if by_id[v.id] != "passa"]
            note = (
                f" · **vetado por {', '.join(failed)}**"
                if failed
                else f" · confirmado por {', '.join(v.id for v in vetoes)}"
            )
        if g.veto_of:
            note += f" · controle de {g.veto_of}"
        rows.append(
            f"| {g.id} | {g.question} | `{g.a}` {d.n_a} → `{g.b}` {d.n_b} | "
            f"{d.abs[0]:+.0f} [{d.abs[1]:+.0f}; {d.abs[2]:+.0f}] | {_pct(d.rel[0])} [{_pct(d.rel[1])}; {_pct(d.rel[2])}] | "
            f"**{out}**{note} |"
        )
    return rows


def _ab_section(cmp: Comparison) -> str:
    if not cmp.ab:
        return ""
    seeds = min(d.seeds for _, d, _ in cmp.ab)
    warn = [f"- {g.id}: {w}" for g, d, _ in cmp.ab for w in d.warnings]
    return "\n".join(
        [
            f"## Teste A/B (IC {tol.CONFIDENCE:.0%} pareado, efeito mínimo {tol.AB_MIN_EFFECT:.0%})",
            "",
            f"Bootstrap com as **mesmas** sementes nos dois braços em cada linha ({seeds} sementes comuns ou mais). "
            r"Δ = N\*_b − N\*_a. Passa se o IC da Δ relativa ficar inteiro além do efeito mínimo no sentido da "
            "pergunta; **empate** se ficar inteiro dentro de ±1%; nos gates de não inferioridade (`nao_pior`), passa se o "
            "IC ficar inteiro abaixo de +1%. Critério registrado antes de rodar (PLANO §10.5 e §12.3).",
            "",
            r"| Gate | Pergunta | a → b (N\*) | Δ veículos [IC] | Δ relativa [IC] | Resultado |",
            "| --- | --- | --- | --- | --- | --- |",
            *ab_rows(cmp),
            *(["", "Avisos:", *warn] if warn else []),
        ]
    )


def _variants_table(cmp: Comparison, scenario) -> str:
    if cmp.variants is None:
        mem = f"{scenario.drivers.memory_min:.0f}"
        return "\n".join(
            [
                "## Comportamentos",
                "",
                "| Nome | Quem decide | O que vê |",
                "| --- | --- | --- |",
                "| `parado` | ninguém | — (fica onde deixou o passageiro) |",
                f"| `segue_demanda` | cada motorista | pedidos dos últimos {mem} min por zona |",
                "| `segue_oportunidade` | cada motorista | pedidos e carros livres por zona |",
                "| `plataforma` | a plataforma, por todos | a frota inteira; divide os livres na proporção"
                " da demanda (problema de transporte) |",
            ]
        )
    rows = ["## Variantes", "", "| Nome | O que muda em `drivers:` |", "| --- | --- |"]
    for name, ov in cmp.variants.items():
        flat = {k: v for k, v in ov.items() if k != "platform"}
        flat.update({f"platform.{k}": v for k, v in ov.get("platform", {}).items()})
        what = ", ".join(f"`{k}: {v}`" for k, v in flat.items()) or "—"
        rows.append(f"| `{name}` | {what} |")
    return "\n".join(rows)


def _saving(sav: int | None) -> str:
    if sav is None:
        return "—"
    if sav > 0:
        return f"{sav} a menos"
    return "igual" if sav == 0 else f"{-sav} a mais"


# --- resumo dos desenhos (E23) -------------------------------------------------------------

DESIGN_COLORS = ("#1d1f24", "#2f6fdf", "#e0561a", "#2f9e57", "#7a4fc9", "#c9871f")


def forest_svg(cmps: dict[str, Comparison], width: int = 760) -> str:
    """Gráfico de floresta: uma linha por gate, um ponto com IC por desenho; faixa de ±efeito mínimo."""
    gates = [g for g, _, _ in next(iter(cmps.values())).ab]
    designs = list(cmps)
    row_h, band = 20 * len(designs) + 14, tol.AB_MIN_EFFECT
    L, R, T, B = 250, 30, 44, 46
    height = T + B + row_h * len(gates)
    vals = [x for c in cmps.values() for _, d, _ in c.ab for x in d.rel[1:]]
    span = max(0.05, *(abs(v) for v in vals)) * 1.1

    def X(v):
        return L + (v + span) / (2 * span) * (width - L - R)

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
        'font-family="system-ui, sans-serif" font-size="11">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="12" y="20" font-size="14" fill="#1d1f24">Δ relativa de N* com IC {tol.CONFIDENCE:.0%} pareado, por desenho</text>',
        f'<rect x="{X(-band):.1f}" y="{T}" width="{X(band) - X(-band):.1f}" height="{row_h * len(gates)}" fill="#eef1f6"/>',
        f'<line x1="{X(0):.1f}" x2="{X(0):.1f}" y1="{T}" y2="{T + row_h * len(gates)}" stroke="#6b6f78"/>',
    ]
    for v in (-span / 1.1, -band, band, span / 1.1):
        out.append(
            f'<text x="{X(v):.1f}" y="{height - B + 16}" text-anchor="middle" fill="#6b6f78">{v:+.0%}</text>'
        )
    out.append(
        f'<text x="{(L + width - R) / 2:.0f}" y="{height - 10}" text-anchor="middle" fill="#6b6f78">'
        "(N*_b − N*_a) / N*_a · faixa cinza = ±efeito mínimo</text>"
    )
    for i, g in enumerate(gates):
        y0 = T + i * row_h
        if i:
            out.append(f'<line x1="12" x2="{width - R}" y1="{y0}" y2="{y0}" stroke="#e4e2dc"/>')
        out.append(f'<text x="12" y="{y0 + 16}" fill="#1d1f24" font-weight="600">{escape(g.id)}</text>')
        out.append(f'<text x="60" y="{y0 + 16}" fill="#3a3d44">{escape(g.question[:34])}</text>')
        for k, name in enumerate(designs):
            gd = next((t for t in cmps[name].ab if t[0].id == g.id), None)
            if gd is None:
                continue
            _, d, res = gd
            c = DESIGN_COLORS[k % len(DESIGN_COLORS)]
            y = y0 + 14 + 20 * k
            out.append(
                f'<line x1="{X(d.rel[1]):.1f}" x2="{X(d.rel[2]):.1f}" y1="{y}" y2="{y}" stroke="{c}" stroke-width="2"/>'
            )
            fill = c if res == "passa" else "#ffffff"
            out.append(
                f'<circle cx="{X(d.rel[0]):.1f}" cy="{y}" r="4" fill="{fill}" stroke="{c}" stroke-width="2">'
                f"<title>{escape(name)} · {g.id}: {d.rel[0]:+.1%} [{d.rel[1]:+.1%}; {d.rel[2]:+.1%}] · {res}</title></circle>"
            )
    lx = L
    for k, name in enumerate(designs):
        c = DESIGN_COLORS[k % len(DESIGN_COLORS)]
        out.append(f'<circle cx="{lx}" cy="34" r="4" fill="{c}"/>')
        out.append(f'<text x="{lx + 8}" y="38" fill="#1d1f24">{escape(name)}</text>')
        lx += 18 + 7 * len(name)
    out.append("</svg>")
    return "\n".join(out)


def write_ab_summary(
    cmps: dict[str, Comparison], outdir: str | Path, scenario_paths=(), variants_path: str | None = None
) -> Path:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "floresta.svg").write_text(forest_svg(cmps), encoding="utf-8")
    designs = list(cmps)
    first = next(iter(cmps.values()))
    gates = [g for g, _, _ in first.ab]
    head = "| Gate | Pergunta | " + " | ".join(f"`{d}`" for d in designs) + " |"
    rows = [head, "| --- | --- | " + " | ".join("---" for _ in designs) + " |"]
    for g in gates:
        cells = []
        for name in designs:
            gd = next((t for t in cmps[name].ab if t[0].id == g.id), None)
            if gd is None:
                cells.append("—")
                continue
            _, d, res = gd
            cells.append(f"**{res}** {_pct(d.rel[0])} [{_pct(d.rel[1])}; {_pct(d.rel[2])}]")
        rows.append(f"| {g.id} | {g.question} | " + " | ".join(cells) + " |")
    names = list(first.results)
    nrows = [
        "| Variante | " + " | ".join(f"`{d}`" for d in designs) + " |",
        "| --- | " + " | ".join("---" for _ in designs) + " |",
    ]
    for v in names:
        cells = []
        for d in designs:
            r = cmps[d].results.get(v)
            cells.append("—" if r is None else f"{r.n_star} [{r.ci[0]:.0f}, {r.ci[1]:.0f}]")
        nrows.append(f"| `{v}` | " + " | ".join(cells) + " |")
    links = "\n".join(
        f"- `{d}`: [relatório]({'../' + d + '_' + first.profile + '_' + Path(variants_path).stem if variants_path else d}/relatorio.md)"
        for d in designs
    )
    cmd = " ".join(Path(p).as_posix() for p in scenario_paths)
    var = f" --variants {Path(variants_path).as_posix()}" if variants_path else ""
    md = f"""# Teste A/B em {len(designs)} desenhos · perfil `{first.profile}`

> Gerado por `urbansim compare` em {date.today():%d/%m/%Y}. Critério registrado antes de rodar (PLANO §10.5):
> IC {tol.CONFIDENCE:.0%} pareado da diferença relativa de N\\*, efeito mínimo de {tol.AB_MIN_EFFECT:.0%}. O desenho
> `{designs[0]}` decide; os outros dizem se a conclusão generaliza.

## Gates por desenho

Cada célula: resultado, Δ relativa e IC. **passa** = IC inteiro além de {tol.AB_MIN_EFFECT:.0%} no sentido da pergunta;
**empate** = IC inteiro dentro de ±{tol.AB_MIN_EFFECT:.0%}; **não passa** = o resto. Um gate de controle (`veto_de`)
que não passa veta o gate que ele controla.

{chr(10).join(rows)}

![Floresta](floresta.svg)

Ponto cheio = passa; vazio = não passa ou empate.

## N\\* por variante e desenho (IC 95% de cada um, não pareado)

{chr(10).join(nrows)}

## Relatórios de cada desenho

{links}

## Como reproduzir

```bash
uv run urbansim compare {cmd}{var} --workers 13 --out docs/resultados
```

{sum(r.n_runs for c in cmps.values() for r in c.results.values())} simulações.
"""
    path = out / "resumo.md"
    path.write_text(md, encoding="utf-8")
    return path


def load_comparison(outdir: str | Path) -> Comparison:
    """Relê uma comparação gravada (resultado.json e pareado.json), para montar o resumo sem simular de novo."""
    out = Path(outdir)
    raw = json.loads((out / "resultado.json").read_text(encoding="utf-8"))
    results = {name: SizingResult(**d) for name, d in raw.items()}
    first = next(iter(results.values()))
    ab = []
    grids = {}
    pareado = out / "pareado.json"
    if pareado.exists():
        data = json.loads(pareado.read_text(encoding="utf-8"))
        for row in data["gates"]:
            d = row["delta"]
            delta = PairedDelta(**{**d, "rel": tuple(d["rel"]), "abs": tuple(d["abs"])})
            gate = Gate(row["id"], row["question"], row["a"], row["b"], row["direction"], row["veto_of"])
            ab.append((gate, delta, row["resultado"]))
        grids = {k: SeedGrid(**v) for k, v in data["grids"].items()}
    return Comparison(first.scenario, first.profile, results, grids=grids, ab=tuple(ab))
