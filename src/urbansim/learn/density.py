"""E44k (PLANO §23): atrito que depende da atividade da zona, ajustado em vários distritos juntos.

O nível 3d é o 3f do §21.3 com três termos interpolados entre uma zona pouco ativa (u = 0) e uma muito ativa
(u = 1):

    t = Σ_c km_c · ritmo_c + n_sem · s(ū) + n_cruz · p(ū) + n_conv · c + a(ū)
    s(ū) = s₀ (1 − ū) + s₁ ū     (idem p e a)

ū é a média de u na zona de origem e na de destino. Com o caminho fixo, o tempo é linear nos 11 parâmetros
(4 ritmos, s₀, s₁, p₀, p₁, c, a₀, a₁). Escrever pelos extremos deixa impor s₀, s₁, p₀, p₁ ≥ 0, o que garante
custo não negativo em toda a faixa de treino. Fora dela, a previsão usa o custo com piso zero.

Sem densidade (``density=False``, o controle 1 do §23.4), s₀ = s₁, p₀ = p₁ e a₀ = a₁: é o 3f num ajuste
conjunto. Cada distrito é roteado com os custos no ū médio das suas zonas.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import lsq_linear

from urbansim.learn import friction as F
from urbansim.learn import paths as P

ACTIVITY = ("n_comercio_r250", "n_alimentacao_r250", "n_escritorio_r250")
NAMES = ("km_expressa", "km_arterial", "km_coletora", "km_local", "s0", "s1", "p0", "p1", "conv", "a0", "a1")
_SEM = P.COLUMNS.index("semaforo")
_CRZ = [P.COLUMNS.index("cruz_igual"), P.COLUMNS.index("cruz_menor")]
_CNV = P.COLUMNS.index("conv_cruzando")


def zone_activity(arrays: dict[str, np.ndarray], zmap: dict[int, np.ndarray]) -> dict[int, float]:
    """z da zona: log(1 + média, nos cruzamentos da zona, de comércios + restaurantes + escritórios em 250 m)."""
    act = sum(np.asarray(arrays[c], float) for c in ACTIVITY)
    return {int(z): float(np.log1p(act[nodes].mean())) for z, nodes in zmap.items()}


@dataclass(frozen=True)
class Scale:
    """u = (z − lo) / (hi − lo), com lo e hi = p10 e p90 das zonas de treino."""

    lo: float
    hi: float

    @classmethod
    def from_values(cls, z) -> Scale:
        lo, hi = np.percentile(np.asarray(list(z), float), [10, 90])
        return cls(float(lo), float(hi))

    def u(self, z):
        return (np.asarray(z, float) - self.lo) / (self.hi - self.lo)


def cell_u(cells, u_zone: dict[int, float]) -> np.ndarray:
    """ū de cada célula: média de u na zona de embarque e na de desembarque."""
    return np.array([0.5 * (u_zone[int(a)] + u_zone[int(b)]) for a, b in zip(cells["pu"], cells["do"], strict=True)])


def interp(lo: float, hi: float, u) -> np.ndarray:
    return lo * (1.0 - np.asarray(u, float)) + hi * np.asarray(u, float)


def route_theta(coef: np.ndarray, u: float) -> np.ndarray:
    """θ do roteamento (na ordem de ``paths.COLUMNS``) com os custos de nó avaliados em ``u``, piso zero."""
    th = np.zeros(len(P.COLUMNS))
    th[:4] = coef[:4]
    th[_SEM] = max(float(interp(coef[4], coef[5], u)), 0.0)
    th[_CRZ] = max(float(interp(coef[6], coef[7], u)), 0.0)
    th[_CNV] = coef[8]
    return th


def columns(X: np.ndarray, u: np.ndarray, density: bool = True) -> np.ndarray:
    """Matriz de projeto. X: características do caminho por célula (``paths.COLUMNS``); u: ū por célula."""
    S, C, V = X[:, _SEM], X[:, _CRZ].sum(axis=1), X[:, _CNV]
    one = np.ones(len(u))
    if density:
        return np.column_stack([X[:, :4], S * (1 - u), S * u, C * (1 - u), C * u, V, 1 - u, u])
    return np.column_stack([X[:, :4], S, C, V, one])


def expand(c: np.ndarray, density: bool) -> np.ndarray:
    """Coeficientes do ajuste → os 11 de ``NAMES`` (sem densidade, os pares ficam iguais)."""
    if density:
        return np.asarray(c, float).copy()
    return np.array([*c[:4], c[4], c[4], c[5], c[5], c[6], c[7], c[7]], float)


def solve(Z: np.ndarray, y: np.ndarray, w: np.ndarray, density: bool) -> np.ndarray:
    ncol = Z.shape[1]
    lo = np.zeros(ncol)
    lo[:4] = F.MIN_PACE
    if density:
        lo[9:] = -np.inf  # a₀ e a₁
    else:
        lo[7] = -np.inf  # a
    sw = np.sqrt(w)
    res = lsq_linear(Z * sw[:, None], y * sw, bounds=(lo, np.full(ncol, np.inf)), method="bvls")
    return expand(res.x, density)


@dataclass
class Group:
    """Um distrito no ajuste conjunto: o projeto de pares, as células e o ū de cada uma."""

    design: object  # F.PairDesign ou qualquer coisa com features(θ) e rows(cells)
    cells: object
    u: np.ndarray
    u_route: float  # ū médio das zonas do distrito, para rotear

    def stack(self, coef: np.ndarray, density: bool) -> np.ndarray:
        X = self.design.features(route_theta(coef, self.u_route))[self.design.rows(self.cells)]
        return columns(X, self.u, density)


def _mse(groups, coef, density):
    num = den = 0.0
    for g in groups:
        y = g.cells["tmean"].to_numpy(float)
        w = np.minimum(g.cells["n"].to_numpy(float), F.W_CAP)
        num += float(np.sum(w * (predict(g, coef) - y) ** 2))
        den += float(w.sum())
    return num / den


def fit(groups: list[Group], theta0: np.ndarray, density: bool = True) -> dict:
    """Ponto fixo de rotas + BVLS, a partir de dois pontos (como no §21.3); fica com o de menor erro no treino."""
    y = np.concatenate([g.cells["tmean"].to_numpy(float) for g in groups])
    w = np.concatenate([np.minimum(g.cells["n"].to_numpy(float), F.W_CAP) for g in groups])
    starts = {
        "osm": np.array([*theta0[:4], 0, 0, 0, 0, 0, 0, 0], float),
        "meio": np.array([*theta0[:4], 15 / 60, 15 / 60, 4 / 60, 4 / 60, 8 / 60, 0, 0], float),
    }
    best, history = None, []
    for name, coef in starts.items():
        for it in range(1, F.MAX_ITER + 1):
            new = solve(np.vstack([g.stack(coef, density) for g in groups]), y, w, density)
            change = float(np.max(np.abs(new - coef) / np.maximum(np.abs(coef), 1e-3)))
            history.append({"start": name, "iter": it, "max_rel_change": round(change, 4)})
            coef = new if it < 3 else 0.5 * (coef + new)
            if change < F.TOL:
                break
        coef = solve(np.vstack([g.stack(coef, density) for g in groups]), y, w, density)
        mse = _mse(groups, coef, density)
        history.append({"start": name, "final_mse": round(mse, 4)})
        if best is None or mse < best[0]:
            best = (mse, coef)
    return {"coef": best[1], "density": density, "train_mse": best[0], "history": history}


def predict(g: Group, coef: np.ndarray) -> np.ndarray:
    """Tempo previsto por célula. Custos de nó com piso zero fora da faixa de treino; o fixo não tem piso."""
    X = g.design.features(route_theta(coef, g.u_route))[g.design.rows(g.cells)]
    s = np.maximum(interp(coef[4], coef[5], g.u), 0.0)
    p = np.maximum(interp(coef[6], coef[7], g.u), 0.0)
    return (X[:, :4] @ coef[:4] + X[:, _SEM] * s + X[:, _CRZ].sum(axis=1) * p + X[:, _CNV] * coef[8]
            + interp(coef[9], coef[10], g.u))


def readable(coef: np.ndarray) -> dict:
    """Em unidades de leitura: km/h por classe, segundos por evento nos extremos u = 0 e u = 1, fixo em minutos."""
    out = {f"v_{c}_kmh": round(60.0 / coef[i], 1) for i, c in enumerate(P.CLASSES)}
    out |= {"semaforo_s_u0": round(coef[4] * 60, 1), "semaforo_s_u1": round(coef[5] * 60, 1),
            "cruz_s_u0": round(coef[6] * 60, 1), "cruz_s_u1": round(coef[7] * 60, 1),
            "conv_s": round(coef[8] * 60, 1), "fixo_min_u0": round(coef[9], 2), "fixo_min_u1": round(coef[10], 2)}
    return out


def plausibility(coef: np.ndarray) -> dict:
    """Limites do §21.3 nos dois extremos (semáforo, cruzamento fundido, conversão, velocidades)."""
    r = readable(coef)
    lim = F.PLAUSIBLE
    cz = (min(lim["cruz_igual"][0], lim["cruz_menor"][0]), max(lim["cruz_igual"][1], lim["cruz_menor"][1]))
    checks = {
        "semaforo_u0": lim["semaforo"][0] <= r["semaforo_s_u0"] <= lim["semaforo"][1],
        "semaforo_u1": lim["semaforo"][0] <= r["semaforo_s_u1"] <= lim["semaforo"][1],
        "cruz_u0": cz[0] <= r["cruz_s_u0"] <= cz[1],
        "cruz_u1": cz[0] <= r["cruz_s_u1"] <= cz[1],
        "conv": lim["conv_cruzando"][0] <= r["conv_s"] <= lim["conv_cruzando"][1],
    }
    checks |= {f"v_{c}": lim["speed_kmh"][0] <= r[f"v_{c}_kmh"] <= lim["speed_kmh"][1] for c in P.CLASSES}
    return checks | {"all_ok": all(checks.values())}
