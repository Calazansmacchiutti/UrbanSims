"""Características de caminho no grafo de conversões (E44b, PLANO §21.3).

O tempo de uma viagem é linear nos parâmetros do atrito quando o caminho está fixo:

    t = Σ_c km_c · ritmo_c + s · n_semáforo + p1 · n_cruz_igual + p2 · n_cruz_menor + c · n_conv_cruzando

Para o semáforo e a conversão terem custo no roteamento, cada **trecho dirigido** vira um nó e cada **conversão**
(trecho que chega → trecho que sai, no mesmo cruzamento) vira uma aresta: o grafo de conversões (a formulação
clássica de atrasos em movimentos de cruzamento; Ziliaskopoulos e Mahmassani, 1996). Cada aresta carrega um
vetor de características ``A[k]``; o custo dela é ``A[k] · θ``, e as características de um caminho são a soma
das linhas das arestas usadas.

Para sair de um cruzamento e chegar a outro, há um nó-fonte por cruzamento (liga-se aos trechos que saem dele,
custo = o trecho) e um nó-sumidouro (os trechos que chegam ligam-se a ele, custo zero).

Definições (registradas no §21.1):

- **cruzamento**: nó com 3 ou mais vizinhos (sem contar a mão);
- **semáforo**: probabilidade por nó (1 onde há a tag; no nível 4 da ablação, o classificador completa o resto);
  conta em qualquer nó que o caminho atravessa, porque há semáforo de pedestre no meio da quadra;
- **cruzamento sem semáforo**: num cruzamento, o peso ``1 − P(semáforo)`` vai para ``cruz_igual`` se alguma
  das outras vias do cruzamento tem hierarquia igual ou maior que a via por onde se chega (em geral há pare ou
  preferencial), e para ``cruz_menor`` se todas são menores (segue-se pela principal);
- alças (``*_link``) não contam como via que cruza, e seguir de expressa para expressa não é cruzamento nem
  conversão (é entrada ou saída de alça);
- **conversão que cruza o fluxo**: mudança de direção de mais de 30° para o lado do fluxo contrário (esquerda
  onde se dirige pela direita, direita no Reino Unido), ou retorno (mais de 150°), só em cruzamento.

Limite: a direção de um trecho é a reta entre seus dois cruzamentos (a rede foi simplificada), então uma via
curva pode parecer uma conversão.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

# Hierarquia das vias do OSM (o sufixo _link herda a da via). Classes para o ritmo por km.
RANK = {
    "motorway": 6,
    "trunk": 5,
    "primary": 4,
    "secondary": 3,
    "tertiary": 2,
    "unclassified": 1,
    "residential": 1,
    "living_street": 0,
    "service": 0,
}
CLASSES = ("expressa", "arterial", "coletora", "local")
COLUMNS = (*(f"km_{c}" for c in CLASSES), "semaforo", "cruz_igual", "cruz_menor", "conv_cruzando")
KM = slice(0, 4)
TURN_DEG = 30.0
UTURN_DEG = 150.0
EPS_MIN = 1e-6  # custo mínimo de uma aresta: o scipy trata zero explícito como ausência de aresta

# Lado da mão por país: quem dirige pela esquerda cruza o fluxo ao virar à direita.
LEFT_HAND_TRAFFIC = {"london-westminster"}


def rank_of(highway: str) -> int:
    base = str(highway).removesuffix("_link")
    return RANK.get(base, 1)


def class_of(rank: int) -> int:
    """Índice em CLASSES: expressa (5–6), arterial (3–4), coletora (2), local (0–1)."""
    return 0 if rank >= 5 else 1 if rank >= 3 else 2 if rank == 2 else 3


def turn_angle_deg(p_u: np.ndarray, p_v: np.ndarray, p_w: np.ndarray) -> float:
    """Mudança de direção em u → v → w, em graus: positiva para a esquerda (anti-horário), em (−180, 180]."""
    a = p_v - p_u
    b = p_w - p_v
    cross = a[0] * b[1] - a[1] * b[0]
    dot = a[0] * b[0] + a[1] * b[1]
    return float(np.degrees(np.arctan2(cross, dot)))


def is_crossing_turn(angle: float, left_hand: bool = False) -> bool:
    if abs(angle) > UTURN_DEG:
        return True
    return angle < -TURN_DEG if left_hand else angle > TURN_DEG


@dataclass
class TurnGraph:
    """Grafo de conversões de uma rede. ``A``: características de cada aresta (n_arcos × len(COLUMNS))."""

    n_nodes: int
    n_edges: int
    arc_from: np.ndarray
    arc_to: np.ndarray
    A: np.ndarray
    arc_index: dict
    degree: np.ndarray

    @property
    def n_line(self) -> int:
        return self.n_edges + 2 * self.n_nodes

    def source(self, node: int) -> int:
        return self.n_edges + node

    def sink(self, node: int) -> int:
        return self.n_edges + self.n_nodes + node

    def matrix(self, theta: np.ndarray) -> csr_matrix:
        w = self.A @ np.asarray(theta, dtype=float) + EPS_MIN
        return csr_matrix((w, (self.arc_from, self.arc_to)), shape=(self.n_line, self.n_line))

    def path_features(
        self, theta: np.ndarray, origins: np.ndarray, dests: np.ndarray, chunk: int = 16
    ) -> np.ndarray:
        """Características do caminho mais curto (pelos custos ``A · θ``) de cada par origem[k] → destino[k].

        Para cada origem, soma as características ao longo da árvore de caminhos mínimos inteira por salto de
        ponteiros (cada nó acumula o trecho até o ancestral e passa a apontar para o ancestral do ancestral):
        log₂ da profundidade passos vetorizados, em vez de reconstruir caminho por caminho.
        """
        origins = np.asarray(origins, dtype=int)
        dests = np.asarray(dests, dtype=int)
        F = self.A.shape[1]
        out = np.zeros((len(origins), F))
        G = self.matrix(theta)
        L = self.n_line
        keys = self.arc_from * L + self.arc_to
        order = np.argsort(keys)
        keys_sorted = keys[order]
        uniq = np.unique(origins)
        for c0 in range(0, len(uniq), chunk):
            src = uniq[c0 : c0 + chunk]
            _, pred = dijkstra(G, directed=True, indices=src + self.n_edges, return_predecessors=True)
            c = len(src)
            anc = pred.astype(np.int64)
            has = anc >= 0
            cols = np.broadcast_to(np.arange(L), anc.shape)
            pos = np.searchsorted(keys_sorted, np.where(has, anc * L + cols, 0))
            arc = order[np.minimum(pos, len(order) - 1)]
            acc = np.where(has[..., None], self.A[arc], 0.0)
            rows = np.arange(c)[:, None]
            while has.any():
                up = np.where(has, anc, 0)
                acc = acc + np.where(has[..., None], acc[rows, up], 0.0)
                nxt = anc[rows, up]
                anc = np.where(has, nxt, -1)
                has = anc >= 0
            row = {int(o): i for i, o in enumerate(src)}
            for k in np.flatnonzero(np.isin(origins, src)):
                o, d = int(origins[k]), int(dests[k])
                if o != d:
                    if pred[row[o], self.sink(d)] < 0:
                        raise ValueError(f"sem caminho de {o} para {d}")
                    out[k] = acc[row[o], self.sink(d)]
        return out

    def path_features_loop(self, theta: np.ndarray, origins: np.ndarray, dests: np.ndarray) -> np.ndarray:
        """Referência lenta (caminho por caminho), usada nos testes para conferir ``path_features``."""
        chunk = 256
        origins = np.asarray(origins, dtype=int)
        dests = np.asarray(dests, dtype=int)
        out = np.zeros((len(origins), self.A.shape[1]))
        G = self.matrix(theta)
        uniq = np.unique(origins)
        for c0 in range(0, len(uniq), chunk):
            src = uniq[c0 : c0 + chunk]
            _, pred = dijkstra(G, directed=True, indices=src + self.n_edges, return_predecessors=True)
            row = {int(o): i for i, o in enumerate(src)}
            for k in np.flatnonzero(np.isin(origins, src)):
                o, d = int(origins[k]), int(dests[k])
                if o == d:
                    continue
                p = pred[row[o]]
                j = self.sink(d)
                acc = np.zeros(self.A.shape[1])
                s = self.source(o)
                while j != s:
                    i = int(p[j])
                    if i < 0:
                        raise ValueError(f"sem caminho de {o} para {d}")
                    acc += self.A[self.arc_index[(i, j)]]
                    j = i
                out[k] = acc
        return out


def build_turn_graph(
    xy: np.ndarray,
    edge_u: np.ndarray,
    edge_v: np.ndarray,
    edge_km: np.ndarray,
    edge_highway: np.ndarray,
    p_signal: np.ndarray,
    left_hand: bool = False,
) -> TurnGraph:
    """Monta o grafo de conversões. ``p_signal``: probabilidade de semáforo por nó (0 a 1)."""
    n = len(xy)
    u = np.asarray(edge_u, dtype=int)
    v = np.asarray(edge_v, dtype=int)
    m = len(u)
    ranks = np.array([rank_of(h) for h in edge_highway])
    link = np.array([str(h).endswith("_link") for h in edge_highway])
    cls = np.array([class_of(r) for r in ranks])
    p_signal = np.clip(np.asarray(p_signal, dtype=float), 0.0, 1.0)

    # vizinhos sem mão e a hierarquia de cada ligação (a maior das duas mãos)
    # (alças _link não contam como via que cruza: quem está na via não para por causa delas)
    und: dict[tuple[int, int], tuple[int, bool]] = {}
    for a, b, r, lk in zip(u, v, ranks, link, strict=True):
        key = (min(a, b), max(a, b))
        r0, lk0 = und.get(key, (-1, True))
        und[key] = (max(r0, int(r)), lk0 and bool(lk))
    nbrs: list[dict[int, tuple[int, bool]]] = [{} for _ in range(n)]
    for (a, b), rl in und.items():
        nbrs[a][b] = rl
        nbrs[b][a] = rl
    degree = np.array([len(x) for x in nbrs])

    out_edges: list[list[int]] = [[] for _ in range(n)]
    in_edges: list[list[int]] = [[] for _ in range(n)]
    for e in range(m):
        out_edges[u[e]].append(e)
        in_edges[v[e]].append(e)

    ncol = len(COLUMNS)
    rows_from, rows_to, feats = [], [], []

    def edge_feat(e: int) -> np.ndarray:
        f = np.zeros(ncol)
        f[cls[e]] = edge_km[e]
        return f

    # fonte → trechos que saem; trechos que chegam → sumidouro
    for node in range(n):
        for e in out_edges[node]:
            rows_from.append(m + node)
            rows_to.append(e)
            feats.append(edge_feat(e))
        for e in in_edges[node]:
            rows_from.append(e)
            rows_to.append(m + n + node)
            feats.append(np.zeros(ncol))

    # conversões
    for node in range(n):
        inter = degree[node] >= 3
        ps = p_signal[node]
        for ei in in_edges[node]:
            a = u[ei]
            for eo in out_edges[node]:
                w = v[eo]
                if w == a and degree[node] > 1:
                    continue  # retorno no mesmo trecho só no fim de rua sem saída
                f = edge_feat(eo)
                f[4] = ps
                if inter and not (cls[ei] == 0 and cls[eo] == 0):  # expressa → expressa: entrada ou saída
                    others = [r for nb, (r, lk) in nbrs[node].items() if nb not in (a, w) and not lk]
                    if others:
                        f[5 if max(others) >= ranks[ei] else 6] = 1.0 - ps
                    ang = turn_angle_deg(xy[a], xy[node], xy[w])
                    f[7] = 1.0 if is_crossing_turn(ang, left_hand) else 0.0
                rows_from.append(ei)
                rows_to.append(eo)
                feats.append(f)

    arc_from = np.array(rows_from, dtype=np.int64)
    arc_to = np.array(rows_to, dtype=np.int64)
    A = np.vstack(feats)
    arc_index = {(int(i), int(j)): k for k, (i, j) in enumerate(zip(arc_from, arc_to, strict=True))}
    return TurnGraph(n, m, arc_from, arc_to, A, arc_index, degree)


def turn_graph_for(net, fv=None, p_signal: np.ndarray | None = None) -> TurnGraph:
    """Grafo de conversões de uma versão da rede. Sem ``p_signal``: a tag de semáforo das feições (ou nenhuma)."""
    a = net.arrays
    xy = np.column_stack([a["node_x_km"], a["node_y_km"]])
    if p_signal is None:
        p_signal = (
            (fv.arrays["n_semaforo"] > 0).astype(float) if fv is not None else np.zeros(len(xy))
        )
    return build_turn_graph(
        xy,
        a["edge_u"],
        a["edge_v"],
        a["edge_km"],
        a["edge_highway"],
        p_signal,
        left_hand=net.place in LEFT_HAND_TRAFFIC,
    )
