"""Parâmetros internos do motor.

Unidades (RNF-1): tempo em minutos, distância em km, velocidade em km/h,
demanda em pedidos por hora. Os cenários em YAML (experiments/scenario.py)
são validados e convertidos para esta estrutura.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SimConfig:
    # Rede: grade quadrada de grid_size x grid_size nós, distância de Manhattan.
    grid_size: int = 10
    cell_km: float = 1.0
    speed_kmh: float = 25.0

    # Frota
    n_vehicles: int = 50

    # Horizonte simulado
    horizon_min: float = 240.0

    # Demanda: taxa média por hora, modulada por um perfil horário
    # (um multiplicador por hora do horizonte, repetido em ciclo).
    demand_per_hour: float = 120.0
    demand_profile: tuple[float, ...] = (0.6, 1.0, 1.4, 1.0)

    # Tempo máximo que um pedido espera ser atribuído antes de desistir.
    patience_min: float = 10.0

    seed: int = 0
