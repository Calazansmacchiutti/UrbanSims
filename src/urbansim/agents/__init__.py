"""Agentes (PLANO §6, MULTIAGENTE.md): motoristas que decidem e a zona mediadora."""

from urbansim.agents.behavior import Action, DriverBehavior, GoTo, Observation, Parado, Stay, ZoneView
from urbansim.agents.mediator import DriversConfig, ZoneMediator
from urbansim.agents.zones import ZoneGrid

# Nome no YAML -> fábrica que recebe o DriversConfig.
BEHAVIORS = {
    "parado": lambda cfg: Parado(),
}

__all__ = [
    "BEHAVIORS",
    "Action",
    "DriverBehavior",
    "DriversConfig",
    "GoTo",
    "Observation",
    "Parado",
    "Stay",
    "ZoneGrid",
    "ZoneMediator",
    "ZoneView",
]
