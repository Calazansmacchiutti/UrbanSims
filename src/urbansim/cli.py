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
    return p


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    a = build_parser().parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
