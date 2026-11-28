"""E44p (PLANO §25.5): média comum entre distritos (Bayes empírico em dois níveis) e previsão de um distrito novo.

Nível 1: o 3d ajustado em cada distrito sozinho dá θ_b (11 parâmetros, ``density.NAMES``).
Nível 2: para cada parâmetro k, θ_bk ~ N(μ_k, τ_k²) e um prior de engenharia em μ_k. A posterior de μ_k é
calculada numa grade; a estimativa é a moda e a incerteza, o desvio da posterior. τ_k = λ × largura plausível,
com λ escolhido por validação deixando um distrito de treino de fora.

Previsão de um distrito novo: o ponto é μ; a faixa de 80% sorteia θ ~ N(μ, τ² + var μ), cortado nos limites, e
calcula o tempo de cada célula com as rotas de μ.
"""

from __future__ import annotations

import numpy as np

from urbansim.learn import density as Dn
from urbansim.learn import friction as F
from urbansim.learn import paths as P

N = len(Dn.NAMES)
PACE_LO, PACE_HI = 60.0 / 60.0, 60.0 / 8.0  # ritmo de 60 km/h e de 8 km/h, em min/km
# largura plausível de cada parâmetro (unidades do coeficiente: min/km, min por evento, min)
WIDTH = np.array([PACE_HI - PACE_LO] * 4 + [0.5, 0.5, 20 / 60, 20 / 60, 0.5, 5.0, 5.0])
# limites duros do 3d (os do BVLS)
LOWER = np.array([F.MIN_PACE] * 4 + [0.0] * 5 + [-np.inf] * 2)
LAMBDAS = (0.05, 0.1, 0.2, 0.4, 0.8)
S_MEDIAN, S_SDLOG = 22 / 60, 0.384
A_MEAN, A_SD = 1.5, 1.5
GRID_N = 2001
_SEM = P.COLUMNS.index("semaforo")
_CRZ = [P.COLUMNS.index("cruz_igual"), P.COLUMNS.index("cruz_menor")]
_CNV = P.COLUMNS.index("conv_cruzando")


def prior_support(k: int) -> tuple[float, float]:
    """Domínio da grade de μ_k (onde o prior é positivo, ou uma janela larga para o normal do fixo)."""
    if k < 4:
        return PACE_LO, PACE_HI
    if k in (4, 5):
        return 1e-4, 2.0
    if k in (6, 7):
        return 0.0, 20 / 60
    if k == 8:
        return 0.0, 0.5
    return -6.0, 9.0


def log_prior(k: int, x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, float)
    if k in (4, 5):
        return -np.log(x) - 0.5 * ((np.log(x) - np.log(S_MEDIAN)) / S_SDLOG) ** 2
    if k in (9, 10):
        return -0.5 * ((x - A_MEAN) / A_SD) ** 2
    return np.zeros_like(x)  # uniformes: a grade já é o suporte


def posterior_mu(theta_k: np.ndarray, tau_k: float, k: int) -> tuple[float, float]:
    """Moda e desvio da posterior de μ_k dados os θ_bk dos distritos de treino."""
    lo, hi = prior_support(k)
    g = np.linspace(lo, hi, GRID_N)
    ll = -0.5 * np.sum(((np.asarray(theta_k, float)[:, None] - g[None, :]) / tau_k) ** 2, axis=0) + log_prior(k, g)
    p = np.exp(ll - ll.max())
    p /= p.sum()
    mean = float(np.sum(p * g))
    return float(g[np.argmax(p)]), float(np.sqrt(np.sum(p * (g - mean) ** 2)))


def fit_mu(theta: np.ndarray, lam: float) -> tuple[np.ndarray, np.ndarray]:
    """μ e desvio de μ, parâmetro a parâmetro. ``theta``: (n_distritos, 11)."""
    theta = np.asarray(theta, float)
    out = [posterior_mu(theta[:, k], lam * WIDTH[k], k) for k in range(N)]
    return np.array([m for m, _ in out]), np.array([s for _, s in out])


def times_from_X(X: np.ndarray, u: np.ndarray, coef: np.ndarray) -> np.ndarray:
    """O mesmo cálculo de ``density.predict`` com a matriz de caminho já pronta (rotas fixas)."""
    s = np.maximum(Dn.interp(coef[4], coef[5], u), 0.0)
    p = np.maximum(Dn.interp(coef[6], coef[7], u), 0.0)
    return (X[:, :4] @ coef[:4] + X[:, _SEM] * s + X[:, _CRZ].sum(axis=1) * p + X[:, _CNV] * coef[8]
            + Dn.interp(coef[9], coef[10], u))


def sample_theta(mu: np.ndarray, sd_mu: np.ndarray, lam: float, n: int = 400, seed: int = 0) -> np.ndarray:
    """θ de um distrito novo: N(μ, τ² + var μ), cortado nos limites do 3d."""
    rng = np.random.default_rng(seed)
    sd = np.sqrt((lam * WIDTH) ** 2 + np.asarray(sd_mu, float) ** 2)
    th = mu[None, :] + sd[None, :] * rng.standard_normal((n, N))
    return np.maximum(th, LOWER[None, :])


def interval(X: np.ndarray, u: np.ndarray, samples: np.ndarray, q=(0.1, 0.9)) -> np.ndarray:
    """Quantis do tempo por célula sobre os θ sorteados (rotas de μ fixas). Devolve (2, n_células)."""
    T = np.stack([times_from_X(X, u, th) for th in samples])
    return np.quantile(T, q, axis=0)


def coverage(lohi: np.ndarray, obs: np.ndarray) -> float:
    obs = np.asarray(obs, float)
    return float(np.mean((obs >= lohi[0]) & (obs <= lohi[1])))


def choose_lambda(theta: dict[str, np.ndarray], held_X: dict[str, tuple]) -> dict:
    """λ por validação: cada distrito de treino fora, μ dos outros, erro mediano no treino do que ficou fora.

    ``held_X[b] = (X, u, tmean)``: matriz de caminho do distrito b nas rotas do próprio θ_b, ū e alvo.
    """
    names = list(theta)
    scores = {}
    for lam in LAMBDAS:
        errs = []
        for b in names:
            others = np.array([theta[o] for o in names if o != b])
            mu, _ = fit_mu(others, lam)
            X, u, y = held_X[b]
            errs.append(float(np.median(np.abs(times_from_X(X, u, mu) / y - 1.0))))
        scores[lam] = float(np.mean(errs))
    best = min(scores, key=scores.get)
    return {"lambda": best, "cv_error": scores}
