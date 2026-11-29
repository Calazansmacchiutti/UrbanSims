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

    # Horizonte simulado (min)
    horizon_min: float = 240.0

    # Demanda: taxa média por hora, modulada por um perfil horário
    # (um multiplicador por hora do horizonte, repetido em ciclo).
    demand_per_hour: float = 120.0
    demand_profile: tuple[float, ...] = (0.6, 1.0, 1.4, 1.0)

    # Tempo máximo (min) que um pedido espera ser atribuído antes de desistir. None = nunca desiste.
    patience_min: float | None = 10.0

    # Centro da demanda que anda (PLANO §10.4, desenho centro_movel): um nó (x, y) por hora, a partir de
    # t = 0, interpolado linearmente entre as horas e parado depois da última. None = centro fixo da grade.
    center_path: tuple[tuple[float, float], ...] | None = None

    # Processo de Cox (PLANO §18): oscilação da taxa, comum à cidade. cox_cv = 0 desliga (Poisson puro).
    cox_cv: float = 0.0
    cox_tau_min: float = 0.0  # memória da oscilação; 0 = passos independentes
    cox_step_min: float = 1.0

    # Rede real (PLANO §14): versão do OSM em networks/<road_place>/<road_version>. None = a grade acima.
    road_place: str | None = None
    road_version: str | None = None
    road_speed_factor: float = 1.0
    # Atrito aprendido (E45a, PLANO §27): modelo em world/network/friction_models/ e período. None = desligado.
    road_friction: str | None = None
    road_friction_period: str | None = None
    # Paradas (E45b, PLANO §27.5): modelo de embarque em world/stops_models/ e período; desembarque fixo (min).
    boarding_model: str | None = None
    boarding_period: str | None = None
    alighting_min: float = 0.0
    # Atraso de aceite (E45c, PLANO §27.7): minutos entre a atribuição e o carro começar a andar. 0 = desligado.
    accept_delay_min: float = 0.0

    # Modo de teste (V1): se definido, a busca dura zero e a viagem dura Exp(média) minutos,
    # independentemente da rede. Transforma o sistema numa fila M/M/c.
    service_mean_min: float | None = None

    seed: int = 0
