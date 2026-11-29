"""Condição de contorno de uma região aberta (E45d, PLANO §28).

A região é um volume de controle. Dentro dela, o motor simula cada carro. Na borda, só interessa o fluxo, e o motor
não sabe de onde ele vem (TLC em Nova York, um modelo estrutural numa cidade sem viagens, §28.8):

- **nascimentos**: um carro aparece livre num nó, numa hora. É um carro que chegou com passageiro de fora e acabou
  de desembarcar (``occupied``) ou um que entrou vazio por um portão (``empty``). Não tem identidade anterior;
- **pedidos de saída**: pedidos cujo destino é um portão. O carro busca e leva o passageiro normalmente, e no portão
  sai da frota e não volta a ser despachado.

Conservação: em qualquer instante, carros presentes = frota inicial + nascidos − saídos.

**Lei de oferta** (E46, PLANO §29.3), opcional: motoristas que ligam e desligam o aplicativo dentro da região.

- entrada: taxa λ₀ · exp(ε · (W̄ − W_ref) / W_ref), em que W̄ é a espera média dos embarques dos últimos τ_w
  minutos. O carro nasce na origem de um pedido sorteado entre os da última hora;
- saída: um carro livre parado há mais de θ minutos desliga com risco μ por minuto.

Os nascidos pela lei entram no log como ``logon``; os que desligam saem com pedido ``None``.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np

from urbansim.world.network import Location

KINDS = ("occupied", "empty")


@dataclass(frozen=True)
class Birth:
    t: float
    node: Location
    kind: str  # occupied ou empty

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"nascimento de tipo desconhecido: {self.kind}")
        if self.t < 0:
            raise ValueError("nascimento antes do início da simulação")


@dataclass(frozen=True)
class SupplyLaw:
    lambda0_per_min: float  # entrada na espera de referência; fechada pela conservação fora do motor
    w_ref_min: float  # aprendido
    elasticity: float  # ε, aprendido; 0 = entrada constante
    tau_w_min: float = 10.0  # estrutural (§29.3)
    idle_theta_min: float = 20.0  # estrutural
    logoff_hazard_per_min: float = 1 / 30  # estrutural
    max_multiplier: float = 50.0  # proteção numérica: teto de λ_on / λ₀
    step_min: float = 0.25  # passo do sorteio (entrada Poisson por passo, saída Bernoulli por passo)
    origin_window_min: float = 60.0  # pedidos que o motorista "vê" para escolher onde ligar

    def __post_init__(self) -> None:
        if self.lambda0_per_min < 0 or self.elasticity < 0 or self.logoff_hazard_per_min < 0:
            raise ValueError("taxas e elasticidade não podem ser negativas")
        if self.w_ref_min <= 0 or self.tau_w_min <= 0 or self.step_min <= 0 or self.max_multiplier < 1:
            raise ValueError("parâmetro da lei de oferta fora do domínio")

    def rate(self, w_bar: float) -> float:
        """Taxa de entrada (carros por minuto) dada a espera recente."""
        x = self.elasticity * (w_bar - self.w_ref_min) / self.w_ref_min
        return self.lambda0_per_min * min(self.max_multiplier, float(np.exp(min(x, 50.0))))

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class BoundaryFlows:
    births: tuple[Birth, ...] = ()
    exit_requests: frozenset[int] = field(default_factory=frozenset)  # ids de pedidos que terminam num portão
    gates: tuple[Location, ...] = ()  # só para o registro; o motor não precisa deles
    supply: SupplyLaw | None = None  # E46: lei de oferta; None = só a agenda de nascimentos

    def __post_init__(self) -> None:
        object.__setattr__(self, "births", tuple(sorted(self.births, key=lambda b: b.t)))
