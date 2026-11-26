"""Agentes (PLANO §6, MULTIAGENTE.md): motoristas que decidem e a zona mediadora."""

from urbansim.agents.behavior import Action, DriverBehavior, GoTo, Observation, Parado, Stay, ZoneView
from urbansim.agents.mediator import DriversConfig, PlatformConfig, ZoneMediator
from urbansim.agents.opportunity import SegueDemanda, SegueOportunidade, expected_times, logit_choice
from urbansim.agents.platform import Plataforma, allocate_slots
from urbansim.agents.zones import ZoneGrid

# Nome no YAML -> fábrica que recebe o DriversConfig.
BEHAVIORS = {
    "parado": lambda cfg: Parado(),
    "segue_demanda": lambda cfg: SegueDemanda(cfg.temperature_min),
    "segue_oportunidade": lambda cfg: SegueOportunidade(cfg.temperature_min),
    "plataforma": lambda cfg: Plataforma(),
}

__all__ = [
    "BEHAVIORS",
    "Action",
    "DriverBehavior",
    "DriversConfig",
    "GoTo",
    "Observation",
    "Parado",
    "Plataforma",
    "PlatformConfig",
    "SegueDemanda",
    "SegueOportunidade",
    "Stay",
    "ZoneGrid",
    "ZoneMediator",
    "ZoneView",
    "allocate_slots",
    "expected_times",
    "logit_choice",
]
