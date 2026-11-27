"""E44f, passo C (PLANO §22.3): corrigir a taxa de base do classificador de semáforo.

Usa as probabilidades já gravadas por ``scripts/e44_sinais_embarque.py`` (variante com_poi): em Manhattan, fora da
dobra; nas outras cidades, do modelo treinado em Manhattan inteira. Nenhuma tag do destino entra na estimativa;
as tags só avaliam.

Critério 1: fração estimada a ±25% (relativo) da fração da tag em Brooklyn e Queens e da oficial em Chicago.
Critério 2: T5 refeito em Brooklyn com as posteriores corrigidas (decisão de Bayes, posterior ≥ 0,5):
precisão e revocação ≥ 0,8. Controle: a regra "grau ≥ 4 e arterial".

Uso: uv run python scripts/e44_taxa_base.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from urbansim.learn import signals as S
from urbansim.world.network import features as ft
from urbansim.world.network import store

OUT = Path("docs/resultados/e44")
CACHE = Path("outputs/e44")
CHICAGO_OFFICIAL = (2834, 3035)
PLACES = ("nyc-brooklyn", "nyc-queens", "chicago-il", "london-westminster", "cachoeirinha-rs")
TOL = 0.25


def city(place):
    ver = store.list_versions()[place][0]["id"]
    net = store.load_version(place, ver)
    return net, ft.load_features(place, ver)


def main() -> None:
    thr = json.loads((OUT / "semaforo.json").read_text(encoding="utf-8"))["variants"]["com_poi"]["threshold"]
    net, fv = city("nyc-manhattan")
    X, _ = S.node_features(net, fv, "estrutura")
    m = X[:, 0] >= 3
    y_tr = S.labels(fv)[m]
    p_tr = np.load(CACHE / "p_signal_nyc-manhattan.npy")[m]
    pi_train = float(y_tr.mean())
    res = {"pi_train": round(pi_train, 4), "threshold_f1": thr,
           "calibration_manhattan_oof": {"mean_prob": round(float(p_tr.mean()), 4), "tag_rate": round(pi_train, 4)},
           "criteria": {"tolerance_rel": TOL, "decision": "posterior corrigida ≥ 0,5"}, "cities": {}}
    print(f"Manhattan: taxa {pi_train:.3f} · prob média fora da dobra {p_tr.mean():.3f} · limiar F1 {thr}")
    for place in PLACES:
        net, fv = city(place)
        Xc, _ = S.node_features(net, fv, "estrutura")
        mc = Xc[:, 0] >= 3
        yc = S.labels(fv)[mc]
        p = np.load(CACHE / f"p_signal_{place}.npy")[mc]
        em, it = S.em_prior(p, pi_train)
        bb = S.bbse_prior(y_tr, (p_tr >= thr).astype(int), (p >= thr).astype(int))
        adj = S.adjust_prior(p, pi_train, em)
        truth = float(yc.mean())
        ref = "tag"
        if place == "chicago-il":
            truth, ref = float(np.mean(CHICAGO_OFFICIAL)) / int(mc.sum()), "oficial CDOT"
        r = {
            "intersections": int(mc.sum()), "reference": ref, "true_rate": round(truth, 4),
            "tag_rate": round(float(yc.mean()), 4),
            "uncorrected_mean_prob": round(float(p.mean()), 4),
            "em_rate": round(em, 4), "em_iterations": it, "bbse_rate": round(bb, 4),
            "em_rel_err": round(em / truth - 1, 4), "bbse_rel_err": round(bb / truth - 1, 4),
            "criterion1_em": abs(em / truth - 1) <= TOL,
            "em_count": round(em * int(mc.sum())), "true_count": round(truth * int(mc.sum())),
            "corrected_bayes": S.precision_recall(yc, (adj >= 0.5).astype(int)),
            "uncorrected_f1_threshold": S.precision_recall(yc, (p >= thr).astype(int)),
            "rule": S.precision_recall(yc, S.rule_baseline(Xc[mc])),
        }
        res["cities"][place] = r
        cb = r["corrected_bayes"]
        print(f"{place}: verdade ({ref}) {truth:.3f} · sem correção {p.mean():.3f} · EM {em:.3f} ({r['em_rel_err']:+.0%}, "
              f"{it} it) · BBSE {bb:.3f} ({r['bbse_rel_err']:+.0%}) · corrigido P {cb['precision']:.2f} "
              f"R {cb['recall']:.2f} F1 {cb['f1']:.2f}")
    c1 = all(res["cities"][p]["criterion1_em"] for p in ("nyc-brooklyn", "nyc-queens", "chicago-il"))
    bk = res["cities"]["nyc-brooklyn"]["corrected_bayes"]
    c2 = bk["precision"] >= 0.8 and bk["recall"] >= 0.8
    res["verdict"] = {"criterion1": c1, "criterion2": c2}
    print(f"\ncritério 1 (contar): {c1} · critério 2 (localizar, Brooklyn): {c2}")
    (OUT / "taxa_base.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
