"""Modelo 3 do E44: classificador "aqui tem semáforo?" (PLANO §21.5).

Só o desenho das ruas e o uso do solo: nenhuma característica depende de tag de controle de tráfego, porque é
justamente o que falta numa cidade sem dado. Rótulo: a tag ``highway=traffic_signals`` a até 30 m do cruzamento
(camada 1 do E42), só nos cruzamentos de 3 ou mais vias.

Características por cruzamento:

- estrutura: grau, maior e menor hierarquia das vias que chegam, quantas são arteriais ou mais (hierarquia ≥ 3),
  fração de trechos de mão única, menor ângulo entre duas vias, maior velocidade do OSM entre as vias;
- uso do solo (variante ``"com_poi"``): pontos de interesse a 250 e 500 m, estações e distância à fronteira;
  o ponto de ônibus só entra na variante ``"com_onibus"`` (a cobertura dele também varia entre cidades).

Modelo: gradient boosting em histogramas (Friedman, 2001; ``HistGradientBoostingClassifier``). O limiar de
decisão sai de uma validação cruzada **espacial** em Manhattan (blocos de 1 km), nunca da cidade de teste.
"""

from __future__ import annotations

import numpy as np

from urbansim.learn import paths as P

POI = ("comercio", "alimentacao", "escritorio", "ensino", "saude", "hotel", "estacionamento", "estacao_trilhos")
STRUCT_NAMES = ("grau", "rank_max", "rank_min", "n_arteriais", "frac_mao_unica", "angulo_min", "vel_max")
VARIANTS = ("estrutura", "com_poi", "com_onibus")


def structure_features(net) -> np.ndarray:
    a = net.arrays
    n = len(a["node_x_km"])
    xy = np.column_stack([a["node_x_km"], a["node_y_km"]])
    u, v = a["edge_u"].astype(int), a["edge_v"].astype(int)
    ranks = np.array([P.rank_of(h) for h in a["edge_highway"]])
    speed = a["edge_speed_kmh"]
    pairs = set(zip(u.tolist(), v.tolist(), strict=True))
    nb: list[dict[int, list]] = [{} for _ in range(n)]  # vizinho -> [hierarquia, mão única, velocidade]
    for e in range(len(u)):
        oneway = (int(v[e]), int(u[e])) not in pairs
        for x, y in ((u[e], v[e]), (v[e], u[e])):
            cur = nb[x].get(int(y))
            info = [int(ranks[e]), oneway, float(speed[e])]
            if cur is None:
                nb[x][int(y)] = info
            else:
                cur[0] = max(cur[0], info[0])
                cur[1] = cur[1] and oneway
                cur[2] = max(cur[2], info[2])
    X = np.zeros((n, len(STRUCT_NAMES)))
    for i in range(n):
        if not nb[i]:
            continue
        rs = np.array([x[0] for x in nb[i].values()])
        ow = np.array([x[1] for x in nb[i].values()], dtype=float)
        sp = np.array([x[2] for x in nb[i].values()])
        vecs = xy[list(nb[i])] - xy[i]
        ang = np.degrees(np.arctan2(vecs[:, 1], vecs[:, 0])) % 360
        ang.sort()
        gaps = np.diff(np.concatenate([ang, [ang[0] + 360]])) if len(ang) > 1 else np.array([360.0])
        X[i] = [len(rs), rs.max(), rs.min(), (rs >= 3).sum(), ow.mean(), gaps.min(), sp.max()]
    return X


def node_features(net, fv, variant: str = "com_poi") -> tuple[np.ndarray, list[str]]:
    X = structure_features(net)
    names = list(STRUCT_NAMES)
    if variant in ("com_poi", "com_onibus"):
        cols = [f"n_{p}_r{r}" for p in POI for r in (250, 500)] + ["dist_fronteira_km"]
        if variant == "com_onibus":
            cols += ["n_ponto_onibus_r250", "n_ponto_onibus_r500"]
        X = np.column_stack([X] + [fv.arrays[c].astype(float) for c in cols])
        names += cols
    return X, names


def labels(fv) -> np.ndarray:
    return (fv.arrays["n_semaforo"] > 0).astype(int)


def rule_baseline(X: np.ndarray) -> np.ndarray:
    """Controle do T5: grau ≥ 4 e alguma via arterial ou mais (hierarquia ≥ 3)."""
    return ((X[:, 0] >= 4) & (X[:, 1] >= 3)).astype(int)


def make_model(seed: int = 0):
    from sklearn.ensemble import HistGradientBoostingClassifier

    return HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, early_stopping=True, random_state=seed)


def spatial_folds(xy: np.ndarray, block_km: float = 1.0, k: int = 5, seed: int = 0) -> np.ndarray:
    """Dobra de cada nó por bloco quadrado de ``block_km``: blocos inteiros vão para a mesma dobra."""
    bx = np.floor(xy[:, 0] / block_km).astype(int)
    by = np.floor(xy[:, 1] / block_km).astype(int)
    blocks = bx * 100_000 + by
    uniq = np.unique(blocks)
    rng = np.random.default_rng(seed)
    fold_of = dict(zip(uniq, rng.integers(0, k, len(uniq)), strict=True))
    return np.array([fold_of[b] for b in blocks])


def precision_recall(y: np.ndarray, yhat: np.ndarray) -> dict:
    tp = int(((y == 1) & (yhat == 1)).sum())
    fp = int(((y == 0) & (yhat == 1)).sum())
    fn = int(((y == 1) & (yhat == 0)).sum())
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0,
            "n": int(len(y)), "positives": int(y.sum()), "predicted": int(yhat.sum())}


def choose_threshold(y: np.ndarray, prob: np.ndarray) -> float:
    """Limiar que maximiza o F1 nas probabilidades fora da dobra (só no treino)."""
    best_t, best = 0.5, -1.0
    for t in np.linspace(0.05, 0.95, 91):
        f1 = precision_recall(y, (prob >= t).astype(int))["f1"]
        if f1 > best:
            best_t, best = float(t), f1
    return best_t


def cross_validated(X: np.ndarray, y: np.ndarray, folds: np.ndarray, seed: int = 0) -> np.ndarray:
    prob = np.zeros(len(y))
    for f in np.unique(folds):
        tr, te = folds != f, folds == f
        m = make_model(seed).fit(X[tr], y[tr])
        prob[te] = m.predict_proba(X[te])[:, 1]
    return prob


def completed_signal(fv, prob: np.ndarray, degree: np.ndarray) -> np.ndarray:
    """P(semáforo) do nível 4: 1 onde há tag; nos cruzamentos sem tag, a probabilidade do classificador."""
    tag = labels(fv).astype(float)
    p = np.where(degree >= 3, prob, 0.0)
    return np.maximum(tag, p)


# ------------------------------------------------------------------ passo C (PLANO §22.3): taxa de base


def adjust_prior(prob: np.ndarray, pi_train: float, pi_new: float) -> np.ndarray:
    """Probabilidades a posteriori sob uma nova taxa de base (regra de Bayes; só a taxa muda, não p(x | y))."""
    a = prob * (pi_new / pi_train)
    b = (1.0 - prob) * ((1.0 - pi_new) / (1.0 - pi_train))
    return a / np.maximum(a + b, 1e-12)


def em_prior(prob: np.ndarray, pi_train: float, tol: float = 1e-6, max_iter: int = 1000) -> tuple[float, int]:
    """Taxa de base do destino sem rótulos, por EM (Saerens, Latinne e Decaestecker, 2002).

    Passo E: posteriores corrigidas pela taxa atual; passo M: a nova taxa é a média delas. Maximiza a
    verossimilhança das observações do destino. Devolve a taxa e o número de iterações."""
    pi = pi_train
    for it in range(1, max_iter + 1):
        new = float(adjust_prior(prob, pi_train, pi).mean())
        if abs(new - pi) < tol:
            return new, it
        pi = new
    return pi, max_iter


def bbse_prior(y_train: np.ndarray, pred_train: np.ndarray, pred_new: np.ndarray) -> float:
    """Taxa de base pela matriz de confusão (BBSE; Lipton, Wang e Smola, 2018), caso binário.

    q(ŷ = 1) = P(ŷ = 1 | y = 1)·π + P(ŷ = 1 | y = 0)·(1 − π); resolve para π com as taxas do treino fora da dobra."""
    tpr = float(pred_train[y_train == 1].mean())
    fpr = float(pred_train[y_train == 0].mean())
    q = float(pred_new.mean())
    if tpr - fpr <= 1e-9:
        return float("nan")
    return float(np.clip((q - fpr) / (tpr - fpr), 0.0, 1.0))
