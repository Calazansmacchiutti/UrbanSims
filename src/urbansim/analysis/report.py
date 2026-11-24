"""Relatório de dimensionamento (M7.1, versão do primeiro resultado).

Escreve, numa pasta:
- ``relatorio.md``: N*, IC, unidade, premissas, curva, pisos e avisos;
- ``p90.svg`` e ``abandono.svg``: curvas serviço × frota com a meta e N* marcados;
- ``replay_limiar.html``: N*−1 contra N*, mesma semente (a diferença de um veículo);
- ``replay_contraste.html``: uma frota claramente pequena contra N*, para ver o efeito;
- ``resultado.json``: os números, para comparar execuções.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict
from datetime import date
from pathlib import Path

from urbansim import tolerances as tol
from urbansim.analysis.plots import line_chart_svg
from urbansim.analysis.replay import ReplayRun, export_replay
from urbansim.analysis.warmup import resolve_window
from urbansim.core.engine import Simulation
from urbansim.core.kpis import compute_kpis


def _contrast_size(result, sla) -> int | None:
    """Maior N da curva que viola claramente a meta (p90 25% acima ou abandono no dobro)."""
    bad = [
        p["n"]
        for p in result.curve
        if p["n"] < result.n_star
        and (
            not p["p90_wait_min"] <= 1.25 * sla.p90_wait_max_min
            or not p["abandon_rate"] <= 2 * sla.abandon_max
        )
    ]
    return max(bad) if bad else None


def _replay(scenario, sizes, seed, sla, curve, path, title):
    runs = []
    for n in sizes:
        log = Simulation(scenario.to_config(n_vehicles=n, seed=seed), scenario.policy()).run().log
        window = resolve_window(scenario, log)
        runs.append(ReplayRun(f"N = {n}", log, window, compute_kpis(log, window), sla.as_viewer_dict()))
    return export_replay(runs, path, title, curve)


def write_report(result, scenario, profile, outdir: str | Path, replay_seed: int = 0) -> Path:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    sla = profile.sla

    (out / "p90.svg").write_text(
        line_chart_svg(
            result.curve,
            "p90_wait_min",
            "Espera p90 × frota (média ± IC de 95%)",
            hw_key="p90_hw",
            limit=sla.p90_wait_max_min,
            marks=(result.n_star,),
        ),
        encoding="utf-8",
    )
    (out / "abandono.svg").write_text(
        line_chart_svg(
            result.curve,
            "abandon_rate",
            "Abandono × frota (média ± IC de 95%)",
            fmt=lambda v: f"{v:.0%}",
            hw_key="abandon_hw",
            limit=sla.abandon_max,
            marks=(result.n_star,),
        ),
        encoding="utf-8",
    )
    _replay(
        scenario,
        (result.n_star - 1, result.n_star),
        replay_seed,
        sla,
        result.curve,
        out / "replay_limiar.html",
        f"{scenario.name} · N*−1 contra N* · réplica {replay_seed}",
    )
    contrast = _contrast_size(result, sla)
    if contrast is not None:
        _replay(
            scenario,
            (contrast, result.n_star),
            replay_seed,
            sla,
            result.curve,
            out / "replay_contraste.html",
            f"{scenario.name} · frota pequena contra N* · réplica {replay_seed}",
        )

    data = asdict(result)
    (out / "resultado.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
    )

    window = (
        f"{result.window[0]:.0f}–{result.window[1]:.0f} min (fixa no cenário)"
        if result.window is not None
        else "aquecimento por MSER-5 em cada réplica até o horizonte"
    )
    k, kb = result.kpis_at_n_star, result.kpis_below
    sc = scenario
    rows = "\n".join(
        f"| {p['n']} | {p['p90_wait_min']:.2f} ± {p['p90_hw']:.2f} | {p['abandon_rate']:.1%} | "
        f"{p['utilization']:.1%} | {'sim' if sla.meets(p) else 'não'} |"
        for p in result.curve
    )
    warnings = "\n".join(f"- {w}" for w in result.warnings) or "- nenhum"
    widen = "\n".join(f"- {w}" for w in result.widenings) or "- nenhum"
    gap = result.n_star - result.reference_floor
    md = f"""# Dimensionamento: {sc.name} · perfil `{profile.name}`

> Gerado por `urbansim size` em {date.today():%d/%m/%Y}. Metas e tolerâncias são PROPOSTAS ainda não aprovadas
> (DECISOES.md, REQUISITOS §6 / P2).

## Resposta

**N\\* = {result.n_star} {result.unit}**, IC de {tol.CONFIDENCE:.0%} **[{result.ci[0]:.0f}, {result.ci[1]:.0f}]**,
com {result.replicas} réplicas por tamanho de frota e as mesmas sementes em todos os tamanhos.

| | N\\*−1 = {result.n_star - 1} | N\\* = {result.n_star} | Meta |
| --- | --- | --- | --- |
| Espera p90 (min) | {kb.get("p90_wait_min", math.nan):.2f} | {k["p90_wait_min"]:.2f} | ≤ {sla.p90_wait_max_min} |
| Abandono | {kb.get("abandon_rate", math.nan):.1%} | {k["abandon_rate"]:.1%} | ≤ {sla.abandon_max:.0%} |
| Utilização da frota | {kb.get("utilization", math.nan):.1%} | {k["utilization"]:.1%} | — |

**Pergunta do cliente:** {profile.question.lower()}.

## Referências de escala

| Grandeza | Valor | O que significa |
| --- | --- | --- |
| Carga oferecida | {result.load:.1f} veículos | Veículos com passageiro, em média, na janela (λ · viagem média) |
| Piso com futuro conhecido | {result.reference_floor:.1f} veículos | Vazifeh 2018: menor frota que faria todas as viagens da janela com atraso de conexão ≤ {sla.p90_wait_max_min} min, sabendo o futuro |
| Lacuna N\\* − piso | {gap:.1f} veículos | O que despacho, lote, rebalanceamento e pooling (M2) podem disputar |
| V4 | {result.realized_bound_max} ≤ {result.n_star} | Reencadear as viagens realizadas nunca usa mais veículos que a frota (verificação do motor) |

## Curva serviço × frota

![Espera p90](p90.svg)

![Abandono](abandono.svg)

| N | Espera p90 (min) | Abandono | Utilização | Cumpre |
| --- | --- | --- | --- | --- |
{rows}

## Replays

- `replay_limiar.html`: N\\*−1 contra N\\*, mesma semente. Perto do limiar, um veículo a mais
  costuma mudar pouco numa réplica isolada: a diferença aparece na média de muitas réplicas.
- `replay_contraste.html`: uma frota claramente pequena contra N\\*, para ver filas e desistências.

Abra os arquivos no navegador. Cada replay é uma réplica só; a conclusão vem do IC.

## Premissas

| Item | Valor |
| --- | --- |
| Cidade | grade sintética {sc.network.size} × {sc.network.size} nós, quadra de {sc.network.cell_km} km ({(sc.network.size - 1) * sc.network.cell_km:.0f} km de lado), {sc.network.speed_kmh} km/h sem congestionamento |
| Demanda | {sc.demand.per_hour} pedidos/h em média, perfil horário {list(sc.demand.profile)}; origens concentradas no centro, destinos uniformes |
| Paciência | {sc.demand.patience_min} min até a atribuição (fixa; M2.1 a torna estocástica) |
| Despacho | `{sc.dispatch.policy}`, sem rebalanceamento nem pooling |
| Janela de medição | {window} |
| Horizonte | {sc.horizon_min:.0f} min |
| Critério | N cumpre a meta quando a MÉDIA das réplicas cumpre; IC de N\\* por bootstrap das sementes |

## Faixa analítica e alargamentos

Faixa inicial {result.bracket_initial} pela carga oferecida (sizing/analytic.py).

{widen}

## Avisos

{warnings}

## Como reproduzir

```bash
uv run urbansim size scenarios/{sc.name}.yaml --profile {profile.name} --workers 12
```

{result.n_runs} simulações.
"""
    path = out / "relatorio.md"
    path.write_text(md, encoding="utf-8")
    return path
