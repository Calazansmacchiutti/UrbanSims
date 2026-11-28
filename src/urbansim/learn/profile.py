"""E44n (PLANO §25.2): perfil de verossimilhança do nível 3d, com as rotas fixas.

Com o caminho fixo, o 3d é linear nos 11 parâmetros (``density.NAMES``). O perfil de um parâmetro prende esse
parâmetro num valor, reajusta os outros com os mesmos limites do ajuste (BVLS) e anota o erro de treino. Um
perfil raso (o erro quase não sobe longe do ótimo) mostra que os dados não determinam aquele parâmetro: os
outros compensam.

Também aqui:

- a faixa de 1% (onde o erro fica a até 1% do mínimo) e quanto ela cobre da faixa plausível;
- a crista: a combinação de parâmetros que os dados menos determinam, pelo complemento de Schur da matriz
  XᵀWX no bloco (s₀, s₁, a₀, a₁), em unidades escaladas pela largura plausível de cada um;
- a razão de desvio (distância da TLC / distância da rota do modelo) por terço de ū.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import lsq_linear

from urbansim.learn import friction as F

IDX = {"s0": 4, "s1": 5, "a0": 9, "a1": 10}
# Faixas plausíveis do §25.2, em unidades do coeficiente (minutos por evento ou minutos)
PLAUSIBLE = {"s0": (10 / 60, 40 / 60), "s1": (10 / 60, 40 / 60), "a0": (0.0, 5.0), "a1": (0.0, 5.0)}
GRID = {
    "a1": np.arange(0.0, 6.0 + 1e-9, 0.25),
    "a0": np.arange(-1.0, 4.0 + 1e-9, 0.25),
    "s0": np.arange(0.0, 60.0 + 1e-9, 2.5) / 60,
    "s1": np.arange(0.0, 60.0 + 1e-9, 2.5) / 60,
}


def lower_bounds(ncol: int = 11) -> np.ndarray:
    """Os limites do 3d (``density.solve``): ritmo ≥ 0,5 min/km, custos de nó ≥ 0, fixo livre."""
    lo = np.zeros(ncol)
    lo[:4] = F.MIN_PACE
    lo[9:] = -np.inf
    return lo


def wmse(Z: np.ndarray, y: np.ndarray, w: np.ndarray, coef: np.ndarray) -> float:
    r = Z @ coef - y
    return float(np.sum(w * r * r) / np.sum(w))


def solve_fixed(Z: np.ndarray, y: np.ndarray, w: np.ndarray, j: int | None = None, v: float = 0.0) -> np.ndarray:
    """BVLS ponderado com os limites do 3d; com ``j``, o coeficiente j fica preso em ``v``."""
    lo = lower_bounds(Z.shape[1])
    keep = np.arange(Z.shape[1]) if j is None else np.delete(np.arange(Z.shape[1]), j)
    yy = y if j is None else y - v * Z[:, j]
    sw = np.sqrt(w)
    res = lsq_linear(Z[:, keep] * sw[:, None], yy * sw, bounds=(lo[keep], np.full(len(keep), np.inf)),
                     method="bvls")
    coef = np.empty(Z.shape[1])
    coef[keep] = res.x
    if j is not None:
        coef[j] = v
    return coef


def profile(Z: np.ndarray, y: np.ndarray, w: np.ndarray, j: int, grid) -> tuple[np.ndarray, list[np.ndarray]]:
    """Erro de treino (MSE ponderado) e coeficientes reajustados em cada valor da grade."""
    coefs = [solve_fixed(Z, y, w, j, float(v)) for v in grid]
    return np.array([wmse(Z, y, w, c) for c in coefs]), coefs


def band(grid, mse: np.ndarray, mse_min: float, rel: float = 0.01) -> tuple[float, float] | None:
    """Menor e maior valor da grade com erro até (1 + rel) × mínimo. None se nenhum ponto entrar."""
    grid = np.asarray(grid, float)
    ok = mse <= (1.0 + rel) * mse_min
    if not ok.any():
        return None
    return float(grid[ok].min()), float(grid[ok].max())


def coverage(b: tuple[float, float] | None, plausible: tuple[float, float]) -> float:
    """Fração da faixa plausível coberta pela faixa de 1%."""
    if b is None:
        return 0.0
    lo, hi = max(b[0], plausible[0]), min(b[1], plausible[1])
    return max(hi - lo, 0.0) / (plausible[1] - plausible[0])


def ridge(Z: np.ndarray, w: np.ndarray, block=("s0", "s1", "a0", "a1")) -> dict:
    """Combinação menos determinada do bloco, com os outros parâmetros reajustados (complemento de Schur).

    Cada parâmetro é escalado pela largura da faixa plausível, para que as componentes sejam comparáveis. Devolve
    os autovalores (do menor ao maior), o autovetor do menor e a razão maior / menor (condicionamento).
    """
    H = (Z * w[:, None]).T @ Z / np.sum(w)
    b = [IDX[k] for k in block]
    o = [i for i in range(Z.shape[1]) if i not in b]
    S = H[np.ix_(b, b)] - H[np.ix_(b, o)] @ np.linalg.solve(H[np.ix_(o, o)], H[np.ix_(o, b)])
    scale = np.array([PLAUSIBLE[k][1] - PLAUSIBLE[k][0] for k in block])
    S = S * np.outer(scale, scale)
    vals, vecs = np.linalg.eigh(S)
    v = vecs[:, 0] * np.sign(vecs[np.argmax(np.abs(vecs[:, 0])), 0])
    return {"block": list(block), "eigenvalues": [float(x) for x in vals],
            "weakest": {k: round(float(x), 3) for k, x in zip(block, v, strict=True)},
            "condition": float(vals[-1] / max(vals[0], 1e-300))}


def detour_terciles(u: np.ndarray, ratio: np.ndarray) -> dict:
    """Razão de desvio mediana por terço de ū e a diferença entre o terço mais ativo e o menos ativo."""
    u, ratio = np.asarray(u, float), np.asarray(ratio, float)
    q = np.quantile(u, [1 / 3, 2 / 3])
    parts = [ratio[u <= q[0]], ratio[(u > q[0]) & (u <= q[1])], ratio[u > q[1]]]
    med = [float(np.median(p)) for p in parts]
    return {"cuts_u": [float(x) for x in q], "median_ratio": med, "n": [int(len(p)) for p in parts],
            "diff_top_minus_bottom": med[2] - med[0]}
