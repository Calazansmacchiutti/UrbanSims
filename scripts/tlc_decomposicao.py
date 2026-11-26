"""E43 (PLANO §20): decomposição descritiva da espera e da viagem reais em Manhattan. Só relatório, nada decide.

Camada 2 da metodologia (rótulos, só nas cidades de treino): viagens FHVHV da TLC, set/2026, dias úteis sem o
feriado de 07/09 (Labor Day). Separa o que o motor ainda não tem:

1. parar e embarcar: ``pickup − on_scene``, medido direto em cada viagem;
2. piso da espera: os quantis baixos de ``on_scene − request`` por zona e hora (aceite e casamento, sem
   deslocamento: com carro livre perto, a espera mínima é quase só isso);
3. fronteira: carros que entram na ilha (viagem de fora que termina em Manhattan) e que saem dela, por hora;
4. atrito na via: ``trip_time`` contra ``trip_miles``. O intercepto da reta é o custo fixo de cada viagem, e as
   velocidades por faixa de distância mostram por que um fator único erra nas curtas.

Uso: uv run python scripts/tlc_decomposicao.py  (grava docs/resultados/tlc_decomposicao.json)
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

from urbansim.world import tlc

D = tlc.tlc_dir()
OUT = Path("docs/resultados/tlc_decomposicao.json")
MAN = sorted(tlc.borough_zones(D / "taxi_zone_lookup.csv"))
KM_PER_MILE = 1.609344
HOLIDAYS = {pd.Timestamp("2026-09-07")}

cols = [
    "hvfhs_license_num",
    "request_datetime",
    "on_scene_datetime",
    "pickup_datetime",
    "dropoff_datetime",
    "PULocationID",
    "DOLocationID",
    "trip_miles",
    "trip_time",
]
dset = ds.dataset(D / "fhvhv_tripdata_2026-09.parquet")
f = ds.field("PULocationID").isin(MAN) | ds.field("DOLocationID").isin(MAN)
df = dset.to_table(columns=cols, filter=f).to_pandas()
day = df["request_datetime"].dt.normalize()
df = df[(df["request_datetime"].dt.day_of_week < 5) & ~day.isin(HOLIDAYS)].copy()
n_days = df["request_datetime"].dt.normalize().nunique()
pu_in = df["PULocationID"].isin(MAN)
do_in = df["DOLocationID"].isin(MAN)
df["hour"] = df["request_datetime"].dt.hour
print(f"viagens com embarque ou desembarque em Manhattan, {n_days} dias úteis: {len(df):,}")


def q(s: pd.Series, ps=(0.1, 0.5, 0.9)) -> dict:
    s = s.dropna()
    return {f"p{int(p * 100)}": round(float(s.quantile(p)), 3) for p in ps} | {"n": int(len(s))}


out: dict = {
    "source": "NYC TLC FHVHV, set/2026, dias úteis sem 07/09",
    "script": "scripts/tlc_decomposicao.py",
    "days": n_days,
    "trips_touching_manhattan": int(len(df)),
}

# 1. parar e embarcar ---------------------------------------------------------------------------------
m = df[pu_in]
board = (m["pickup_datetime"] - m["on_scene_datetime"]).dt.total_seconds() / 60.0
out["boarding_min"] = {
    "all": q(board),
    "missing_on_scene_share": round(float(m["on_scene_datetime"].isna().mean()), 4),
    "negative_share": round(float((board < 0).mean()), 4),
    "by_company": {lic: q(board[m["hvfhs_license_num"] == lic]) for lic in sorted(m["hvfhs_license_num"].unique())},
    "by_hour": {int(h): q(board[m["hour"] == h]) for h in range(24)},
}
print("\n1) parar e embarcar (pickup − on_scene, min):", out["boarding_min"]["all"])
for lic, v in out["boarding_min"]["by_company"].items():
    print(f"   {lic}: {v}")

# 2. piso da espera -----------------------------------------------------------------------------------
wait = (m["on_scene_datetime"] - m["request_datetime"]).dt.total_seconds() / 60.0
zh = pd.DataFrame({"z": m["PULocationID"], "h": m["hour"], "w": wait}).dropna()
g = zh.groupby(["z", "h"])["w"]
floor = g.quantile(0.1)[g.size() >= 200]
out["wait_min"] = {
    "all": q(wait),
    "floor_p10_by_zone_hour": q(floor),
    "floor_p10_by_hour": {int(h): round(float(floor.xs(h, level="h").median()), 3) for h in range(24)
                          if h in floor.index.get_level_values("h")},
    "note": "p10 da espera em cada (zona, hora) com 200+ pedidos; o resumo é a distribuição desses p10",
}
print("\n2) espera (on_scene − request, min):", out["wait_min"]["all"])
print("   piso (p10 por zona e hora):", out["wait_min"]["floor_p10_by_zone_hour"])

# 3. fronteira ----------------------------------------------------------------------------------------
arr = df[~pu_in & do_in]  # carro chega à ilha com passageiro e fica livre lá
dep = df[pu_in & ~do_in]  # carro sai da ilha com passageiro
intra = df[pu_in & do_in]


def per_hour(x: pd.DataFrame, col: str) -> dict:
    return {int(h): round(float(c) / n_days, 1) for h, c in x[col].dt.hour.value_counts().sort_index().items()}


out["boundary_per_weekday_hour"] = {
    "enter_free": per_hour(arr, "dropoff_datetime"),
    "leave": per_hour(dep, "pickup_datetime"),
    "intra": per_hour(intra, "pickup_datetime"),
    "note": "médias por dia útil; enter_free pela hora do desembarque na ilha, leave pela hora do embarque",
}
b = out["boundary_per_weekday_hour"]
print("\n3) fronteira, 18h (média por dia útil): entram livres", b["enter_free"].get(18), "· saem", b["leave"].get(18),
      "· internas", b["intra"].get(18))

# 4. atrito na via ------------------------------------------------------------------------------------
t = intra[(intra["trip_miles"] > 0) & (intra["trip_time"] > 0)]
km = t["trip_miles"].to_numpy() * KM_PER_MILE
mins = t["trip_time"].to_numpy() / 60.0
dur = (t["dropoff_datetime"] - t["pickup_datetime"]).dt.total_seconds().to_numpy()
ok = (km < 30) & (mins < 120)
km, mins = km[ok], mins[ok]
# reta pelas medianas de faixas de 0,25 km (robusta às caudas): t = a + b·km
bins = np.arange(0, 12.25, 0.25)
idx = np.digitize(km, bins)
mk = np.array([np.median(km[idx == i]) for i in range(1, len(bins)) if (idx == i).sum() >= 500])
mt = np.array([np.median(mins[idx == i]) for i in range(1, len(bins)) if (idx == i).sum() >= 500])
b1, a0 = np.polyfit(mk, mt, 1)
# só o trecho urbano (até 5 km): as longas usam vias expressas e entortam a reta
b1u, a0u = np.polyfit(mk[mk < 5], mt[mk < 5], 1)
bands = [(0, 2), (2, 5), (5, 10), (10, 30)]
out["friction"] = {
    "trip_time_equals_dropoff_minus_pickup_share": round(float(np.mean(np.abs(dur - t["trip_time"].to_numpy()) <= 1)), 4),
    "affine_fit": {"a_min": round(float(a0), 3), "b_min_per_km": round(float(b1), 3),
                   "implied_running_speed_kmh": round(60.0 / float(b1), 1)},
    "affine_fit_under_5km": {"a_min": round(float(a0u), 3), "b_min_per_km": round(float(b1u), 3),
                             "implied_running_speed_kmh": round(60.0 / float(b1u), 1)},
    "median_curve": {"km": [round(float(x), 3) for x in mk], "min": [round(float(x), 3) for x in mt]},
    "speed_by_band_kmh": {f"{lo}-{hi}": round(float(np.median(km[(km >= lo) & (km < hi)] / mins[(km >= lo) & (km < hi)] * 60)), 1)
                          for lo, hi in bands},
    "share_by_band": {f"{lo}-{hi}": round(float(np.mean((km >= lo) & (km < hi))), 4) for lo, hi in bands},
    "note": "viagens internas a Manhattan; reta pelas medianas de faixas de 0,25 km com 500+ viagens",
}
fr = out["friction"]
print(f"\n4) atrito: t ≈ {fr['affine_fit']['a_min']:.2f} min + {fr['affine_fit']['b_min_per_km']:.2f} min/km "
      f"(andando a {fr['affine_fit']['implied_running_speed_kmh']} km/h)")
print("   velocidade mediana por faixa (km/h):", fr["speed_by_band_kmh"])
print(f"   só até 5 km: t ≈ {fr['affine_fit_under_5km']['a_min']:.2f} min + {fr['affine_fit_under_5km']['b_min_per_km']:.2f} min/km (andando a {fr['affine_fit_under_5km']['implied_running_speed_kmh']} km/h)")
print("   curva mediana (km -> min):", list(zip(fr["median_curve"]["km"][::4], fr["median_curve"]["min"][::4], strict=True)))

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
print(f"\ngravado em {OUT}")
