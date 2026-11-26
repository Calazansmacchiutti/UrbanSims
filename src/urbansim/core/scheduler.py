"""DecisionScheduler (M0.6): decide *quando* a política é chamada.

Três modos (inspirados no OpenHail, sem depender dele):
- ON_EVENT: a cada evento relevante (pedido chega, veículo fica livre);
- PERIODIC: a cada ``interval`` minutos (despacho em lote);
- SELF_SCHEDULED: a própria política devolve o próximo instante de decisão.

O motor só avisa os eventos; o agendador decide se chama a política. É sobre essa
camada que o ambiente de RL semi-Markov (M6.1) vai se apoiar.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum

import simpy


class DecisionTiming(Enum):
    ON_EVENT = "on_event"
    PERIODIC = "periodic"
    SELF_SCHEDULED = "self"


class DecisionScheduler:
    def __init__(
        self,
        env: simpy.Environment,
        timing: DecisionTiming,
        decide: Callable[[], float | None],
        interval: float | None = None,
        first_at: float = 0.0,
    ) -> None:
        """``decide`` executa uma decisão e devolve o próximo instante (só no modo SELF_SCHEDULED)."""
        if timing is DecisionTiming.PERIODIC and not (interval and interval > 0):
            raise ValueError("modo PERIODIC exige interval > 0")
        self.env = env
        self.timing = timing
        self.interval = interval
        self.first_at = first_at
        self._decide = decide
        self.decision_times: list[float] = []

    def start(self) -> None:
        if self.timing is DecisionTiming.PERIODIC:
            self.env.process(self._periodic())
        elif self.timing is DecisionTiming.SELF_SCHEDULED:
            self.env.process(self._self_scheduled())

    def notify(self) -> None:
        """Chamado pelo motor quando um pedido chega ou um veículo fica livre."""
        if self.timing is DecisionTiming.ON_EVENT:
            self._run()

    def _run(self) -> float | None:
        self.decision_times.append(self.env.now)
        return self._decide()

    def _periodic(self):
        while True:
            yield self.env.timeout(self.interval)
            self._run()

    def _self_scheduled(self):
        yield self.env.timeout(self.first_at)
        while True:
            nxt = self._run()
            if nxt is None:
                return
            if nxt <= self.env.now:
                raise ValueError(f"a política pediu a próxima decisão em {nxt}, que não está no futuro")
            yield self.env.timeout(nxt - self.env.now)
