"""N* por comportamento dos motoristas e o preço da anarquia (E15, MULTIAGENTE.md §4).

Para cada comportamento, o mesmo FleetSizer (bisseção com sementes comuns, IC por bootstrap) roda
sobre uma cópia do cenário que só troca ``drivers.behavior``. As sementes são as mesmas em todos os
comportamentos: os mesmos pedidos chegam nas mesmas horas e lugares.

Preço da anarquia = N* do motorista autônomo / N* da plataforma coordenando. Acima de 1, a falta
de coordenação custa carros; perto de 1, os motoristas sozinhos já chegam onde a plataforma chegaria.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date
from html import escape
from pathlib import Path

from urbansim import tolerances as tol
from urbansim.analysis.replay import ReplayRun, export_replay
from urbansim.analysis.warmup import resolve_window
from urbansim.core.kpis import compute_kpis
from urbansim.sizing.bisection import FleetSizer, SizingResult

BEHAVIORS = ("parado", "segue_demanda", "segue_oportunidade", "plataforma")
COLORS = {
    "parado": "#8a8f98",
    "segue_demanda": "#e0561a",
    "segue_oportunidade": "#14a3a3",
    "plataforma": "#2f6fdf",
}
AUTONOMOUS = ("segue_demanda", "segue_oportunidade")


def with_behavior(scenario, behavior: str):
    return scenario.model_copy(update={"drivers": scenario.drivers.model_copy(update={"behavior": behavior})})


@dataclass(frozen=True)
class Comparison:
    scenario: str
    profile: str
    results: dict[str, SizingResult]

    def price_of_anarchy(self, behavior: str) -> float | None:
        if "plataforma" not in self.results or behavior not in self.results:
            return None
        return self.results[behavior].n_star / self.results["plataforma"].n_star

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
) -> Comparison:
    progress = progress or (lambda m: None)
    results = {}
    for b in behaviors:
        progress(f"{b}:")
        sizer = FleetSizer(
            with_behavior(scenario, b), profile, workers=workers, progress=lambda m: progress("  " + m)
        )
        try:
            results[b] = sizer.min_fleet()
        finally:
            sizer.evaluator.close()
    return Comparison(scenario.name, profile.name, results)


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
        c = COLORS.get(b, "#1d1f24")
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


def _replay(scenario, sides, seed, sla, path, title):
    runs = []
    for n, b in sides:
        log = scenario.simulation(n_vehicles=n, seed=seed, behavior=b).run().log
        window = resolve_window(scenario, log)
        runs.append(ReplayRun(f"{b} · N = {n}", log, window, compute_kpis(log, window), sla.as_viewer_dict()))
    return export_replay(runs, path, title)


def write_comparison_report(
    cmp: Comparison, scenario, profile, outdir: str | Path, replay_seed: int = 0
) -> Path:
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
    if "segue_oportunidade" in res:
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
            f"{'—' if poa is None or b == 'plataforma' else f'{poa:.2f}'} |"
        )
    reps = "\n".join(f"- `{f}`: {w}, N = {n}, mesma semente" for f, w, n in replays) or "- nenhum"
    poa_lines = []
    for b in AUTONOMOUS:
        poa = cmp.price_of_anarchy(b)
        if poa is not None:
            poa_lines.append(f"- `{b}`: {res[b].n_star} / {res['plataforma'].n_star} = **{poa:.2f}**")
    warnings = [f"- `{b}`: {w}" for b, r in res.items() for w in r.warnings]
    md = f"""# N\\* por comportamento dos motoristas: {scenario.name} · perfil `{profile.name}`

> Gerado por `urbansim compare` em {date.today():%d/%m/%Y}. Metas PROPOSTAS (DECISOES.md); precisão de N\\*
> aprovada de ±{tol.NSTAR_HALF_WIDTH:.0f} veículos (P2). Ver PLANO §6 e MULTIAGENTE.md.

Mesmo cenário, mesma demanda e mesmas sementes. Só muda quem decide para onde vai o carro livre.

| Comportamento | N\\* | IC {tol.CONFIDENCE:.0%} | p90 em N\\* (min) | Utilização | Km vazio | Km reposicionando | Carros a menos que `parado` | Preço da anarquia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
{chr(10).join(rows)}

Meta: espera p90 ≤ {sla.p90_wait_max_min} min e abandono ≤ {sla.abandon_max:.0%}.

## Preço da anarquia (N\\* do motorista autônomo / N\\* da plataforma)

{chr(10).join(poa_lines) or "- não calculado (falta a plataforma)"}

## Curvas

![Espera p90](p90.svg)

![Utilização](utilizacao.svg)

## Replays

{reps}

Clique num carro para ver a ficha: o que ele observou e o que decidiu.

## Comportamentos

| Nome | Quem decide | O que vê |
| --- | --- | --- |
| `parado` | ninguém | — (fica onde deixou o passageiro) |
| `segue_demanda` | cada motorista | pedidos dos últimos {scenario.drivers.memory_min:.0f} min por zona |
| `segue_oportunidade` | cada motorista | pedidos e carros livres por zona |
| `plataforma` | a plataforma, por todos | a frota inteira; divide os livres na proporção da demanda (problema de transporte) |

Zonas de {scenario.drivers.zone_km} km; rodada de {scenario.drivers.round_min} min; reconsideração a cada
{scenario.drivers.reconsider_min:.0f} min parado; temperatura do logit {scenario.drivers.temperature_min} min.

## Avisos

{chr(10).join(warnings) or "- nenhum"}

## Como reproduzir

```bash
uv run urbansim compare scenarios/{scenario.name}.yaml --profile {profile.name} --workers 12
```

{sum(r.n_runs for r in res.values())} simulações.
"""
    (out / "resultado.json").write_text(
        json.dumps({b: asdict(r) for b, r in res.items()}, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    path = out / "relatorio.md"
    path.write_text(md, encoding="utf-8")
    return path


def _saving(sav: int | None) -> str:
    if sav is None:
        return "—"
    if sav > 0:
        return f"{sav} a menos"
    return "igual" if sav == 0 else f"{-sav} a mais"
