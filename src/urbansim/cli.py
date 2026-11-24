"""Linha de comando: ``urbansim <comando> <cenario.yaml> [opções]``."""

import argparse
import sys

from pydantic import ValidationError

from urbansim.core.engine import Simulation
from urbansim.core.kpis import compute_kpis
from urbansim.experiments.scenario import Scenario, ScenarioError, load_scenario


def _load(path: str) -> Scenario:
    try:
        return load_scenario(path)
    except (ValidationError, ScenarioError) as e:
        sys.exit(f"cenário inválido: {path}\n{e}")


def cmd_run(a: argparse.Namespace) -> None:
    sc = _load(a.scenario)
    cfg = sc.to_config(n_vehicles=a.vehicles, seed=a.seed)
    res = Simulation(cfg, sc.policy()).run()
    k = compute_kpis(res)
    print(f"cenário {sc.name} · N = {cfg.n_vehicles} · semente {cfg.seed} · política {res.policy}")
    for name, value in k.as_dict().items():
        print(f"  {name:<16} {value:.3f}" if isinstance(value, float) else f"  {name:<16} {value}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="urbansim", description="Dimensionamento de frotas sob demanda.")
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="roda um cenário e imprime os KPIs")
    run.add_argument("scenario", help="arquivo YAML do cenário")
    run.add_argument("--vehicles", type=int, default=None, help="sobrescreve fleet.n_vehicles")
    run.add_argument("--seed", type=int, default=None, help="sobrescreve a semente")
    run.set_defaults(func=cmd_run)
    return p


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    a = build_parser().parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
