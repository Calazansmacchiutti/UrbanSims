"""E44h, passo A (PLANO §22.1): forma de Nova York, escala local, teste T2b.

Escala por período: r_p = v_oficial(destino, p) / v_oficial(Manhattan, p), com velocidades públicas que não são
viagens (camada 1b):

- ``nbe`` (a registrada): NYC DOT Traffic Speeds NBE, leitores de E-ZPass. Em setembro de 2026 só cobre
  expressas, pontes e túneis (26 trechos em Manhattan, 12 em Brooklyn, 37 em Queens), então r_p sai das
  expressas, como o §22.1 previa;
- ``onibus`` (acrescentada, exploratória): MTA Bus Route Segment Speeds, rotas locais. Mede as arteriais, como
  o Chicago Traffic Tracker (GPS de ônibus) que será a fonte de Chicago. Reportada ao lado, com o mesmo critério.

Modelos: o nível 3f de Manhattan sem reajuste, com o tempo variável dividido por r_p. A1 mantém o fixo por viagem,
A2 divide também o fixo. A rota não muda, porque todos os custos variáveis escalam juntos.
Controle: o fator único de Manhattan, escalado pelo mesmo r_p. Teto (só reportado): o fator único recalibrado
nas viagens do destino (o controle do T2 original).

Critério, por destino: em pelo menos 4 dos 5 períodos, erro mediano ≤ 15%, viés nas curtas dentro de ±10% e
erro menor que o do controle no mesmo período.

Uso: uv run python scripts/e44_escala.py
"""

from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import e44_atrito as A  # noqa: E402

from urbansim.learn import data as D  # noqa: E402
from urbansim.learn import friction as F  # noqa: E402

OUT = Path("docs/resultados/e44")
CACHE = Path("data/cache/nycdot")
PERIODS = [(0, 6), (6, 10), (10, 16), (16, 20), (20, 24)]
BOROUGHS = ("Manhattan", "Brooklyn", "Queens")


def _get(url: str, params: dict, path: Path) -> list:
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        q = urllib.parse.urlencode(params, safe="(),:*'><=")
        with urllib.request.urlopen(f"{url}?{q}", timeout=300) as r:
            path.write_bytes(r.read())
    return json.loads(path.read_text(encoding="utf-8"))


def speeds() -> dict:
    """mph por distrito e período, dias úteis de setembro de 2026 sem o feriado (o mesmo recorte das viagens)."""
    nbe = _get("https://data.cityofnewyork.us/resource/i4gi-tjb9.json", {
        "$select": "borough,date_extract_hh(data_as_of) as h,avg(speed::number) as v,count(*) as n",
        "$where": "data_as_of between '2026-09-01T00:00:00' and '2026-09-30T23:59:59' and speed::number > 0 "
                  "and date_extract_dow(data_as_of) between 1 and 5 "
                  "and data_as_of not between '2026-09-07T00:00:00' and '2026-09-07T23:59:59'",
        "$group": "borough,h", "$limit": "500"}, CACHE / "nbe_sep2026.json")
    bus = _get("https://data.ny.gov/resource/kufs-yh3x.json", {
        "$select": "borough,hour_of_day,sum(road_distance::number*bus_trip_count::number) as d,"
                   "sum(average_travel_time::number*bus_trip_count::number) as t,sum(bus_trip_count::number) as n",
        "$where": "year='2026' and month='9' and route_type='Local' and day_of_week not in('Saturday','Sunday')",
        "$group": "borough,hour_of_day", "$limit": "500"}, CACHE / "bus_sep2026.json")
    out = {"nbe": {}, "onibus": {}}
    for b in BOROUGHS:
        out["nbe"][b], out["onibus"][b] = [], []
        for a, z in PERIODS:
            e = [r for r in nbe if r["borough"] == b and a <= int(r["h"]) < z]
            out["nbe"][b].append(sum(float(r["v"]) * int(r["n"]) for r in e) / sum(int(r["n"]) for r in e))
            s = [r for r in bus if r["borough"] == b and a <= int(r["hour_of_day"]) < z]
            out["onibus"][b].append(sum(float(r["d"]) for r in s) / (sum(float(r["t"]) for r in s) / 60))
    return out


def judge(rows: list[dict], key: str) -> dict:
    ok = [r[key]["tmean"]["median_abs_rel_err"] <= 0.15 and abs(r[key]["tmean"]["short_bias"]) <= 0.10
          and r[key]["tmean"]["median_abs_rel_err"] < r["controle"]["tmean"]["median_abs_rel_err"] for r in rows]
    return {"periods_ok": int(sum(ok)), "pass": sum(ok) >= 4}


def main() -> None:
    sp = speeds()
    model = json.loads((OUT / "atrito.json").read_text(encoding="utf-8"))["periods"]
    res = {"speeds_mph": {k: {b: [round(x, 2) for x in v] for b, v in d.items()} for k, d in sp.items()},
           "destinations": {}}
    for b in ("Brooklyn", "Queens"):
        city = A.load_city(b)
        c = city["cells"]
        test = c[c["split"] == "teste"]
        des = A.design_for(city, 6)
        free_all = city["designs"]["tag"].features(city["theta_osm"]) @ city["theta_osm"]
        free = free_all[city["designs"]["tag"].rows(test)]
        fit_preds = np.zeros(len(test))
        intercepts = np.zeros(len(test))
        f_man = np.zeros(len(test))
        per = test["period"].to_numpy()
        for p, name in enumerate(D.PERIOD_NAMES):
            m = per == p
            fit = F.fit_from_dict(model[name]["levels"]["6"])
            fit_preds[m] = F.predict(des, fit, test[m])
            intercepts[m] = fit.intercept
            f_man[m] = model[name]["control_single_factor"]["factor"]
        res["destinations"][b] = {}
        for src in ("nbe", "onibus"):
            r_p = np.array(sp[src][b]) / np.array(sp[src]["Manhattan"])
            r = r_p[per]
            preds = {"A1": (fit_preds - intercepts) / r + intercepts, "A2": fit_preds / r,
                     "sem_escala": fit_preds, "controle": free / (f_man * r)}
            rows = []
            for p, name in enumerate(D.PERIOD_NAMES):
                m = per == p
                row = {"period": name, "r_p": round(float(r_p[p]), 3)}
                row |= {k: F.errors(v[m], test[m]) for k, v in preds.items()}
                rows.append(row)
                print(f"{b} · {src} · {name}: r {r_p[p]:.2f} · " + " · ".join(
                    f"{k} {row[k]['tmean']['median_abs_rel_err']:.3f} ({row[k]['tmean']['short_bias']:+.3f})"
                    for k in preds))
            verdict = {k: judge(rows, k) for k in ("A1", "A2")}
            print(f"  → {b} · {src}: {verdict}")
            res["destinations"][b][src] = {"periods": rows, "verdict": verdict}
    (OUT / "escala_t2b.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float),
                                        encoding="utf-8")


if __name__ == "__main__":
    main()
