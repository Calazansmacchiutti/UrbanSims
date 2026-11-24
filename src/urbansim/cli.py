"""Linha de comando: ``urbansim <comando> <cenario.yaml> [opções]``."""

import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

from urbansim import tolerances as tol
from urbansim.analysis.warmup import resolve_window
from urbansim.core.engine import Simulation
from urbansim.core.kpis import compute_kpis
from urbansim.experiments.replications import adaptive_replications, scenario_runner
from urbansim.experiments.scenario import Scenario, ScenarioError, load_scenario


def _load(path: str) -> Scenario:
    try:
        return load_scenario(path)
    except (ValidationError, ScenarioError) as e:
        sys.exit(f"cenário inválido: {path}\n{e}")


def cmd_run(a: argparse.Namespace) -> None:
    sc = _load(a.scenario)
    if a.ci:
        return _run_ci(sc, a)
    cfg = sc.to_config(n_vehicles=a.vehicles, seed=a.seed)
    res = Simulation(cfg, sc.policy()).run()
    window = resolve_window(sc, res.log)
    k = compute_kpis(res, window)
    how = "MSER-5" if sc.fixed_window() is None else "do cenário"
    print(f"cenário {sc.name} · N = {cfg.n_vehicles} · semente {cfg.seed} · política {res.policy}")
    print(f"  janela de medição {window[0]:.0f}–{window[1]:.0f} min (aquecimento {how})")
    if sc.fixed_window() is None and window[0] >= 0.45 * cfg.horizon_min:
        print("  aviso: MSER-5 cortou perto do limite; série curta, perto da saturação ou não estacionária")
    for name, value in k.as_dict().items():
        print(f"  {name:<16} {value:.3f}" if isinstance(value, float) else f"  {name:<16} {value}")
    if a.save:
        path = Path(a.out) / f"{sc.name}_N{cfg.n_vehicles}_s{cfg.seed}.log.json"
        res.log.save(path)
        print(f"  log salvo em {path}")


def _run_ci(sc: Scenario, a: argparse.Namespace) -> None:
    n = a.vehicles if a.vehicles is not None else sc.fleet.n_vehicles
    res = adaptive_replications(scenario_runner(sc, n))
    status = "convergiu" if res.converged else "NÃO convergiu (máximo de réplicas)"
    print(f"cenário {sc.name} · N = {n} · {res.n} réplicas · {status} no alvo {res.target}")
    print(f"  IC de {tol.CONFIDENCE:.0%} (média ± meia-largura)")
    for name, est in res.estimates.items():
        print(f"  {name:<16} {est}")


def cmd_verify(a: argparse.Namespace) -> None:
    from urbansim.config import SimConfig
    from urbansim.verification.checks import little, v1_erlang_c, v5_common_random_numbers

    print("V1 Erlang C (fila M/M/10, serviço médio 10 min, sem desistência)")
    for rho in tol.ERLANG_RHOS:
        r = v1_erlang_c(rho)
        ok = "passa" if r.passed else "FALHA"
        print(f"  ρ = {rho:.1f}: teoria {r.theory_min:6.3f} min · simulação {r.simulated} min · {ok}")
    sc = load_scenario(a.scenario)
    log = Simulation(sc.to_config(), sc.policy()).run().log
    v3 = little(log, resolve_window(sc, log))
    ok = "passa" if v3.passed else "FALHA"
    print(
        f"V3 Lei de Little ({sc.name}): L = {v3.L:.3f} · λW = {v3.lam * v3.W:.3f}"
        f" · erro {v3.rel_error:.2%} · {ok}"
    )
    problems = v5_common_random_numbers(SimConfig(horizon_min=120))
    print("V5 Sementes comuns: " + ("passa" if not problems else "FALHA: " + "; ".join(problems)))


def cmd_replay(a: argparse.Namespace) -> None:
    from urbansim.analysis.replay import ReplayRun, export_replay

    sc = _load(a.scenario)
    sizes = [a.vehicles if a.vehicles is not None else sc.fleet.n_vehicles]
    if a.compare is not None:
        sizes.append(a.compare)
    runs = []
    for n in sizes:
        log = Simulation(sc.to_config(n_vehicles=n, seed=a.seed), sc.policy()).run().log
        window = resolve_window(sc, log)
        runs.append(ReplayRun(f"N = {n}", log, window, compute_kpis(log, window)))
    seed = sc.seed if a.seed is None else a.seed
    name = "_".join(str(n) for n in sizes)
    path = export_replay(runs, Path(a.out) / f"{sc.name}_replay_N{name}_s{seed}.html", f"Replay · {sc.name}")
    print(f"replay salvo em {path} (abra no navegador)")


def _parse_range(text: str) -> list[int]:
    parts = [int(x) for x in text.split(":")]
    if len(parts) == 2:
        parts.append(1)
    lo, hi, step = parts
    return list(range(lo, hi + 1, step))


def cmd_sweep(a: argparse.Namespace) -> None:
    from urbansim.analysis.plots import line_chart_svg
    from urbansim.sizing.profiles import get_profile
    from urbansim.sizing.sweep import Evaluator, sweep

    sc = _load(a.scenario)
    profile = get_profile(a.profile) if a.profile else None
    ev = Evaluator(sc, workers=a.workers)
    try:
        points = sweep(ev, _parse_range(a.n), a.reps)
    finally:
        ev.close()
    print(f"cenário {sc.name} · {a.reps} réplicas por N (mesmas sementes) · IC de {tol.CONFIDENCE:.0%}")
    if profile:
        sla = profile.sla
        print(f"perfil {profile.name}: p90 ≤ {sla.p90_wait_max_min} min, abandono ≤ {sla.abandon_max:.0%}")
    header = f"{'N':>5} {'atendidos':>16} {'abandono':>16} {'espera p90 (min)':>18} {'utilização':>16}"
    print(header + ("   meta" if profile else ""))
    rows = []
    for p in points:
        e = p.estimates
        means = {k: v.mean for k, v in e.items()}
        flag = ""
        if profile:
            flag = "   cumpre" if profile.sla.meets(means) else "   não"
        print(
            f"{p.n:>5} {str(e['served_rate']):>16} {str(e['abandon_rate']):>16} "
            f"{str(e['p90_wait_min']):>18} {str(e['utilization']):>16}{flag}"
        )
        rows.append(p.curve_dict())
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    csv = out / f"{sc.name}_sweep.csv"
    keys = list(rows[0])
    lines = [",".join(keys)] + [",".join(f"{r[k]}" for k in keys) for r in rows]
    csv.write_text("\n".join(lines) + "\n", encoding="utf-8")
    sla = profile.sla if profile else None
    svg = line_chart_svg(
        rows,
        "p90_wait_min",
        f"Espera p90 × frota · {sc.name}",
        hw_key="p90_hw",
        limit=sla.p90_wait_max_min if sla else None,
    )
    (out / f"{sc.name}_sweep_p90.svg").write_text(svg, encoding="utf-8")
    svg = line_chart_svg(
        rows,
        "abandon_rate",
        f"Abandono × frota · {sc.name}",
        fmt=lambda v: f"{v:.0%}",
        hw_key="abandon_hw",
        limit=sla.abandon_max if sla else None,
    )
    (out / f"{sc.name}_sweep_abandono.svg").write_text(svg, encoding="utf-8")
    print(f"tabela em {csv}; gráficos em {out}/{sc.name}_sweep_*.svg · {ev.n_runs} simulações")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="urbansim", description="Dimensionamento de frotas sob demanda.")
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="roda um cenário e imprime os KPIs")
    run.add_argument("scenario", help="arquivo YAML do cenário")
    run.add_argument("--vehicles", type=int, default=None, help="sobrescreve fleet.n_vehicles")
    run.add_argument("--seed", type=int, default=None, help="sobrescreve a semente")
    run.add_argument("--save", action="store_true", help="salva o EventLog em JSON")
    run.add_argument("--out", default="outputs", help="pasta de saída")
    run.add_argument("--ci", action="store_true", help="réplicas adaptativas com IC")
    run.set_defaults(func=cmd_run)

    rep = sub.add_parser("replay", help="gera o HTML de replay de uma réplica (ou de duas lado a lado)")
    rep.add_argument("scenario")
    rep.add_argument("--vehicles", type=int, default=None)
    rep.add_argument("--compare", type=int, default=None, help="segunda frota, mesma semente, lado a lado")
    rep.add_argument("--seed", type=int, default=None)
    rep.add_argument("--out", default="outputs")
    rep.set_defaults(func=cmd_replay)

    sw = sub.add_parser("sweep", help="varre o tamanho da frota: curva serviço × N")
    sw.add_argument("scenario")
    sw.add_argument("--n", default="40:140:10", help="faixa de N, início:fim[:passo]")
    sw.add_argument("--reps", type=int, default=20, help="réplicas por N (mesmas sementes)")
    sw.add_argument("--profile", default=None, help="perfil para marcar onde a meta é cumprida")
    sw.add_argument("--workers", type=int, default=1, help="processos em paralelo")
    sw.add_argument("--out", default="outputs")
    sw.set_defaults(func=cmd_sweep)

    ver = sub.add_parser("verify", help="roda a suíte de verificação V1, V3 e V5")
    ver.add_argument("scenario", nargs="?", default="scenarios/estacionario.yaml", help="cenário para a V3")
    ver.set_defaults(func=cmd_verify)
    return p


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    a = build_parser().parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
