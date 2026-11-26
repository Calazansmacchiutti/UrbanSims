"""Aquecimento (M0.1): onde começa a medição.

MSER-5 (White 1997; White, Cobb e Spratt 2000): agrupa a série em médias de lotes de 5
observações e escolhe o corte d que minimiza o erro-padrão da média restante,
MSER(d) = Σ (Z_i − Z̄_d)² / (m − d)², com d limitado à primeira metade da série.

Vale só para regime estacionário. Com janela de pico (D4), o aquecimento é fixo e o
MSER-5 não é usado.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from urbansim.core.eventlog import EventLog


def mser(series: Sequence[float], batch: int = 5) -> int:
    """Índice (em observações da série original) onde a medição deve começar."""
    x = np.asarray(series, dtype=float)
    m = len(x) // batch
    if m < 4:
        return 0
    z = x[: m * batch].reshape(m, batch).mean(axis=1)
    best_d, best = 0, np.inf
    for d in range(m // 2 + 1):
        rest = z[d:]
        stat = ((rest - rest.mean()) ** 2).sum() / len(rest) ** 2
        if stat < best:
            best_d, best = d, stat
    return best_d * batch


def mser5_warmup_min(log: EventLog) -> float:
    """Aquecimento em minutos, detectado na série de veículos ocupados amostrada por minuto."""
    if not log.samples:
        return 0.0
    times = [t for t, _, _ in log.samples]
    busy = [b for _, b, _ in log.samples]
    return float(times[mser(busy)])


def resolve_window(scenario, log: EventLog) -> tuple[float, float]:
    """Janela de medição do cenário: a definida no arquivo ou [MSER-5, horizonte]."""
    fixed = scenario.fixed_window()
    if fixed is not None:
        return fixed
    return mser5_warmup_min(log), log.horizon
