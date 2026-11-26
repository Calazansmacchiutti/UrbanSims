"""Perfis de serviço (M1.3, DECISOES.md): uma plataforma, três tipos de cliente.

Cada perfil é configuração, não código: a mesma meta de serviço (SLA) é testada pelo mesmo
FleetSizer. Os valores das metas são PROPOSTAS (DECISOES.md) e ainda precisam ser validados.

Um perfil pode exigir módulos que ainda não existem (pooling, recarga). Nesse caso o FleetSizer
se recusa a reportar N* para ele, em vez de entregar um número sem a parte que domina o resultado.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Módulos já implementados. O FleetSizer compara com ServiceProfile.requires.
IMPLEMENTED: frozenset[str] = frozenset({"despacho"})


@dataclass(frozen=True)
class SLA:
    p90_wait_max_min: float  # espera p90 (pedido -> embarque) máxima, min
    abandon_max: float  # fração máxima de desistências
    utilization_min: float | None = None  # só a locadora: o carro comprado precisa rodar

    def violations(self, kpis: dict[str, float]) -> list[str]:
        """Metas violadas por um conjunto de KPIs (médias das réplicas). Lista vazia = cumpre."""
        out = []
        p90 = kpis["p90_wait_min"]
        if not p90 <= self.p90_wait_max_min:  # NaN (ninguém embarcou) também viola
            out.append(f"espera p90 {p90:.2f} > {self.p90_wait_max_min} min")
        if not kpis["abandon_rate"] <= self.abandon_max:
            out.append(f"abandono {kpis['abandon_rate']:.1%} > {self.abandon_max:.0%}")
        if self.utilization_min is not None and not kpis["utilization"] >= self.utilization_min:
            out.append(f"utilização {kpis['utilization']:.1%} < {self.utilization_min:.0%}")
        return out

    def meets(self, kpis: dict[str, float]) -> bool:
        return not self.violations(kpis)

    def as_viewer_dict(self) -> dict[str, float]:
        return {"p90_wait_min": self.p90_wait_max_min, "abandon_rate": self.abandon_max}


@dataclass(frozen=True)
class ServiceProfile:
    name: str
    client: str
    question: str
    sla: SLA
    unit: str  # unidade em que N* é reportado
    requires: tuple[str, ...] = field(default_factory=tuple)

    def missing(self) -> list[str]:
        return [r for r in self.requires if r not in IMPLEMENTED]


PROFILES: dict[str, ServiceProfile] = {
    "ride_hailing": ServiceProfile(
        name="ride_hailing",
        client="Plataformas de corrida por aplicativo",
        question="Quantos motoristas ativos são necessários na janela de pico",
        sla=SLA(p90_wait_max_min=7.0, abandon_max=0.05),
        unit="motoristas ativos na janela",
        requires=("despacho",),
    ),
    "transporte_sob_demanda": ServiceProfile(
        name="transporte_sob_demanda",
        client="Prefeituras e operadoras de transporte público sob demanda",
        question="Quantas vans contratar por zona e horário",
        sla=SLA(p90_wait_max_min=15.0, abandon_max=0.10),
        unit="veículos-hora contratados",
        requires=("despacho", "pooling (M2.4)"),
    ),
    "locadora": ServiceProfile(
        name="locadora",
        client="Locadoras que alugam carros a motoristas de aplicativo",
        question="Quantos carros comprar, quantos elétricos e quantos carregadores",
        sla=SLA(p90_wait_max_min=7.0, abandon_max=0.05, utilization_min=0.60),
        unit="carros comprados",
        requires=("despacho", "energia e recarga (M3.2)"),
    ),
}


def get_profile(name: str) -> ServiceProfile:
    try:
        return PROFILES[name]
    except KeyError:
        raise ValueError(f"perfil desconhecido '{name}'; opções: {', '.join(PROFILES)}") from None
