"""Cenário em YAML, validado por pydantic (D6).

O arquivo é lido com ``yaml.safe_load`` e validado com campos estritos: campo desconhecido
ou tipo errado é erro, não conversão silenciosa. Horários usam o formato "HH:MM" entre aspas,
contados a partir do início da simulação; um ``7:30`` sem aspas vira o inteiro 450 no YAML 1.1
e é rejeitado.

Unidades: minutos, km, km/h, pedidos por hora.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from urbansim.agents.mediator import DEMAND_VIEWS, DriversConfig, PlatformConfig
from urbansim.config import SimConfig
from urbansim.policies.dispatch import BatchHungarianPolicy, NearestVehiclePolicy
from urbansim.policies.dispatch.base import DispatchPolicy

HHMM = Annotated[str, StringConstraints(pattern=r"^\d{1,3}:[0-5]\d$")]


def hhmm_to_min(value: str) -> float:
    h, m = re.fullmatch(r"(\d{1,3}):(\d{2})", value).groups()
    return int(h) * 60.0 + int(m)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class FrictionSpec(_Strict):
    """Atrito aprendido no E44 (E45a, PLANO §27): o modelo e o período do dia."""

    model: str = "conjunto5"
    period: Literal["madrugada", "manha", "meio_dia", "tarde", "noite"]


class BoardingSpec(_Strict):
    """Embarque sorteado por local (E45b, PLANO §27.5)."""

    model: str = "lyft_t4b"
    period: Literal["madrugada", "manha", "meio_dia", "tarde", "noite"]


class StopsSpec(_Strict):
    """Paradas no embarque e no desembarque (E45b). O desembarque é hipótese de cenário: a TLC não o mede."""

    boarding: BoardingSpec | None = None
    alighting_min: float = Field(0.0, ge=0)


class AcceptSpec(_Strict):
    """Atraso de aceite (E45c, PLANO §27.7): o valor estimado de um período, ou um valor de hipótese."""

    period: Literal["madrugada", "manha", "meio_dia", "tarde", "noite"] | None = None
    delay_min: float | None = Field(None, ge=0)

    @model_validator(mode="after")
    def _one_source(self):
        if (self.period is None) == (self.delay_min is None):
            raise ValueError("accept precisa de period (valor estimado) ou de delay_min (hipótese), não dos dois")
        return self

    def value(self) -> float:
        if self.delay_min is not None:
            return self.delay_min
        from urbansim.world.stops import accept_delay

        return accept_delay(self.period)


class NetworkSpec(_Strict):
    """Grade sintética, ou uma versão da rede real (``kind: osm``, PLANO §14): município e id da versão."""

    kind: Literal["grid", "osm"] = "grid"
    size: int = Field(10, ge=2)
    cell_km: float = Field(1.0, gt=0)
    speed_kmh: float = Field(25.0, gt=0)
    place: str | None = None  # osm: município (slug em networks/)
    version: str | None = None  # osm: id da versão (12 dígitos do sha256 do conteúdo)
    speed_factor: float = Field(1.0, gt=0)  # osm: multiplica a velocidade do OSM (calibração, A4)
    friction: FrictionSpec | None = None  # osm: atrito aprendido em vez do fator único (E45a)

    @model_validator(mode="after")
    def _osm_needs_version(self):
        if self.kind == "osm" and (self.place is None or self.version is None):
            raise ValueError("network.kind osm precisa de place e version (veja urbansim network list)")
        if self.friction is not None:
            if self.kind != "osm":
                raise ValueError("network.friction só vale para a rede real (kind osm)")
            if self.speed_factor != 1.0:
                raise ValueError("com network.friction, speed_factor tem de ser 1: o modelo já carrega a escala")
        return self


class FleetSpec(_Strict):
    n_vehicles: int = Field(50, ge=1)


class CoxSpec(_Strict):
    """Processo de Cox log-gaussiano (PLANO §18). cv = 0 desliga."""

    cv: float = Field(0.0, ge=0)
    tau_min: float = Field(0.0, ge=0)
    step_min: float = Field(1.0, gt=0)


class DemandSpec(_Strict):
    per_hour: float = Field(120.0, gt=0)
    profile: tuple[float, ...] = (0.6, 1.0, 1.4, 1.0)
    patience_min: float | None = Field(10.0, gt=0)
    center_path: tuple[tuple[float, float], ...] | None = None  # centro (x, y) em nós, um por hora
    cox: CoxSpec = CoxSpec()  # rajadas: oscilação aleatória da taxa

    @field_validator("center_path")
    @classmethod
    def _path_has_points(cls, v):
        if v is not None and len(v) < 1:
            raise ValueError("center_path precisa de ao menos um ponto")
        return v

    @field_validator("profile")
    @classmethod
    def _profile_positive(cls, v: tuple[float, ...]) -> tuple[float, ...]:
        if not v or any(x < 0 for x in v) or max(v) <= 0:
            raise ValueError("o perfil precisa de ao menos um multiplicador positivo e nenhum negativo")
        return v


class ServiceSpec(_Strict):
    """Modo de teste: 'travel' usa a rede; 'exponential' vira fila M/M/c (verificação V1)."""

    kind: Literal["travel", "exponential"] = "travel"
    mean_min: float | None = Field(None, gt=0)

    @model_validator(mode="after")
    def _mean_when_exponential(self) -> ServiceSpec:
        if (self.kind == "exponential") != (self.mean_min is not None):
            raise ValueError("mean_min é obrigatório com kind 'exponential' e proibido com 'travel'")
        return self


class DispatchSpec(_Strict):
    policy: Literal["nearest", "batch"] = "nearest"
    interval_min: float | None = Field(None, gt=0)
    max_pickup_min: float | None = Field(None, gt=0)

    @model_validator(mode="after")
    def _batch_fields(self) -> DispatchSpec:
        if self.policy == "nearest" and self.interval_min is not None:
            raise ValueError("interval_min só vale para a política 'batch'")
        return self

    def factory(self):
        if self.policy == "nearest":
            if self.max_pickup_min is None:
                return NearestVehiclePolicy
            return lambda: NearestVehiclePolicy(max_pickup_min=self.max_pickup_min)
        interval = self.interval_min if self.interval_min is not None else 1.0
        return lambda: BatchHungarianPolicy(batch_interval=interval, max_pickup_min=self.max_pickup_min)


class PlatformSpec(_Strict):
    """Componentes da plataforma v2 (PLANO §8). Os padrões reproduzem a E15."""

    count_incoming: bool = False
    target_exponent: float = Field(1.0, gt=0)
    max_travel_min: float | None = Field(None, gt=0)


class DriversSpec(_Strict):
    """Motoristas como agentes (PLANO §6). ``parado`` é o comportamento de antes da E11."""

    behavior: str = "parado"
    zone_km: float = Field(1.5, gt=0)
    memory_min: float = Field(15.0, gt=0)
    round_min: float = Field(0.5, gt=0)
    reconsider_min: float = Field(5.0, gt=0)
    temperature_min: float = Field(2.0, gt=0)
    demand_view: str = "memoria"
    horizon_min: float = Field(10.0, gt=0)
    recency_tau_min: float = Field(15.0, gt=0)
    platform: PlatformSpec = PlatformSpec()
    reject_pickup_min: tuple[float, float] | None = (
        None  # D2: limite de busca de cada motorista, [lo, hi] min
    )

    @field_validator("demand_view")
    @classmethod
    def _known_view(cls, v: str) -> str:
        if v not in DEMAND_VIEWS:
            raise ValueError(f"demand_view desconhecida '{v}'; opções: {', '.join(DEMAND_VIEWS)}")
        return v

    @field_validator("behavior")
    @classmethod
    def _known_behavior(cls, v: str) -> str:
        from urbansim.agents import BEHAVIORS

        if v not in BEHAVIORS:
            raise ValueError(f"comportamento desconhecido '{v}'; opções: {', '.join(BEHAVIORS)}")
        return v

    def config(self) -> DriversConfig:
        d = self.model_dump()
        return DriversConfig(**{**d, "platform": PlatformConfig(**d["platform"])})


class WindowSpec(_Strict):
    start: HHMM
    end: HHMM


class WarmupSpec(_Strict):
    method: Literal["mser5", "fixed"] = "mser5"
    min: float = Field(60.0, ge=0)


class MeasurementSpec(_Strict):
    """Janela de medição. Com ``window`` (pico, D4) o aquecimento é fixo e precisa caber antes dela."""

    window: WindowSpec | None = None
    warmup: WarmupSpec = WarmupSpec()


class Scenario(_Strict):
    name: str
    seed: int = Field(0, ge=0)
    horizon_min: float = Field(240.0, gt=0)
    network: NetworkSpec = NetworkSpec()
    fleet: FleetSpec = FleetSpec()
    demand: DemandSpec = DemandSpec()
    service: ServiceSpec = ServiceSpec()
    dispatch: DispatchSpec = DispatchSpec()
    drivers: DriversSpec = DriversSpec()
    measurement: MeasurementSpec = MeasurementSpec()
    stops: StopsSpec | None = None
    accept: AcceptSpec | None = None

    @model_validator(mode="after")
    def _window_inside_horizon(self) -> Scenario:
        if (self.stops is not None or self.accept is not None) and self.service.mean_min is not None:
            raise ValueError("stops e accept não valem no modo de teste M/M/c (service.mean_min)")
        w = self.measurement.window
        if w is not None:
            start, end = hhmm_to_min(w.start), hhmm_to_min(w.end)
            if not start < end <= self.horizon_min:
                raise ValueError(f"janela {w.start}–{w.end} precisa ter início < fim ≤ horizonte")
            if self.measurement.warmup.method != "fixed":
                raise ValueError("com janela de pico o aquecimento é 'fixed' (MSER-5 supõe estacionariedade)")
            if start < self.measurement.warmup.min:
                raise ValueError("o aquecimento fixo precisa caber antes do início da janela")
        elif self.measurement.warmup.min >= self.horizon_min:
            raise ValueError("aquecimento maior que o horizonte")
        return self

    # --- conversões --------------------------------------------------------

    def to_config(self, n_vehicles: int | None = None, seed: int | None = None) -> SimConfig:
        return SimConfig(
            grid_size=self.network.size,
            cell_km=self.network.cell_km,
            speed_kmh=self.network.speed_kmh,
            n_vehicles=self.fleet.n_vehicles if n_vehicles is None else n_vehicles,
            horizon_min=self.horizon_min,
            demand_per_hour=self.demand.per_hour,
            demand_profile=self.demand.profile,
            patience_min=self.demand.patience_min,
            center_path=self.demand.center_path,
            cox_cv=self.demand.cox.cv,
            cox_tau_min=self.demand.cox.tau_min,
            cox_step_min=self.demand.cox.step_min,
            road_place=self.network.place if self.network.kind == "osm" else None,
            road_version=self.network.version if self.network.kind == "osm" else None,
            road_speed_factor=self.network.speed_factor,
            road_friction=self.network.friction.model if self.network.friction else None,
            road_friction_period=self.network.friction.period if self.network.friction else None,
            service_mean_min=self.service.mean_min,
            boarding_model=self.stops.boarding.model if self.stops and self.stops.boarding else None,
            boarding_period=self.stops.boarding.period if self.stops and self.stops.boarding else None,
            alighting_min=self.stops.alighting_min if self.stops else 0.0,
            accept_delay_min=self.accept.value() if self.accept else 0.0,
            seed=self.seed if seed is None else seed,
        )

    def policy(self) -> DispatchPolicy:
        return self.dispatch.factory()()

    def simulation(self, n_vehicles: int | None = None, seed: int | None = None, behavior: str | None = None):
        """Monta a simulação de uma réplica. ``behavior`` troca o comportamento dos motoristas."""
        from urbansim.core.engine import Simulation

        drivers = self.drivers.config()
        if behavior is not None:
            drivers = replace(drivers, behavior=behavior)
        return Simulation(self.to_config(n_vehicles=n_vehicles, seed=seed), self.policy(), drivers=drivers)

    def fixed_window(self) -> tuple[float, float] | None:
        """Janela de medição definida no arquivo, ou None se ela depende do aquecimento detectado."""
        w = self.measurement.window
        if w is not None:
            return hhmm_to_min(w.start), hhmm_to_min(w.end)
        if self.measurement.warmup.method == "fixed":
            return self.measurement.warmup.min, self.horizon_min
        return None


@dataclass(frozen=True)
class ScenarioError(Exception):
    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


def load_scenario(path: str | Path) -> Scenario:
    text = Path(path).read_text(encoding="utf-8")
    return parse_scenario(text, source=str(path))


def parse_scenario(text: str, source: str = "<texto>") -> Scenario:
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ScenarioError(source, "o cenário precisa ser um mapeamento YAML")
    _lists_to_tuples(data)
    return Scenario.model_validate(data)


def _lists_to_tuples(d: dict) -> None:
    # YAML só tem listas; o modo estrito do pydantic exige tupla para campos tuple.
    for k, v in d.items():
        if isinstance(v, dict):
            _lists_to_tuples(v)
        elif isinstance(v, list):
            d[k] = tuple(tuple(x) if isinstance(x, list) else x for x in v)
