"""Condição de contorno de uma região aberta (E45d, PLANO §28).

A região é um volume de controle. Dentro dela, o motor simula cada carro. Na borda, só interessa o fluxo, e o motor
não sabe de onde ele vem (TLC em Nova York, um modelo estrutural numa cidade sem viagens, §28.8):

- **nascimentos**: um carro aparece livre num nó, numa hora. É um carro que chegou com passageiro de fora e acabou
  de desembarcar (``occupied``) ou um que entrou vazio por um portão (``empty``). Não tem identidade anterior;
- **pedidos de saída**: pedidos cujo destino é um portão. O carro busca e leva o passageiro normalmente, e no portão
  sai da frota e não volta a ser despachado.

Conservação: em qualquer instante, carros presentes = frota inicial + nascidos − saídos.
"""

from __future__ import annotations

from dataclasses import dataclass, field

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
class BoundaryFlows:
    births: tuple[Birth, ...] = ()
    exit_requests: frozenset[int] = field(default_factory=frozenset)  # ids de pedidos que terminam num portão
    gates: tuple[Location, ...] = ()  # só para o registro; o motor não precisa deles

    def __post_init__(self) -> None:
        object.__setattr__(self, "births", tuple(sorted(self.births, key=lambda b: b.t)))
