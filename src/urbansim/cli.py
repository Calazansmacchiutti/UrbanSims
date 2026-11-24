import argparse
import sys

from urbansim.config import SimConfig
from urbansim.experiments.runner import run_experiment, summarize
from urbansim.policies.dispatch import BatchHungarianPolicy, NearestVehiclePolicy


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Compara políticas de despacho numa frota sob demanda.")
    p.add_argument("--vehicles", type=int, default=SimConfig.n_vehicles)
    p.add_argument("--demand", type=float, default=SimConfig.demand_per_hour, help="pedidos por hora (média)")
    p.add_argument("--horizon", type=float, default=SimConfig.horizon_min, help="minutos simulados")
    p.add_argument("--grid", type=int, default=SimConfig.grid_size)
    p.add_argument("--seeds", type=int, default=5)
    p.add_argument("--batch-interval", type=float, default=1.0, help="minutos entre lotes")
    a = p.parse_args(argv)

    cfg = SimConfig(n_vehicles=a.vehicles, demand_per_hour=a.demand, horizon_min=a.horizon, grid_size=a.grid)
    policies = {
        "nearest": NearestVehiclePolicy,
        "batch": lambda: BatchHungarianPolicy(batch_interval=a.batch_interval),
    }
    print(summarize(run_experiment(cfg, policies, range(a.seeds))))


if __name__ == "__main__":
    main()
