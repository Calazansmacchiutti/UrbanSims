"""Modelo 1 do E44: tempo de viagem pela soma do caminho, com ponto fixo (PLANO §21.3).

Por período h, para cada par de zonas (o, d): K pares de cruzamentos sorteados, o caminho mais curto de cada um
pelos custos atuais, e a média das características desses caminhos (``paths.COLUMNS``). O alvo é a média
aparada do ``trip_time`` da célula. O modelo

    y = X · θ_h + a_h

é linear nos parâmetros com o caminho fixo; ajusta-se por mínimos quadrados com limites (``lsq_linear``),
pesando cada célula pelo número de viagens (limitado a ``W_CAP``), e repete-se com os caminhos recalculados até
θ mudar menos de 1% (no máximo 8 voltas).

Níveis da ablação (quais colunas entram e de onde vem o semáforo):

- 0: afim no km do caminho (rota pela velocidade do OSM, sem ponto fixo);
- 1: km por classe de via;
- 2: + cruzamentos e conversões (sem semáforo: todo cruzamento conta como sem semáforo);
- 3: + semáforo da tag do OSM;
- 4: + semáforo completado pelo classificador (``p_signal`` dado de fora).

Limites só físicos no ajuste (ritmo ≥ 0,5 min/km, isto é, no máximo 120 km/h; custos ≥ 0). Os limites de
plausibilidade do §21.3 são **conferidos** depois, não impostos.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import lsq_linear

from urbansim.learn import paths as P

W_CAP = 500
MIN_PACE = 0.5  # min/km
MAX_ITER = 8
TOL = 0.01

# Cada nível é uma lista de grupos; as colunas de um grupo dividem um único coeficiente.
_KM = tuple((c,) for c in P.COLUMNS[:4])
LEVEL_GROUPS = {
    0: (P.COLUMNS[:4],),  # afim: um ritmo só para todo km
    1: _KM,
    2: (*_KM, ("cruz_igual",), ("cruz_menor",), ("conv_cruzando",)),
    3: (*_KM, ("semaforo",), ("cruz_igual",), ("cruz_menor",), ("conv_cruzando",)),
    4: (*_KM, ("semaforo",), ("cruz_igual",), ("cruz_menor",), ("conv_cruzando",)),
    # 3f e 4f: a regra do §21.3 para parâmetro fora do limite: os dois cruzamentos sem semáforo fundidos
    6: (*_KM, ("semaforo",), ("cruz_igual", "cruz_menor"), ("conv_cruzando",)),
    7: (*_KM, ("semaforo",), ("cruz_igual", "cruz_menor"), ("conv_cruzando",)),
}
LEVEL_NAMES = {0: "0", 1: "1", 2: "2", 3: "3", 4: "4", 6: "3f", 7: "4f"}
LEVEL_COLUMNS = {lv: tuple(c for g in gs for c in g) for lv, gs in LEVEL_GROUPS.items()}

# limites de plausibilidade registrados no §21.3 (s = segundos, kmh = velocidade em movimento)
PLAUSIBLE = {
    "semaforo": (3, 40),
    "cruz_igual": (2, 20),
    "cruz_menor": (0, 8),
    "conv_cruzando": (0, 30),
    "speed_kmh": (8, 60),
}


def osm_speed_theta(net) -> np.ndarray:
    """Ritmo inicial por classe (min/km) da velocidade mediana do OSM em cada classe; custos de nó zero."""
    a = net.arrays
    cls = np.array([P.class_of(P.rank_of(h)) for h in a["edge_highway"]])
    th = np.zeros(len(P.COLUMNS))
    for c in range(4):
        sp = a["edge_speed_kmh"][cls == c]
        th[c] = 60.0 / float(np.median(sp)) if len(sp) else 60.0 / 30.0
    return th


@dataclass
class Fit:
    level: int
    period: int
    theta: np.ndarray  # na ordem de paths.COLUMNS (zeros no que o nível não usa)
    intercept: float
    iterations: int
    history: list = field(default_factory=list)
    route: np.ndarray | None = None  # só no nível 0: a rota é pela velocidade do OSM, não por θ

    def route_theta(self) -> np.ndarray:
        return self.theta if self.route is None else self.route

    def as_dict(self) -> dict:
        d = {
            "level": self.level,
            "period": self.period,
            "intercept_min": round(self.intercept, 4),
            "iterations": self.iterations,
            "theta": {c: round(float(t), 5) for c, t in zip(P.COLUMNS, self.theta, strict=True)},
            "theta_full": [float(t) for t in self.theta],
            "intercept_full": float(self.intercept),
            "route_full": None if self.route is None else [float(t) for t in self.route],
            "history": self.history,
        }
        d["readable"] = readable(self.theta, self.intercept)
        return d


def fit_from_dict(d: dict) -> Fit:
    route = d.get("route_full")
    return Fit(
        int(d["level"]),
        int(d["period"]),
        np.array(d["theta_full"]),
        float(d["intercept_full"]),
        int(d["iterations"]),
        [],
        None if route is None else np.array(route),
    )


def readable(theta: np.ndarray, intercept: float) -> dict:
    """θ em unidades de leitura: km/h por classe, segundos por evento, minutos fixos."""
    out = {}
    for i, c in enumerate(P.CLASSES):
        out[f"v_{c}_kmh"] = round(60.0 / theta[i], 1) if theta[i] > 0 else None
    for c in ("semaforo", "cruz_igual", "cruz_menor", "conv_cruzando"):
        out[f"{c}_s"] = round(float(theta[P.COLUMNS.index(c)]) * 60.0, 1)
    out["fixo_min"] = round(float(intercept), 2)
    return out


def plausibility(theta: np.ndarray, level: int, used_km=None) -> dict:
    """Confere cada parâmetro do nível contra os limites do §21.3. ``used_km``: km da amostra por classe."""
    r = readable(theta, 0.0)
    out = {}
    for g in LEVEL_GROUPS[level]:
        if g[0] not in ("semaforo", "cruz_igual", "cruz_menor", "conv_cruzando"):
            continue
        lo = min(PLAUSIBLE[c][0] for c in g)
        hi = max(PLAUSIBLE[c][1] for c in g)
        sec = r[f"{g[0]}_s"]
        out["+".join(g)] = {"s": sec, "ok": lo <= sec <= hi, "range": [lo, hi]}
    lo, hi = PLAUSIBLE["speed_kmh"]
    for i, c in enumerate(P.CLASSES):
        if level == 0 or (used_km is not None and used_km[i] < 1.0):
            continue
        v = r[f"v_{c}_kmh"]
        out[f"v_{c}"] = {"kmh": v, "ok": v is not None and lo <= v <= hi}
    out["all_ok"] = all(x["ok"] for x in out.values() if isinstance(x, dict))
    return out


class PairDesign:
    """Pares de zonas → amostra de pares de cruzamentos, e a média das características por par."""

    def __init__(self, tg: P.TurnGraph, sampled: dict[int, np.ndarray], pairs: np.ndarray) -> None:
        self.tg = tg
        self.pairs = np.asarray(pairs, dtype=int)  # (n_pares, 2): pu, do
        k = len(next(iter(sampled.values())))
        self.k = k
        self.o = np.concatenate([sampled[int(a)] for a, _ in self.pairs])
        self.d = np.concatenate([sampled[int(b)] for _, b in self.pairs])
        self.index = {(int(a), int(b)): i for i, (a, b) in enumerate(self.pairs)}
        self._memo: dict[bytes, np.ndarray] = {}

    def features(self, theta: np.ndarray) -> np.ndarray:
        key = np.asarray(theta, dtype=float).round(10).tobytes()
        if key not in self._memo:
            X = self.tg.path_features(theta, self.o, self.d)
            if len(self._memo) >= 8:
                self._memo.pop(next(iter(self._memo)))
            self._memo[key] = X.reshape(len(self.pairs), self.k, -1).mean(axis=1)
        return self._memo[key]

    def rows(self, cells) -> np.ndarray:
        return np.array([self.index[(int(a), int(b))] for a, b in zip(cells["pu"], cells["do"], strict=True)])


def design_matrix(Xpair: np.ndarray, level: int) -> np.ndarray:
    return np.column_stack(
        [Xpair[:, [P.COLUMNS.index(c) for c in g]].sum(axis=1) for g in LEVEL_GROUPS[level]]
    )


def group_coef(theta: np.ndarray, level: int) -> np.ndarray:
    return np.array([theta[P.COLUMNS.index(g[0])] for g in LEVEL_GROUPS[level]])


def _solve(Z: np.ndarray, y: np.ndarray, w: np.ndarray, level: int) -> tuple[np.ndarray, float]:
    """Mínimos quadrados ponderados com limites; devolve (coeficientes das colunas do nível, intercepto)."""
    sw = np.sqrt(w)
    M = np.column_stack([Z, np.ones(len(y))]) * sw[:, None]
    ncol = Z.shape[1]
    lo = np.zeros(ncol + 1)
    for i, g in enumerate(LEVEL_GROUPS[level]):
        if g[0].startswith("km_"):
            lo[i] = MIN_PACE
    lo[-1] = -np.inf  # o intercepto pode ser negativo (a reta da TLC tem custo fixo, mas não se impõe)
    res = lsq_linear(M, y * sw, bounds=(lo, np.full(ncol + 1, np.inf)), method="bvls")
    return res.x[:-1], float(res.x[-1])


def _to_theta(coef: np.ndarray, level: int) -> np.ndarray:
    th = np.zeros(len(P.COLUMNS))
    for g, val in zip(LEVEL_GROUPS[level], coef, strict=True):
        for c in g:
            th[P.COLUMNS.index(c)] = val
    return th


def fit_period(design: PairDesign, cells, level: int, period: int, theta0: np.ndarray) -> Fit:
    """Ajusta um nível num período. ``cells``: as células de treino desse período (com ``tmean`` e ``n``)."""
    rows = design.rows(cells)
    y = cells["tmean"].to_numpy(float)
    w = np.minimum(cells["n"].to_numpy(float), W_CAP)
    route = theta0.copy()
    history = []
    if level == 0:
        Xp = design.features(route)
        coef, a = _solve(design_matrix(Xp, 0)[rows], y, w, 0)
        # o afim usa a rota pela velocidade do OSM: guarda θ de rota separado do b do km
        return Fit(0, period, _to_theta(coef, 0), a, 1, [], route)
    # O ponto fixo não é único: ritmo da avenida e semáforo se confundem, e a rota muda com θ. Por isso parte de
    # dois pontos (o ritmo do OSM sem custo de nó, e o mesmo ritmo com custos de nó no meio dos limites do
    # §21.3) e fica com o de menor erro quadrático no treino, medido com as rotas do próprio θ final.
    mid = route.copy()
    mid[4:] = np.array([15.0, 6.0, 2.0, 8.0]) / 60.0
    best = None
    for start_name, start in (("osm", route), ("meio", mid)):
        theta = start.copy()
        mask = np.zeros(len(P.COLUMNS), bool)
        mask[[P.COLUMNS.index(c) for c in LEVEL_COLUMNS[level]]] = True
        theta[~mask] = 0.0
        hist = []
        for it in range(1, MAX_ITER + 1):
            Xp = design.features(theta)
            coef, a = _solve(design_matrix(Xp, level)[rows], y, w, level)
            new = _to_theta(coef, level)
            change = float(np.max(np.abs(new - theta) / np.maximum(np.abs(theta), 1e-3)))
            hist.append({"start": start_name, "iter": it, "max_rel_change": round(change, 4)})
            theta = new if it < 3 else 0.5 * (theta + new)  # amortece a oscilação entre rotas
            if change < TOL:
                break
        Xp = design.features(theta)
        coef, a = _solve(design_matrix(Xp, level)[rows], y, w, level)
        theta = _to_theta(coef, level)
        sse = float(np.sum(w * (design_matrix(Xp, level)[rows] @ coef + a - y) ** 2) / w.sum())
        hist.append({"start": start_name, "final_mse": round(sse, 4)})
        history += hist
        if best is None or sse < best[0]:
            best = (sse, theta, a, it)
    _, theta, a, it = best
    return Fit(level, period, theta, a, it, history)


def predict(design: PairDesign, fit: Fit, cells) -> np.ndarray:
    Xp = design.features(fit.route_theta())
    Z = design_matrix(Xp, fit.level)
    return (Z @ group_coef(fit.theta, fit.level))[design.rows(cells)] + fit.intercept


def single_factor_predict(design: PairDesign, theta_osm: np.ndarray, train, test) -> np.ndarray:
    """Controle: o fator único de hoje, tempo de fluxo livre (OSM) / f, com f = mediana(livre / observado)."""
    free = design.features(theta_osm) @ theta_osm
    f = float(np.median(free[design.rows(train)] / train["tmean"].to_numpy(float)))
    return free[design.rows(test)] / f, f


def errors(pred: np.ndarray, cells, short_km: float = 2.0) -> dict:
    """Erro relativo mediano contra a média aparada (alvo do ajuste) e contra a mediana, e viés nas curtas."""
    out = {}
    for stat in ("tmean", "tmed"):
        obs = cells[stat].to_numpy(float)
        rel = pred / obs - 1.0
        short = cells["km_med"].to_numpy(float) < short_km
        out[stat] = {
            "median_abs_rel_err": round(float(np.median(np.abs(rel))), 4),
            "short_bias": round(float(np.median(rel[short])), 4) if short.any() else None,
            "n_cells": int(len(obs)),
            "n_short_cells": int(short.sum()),
        }
    return out
