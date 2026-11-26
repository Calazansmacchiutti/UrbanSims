"""Índice de dispersão da demanda real (TLC, set/2026): a chegada de pedidos é Poisson? Ver docs/resultados/tlc_dispersao.md.

Uso: uv run python scripts/tlc_dispersao.py (precisa do Parquet em ~/.cache/urbansim/tlc e dos extras data e geo).
"""
import numpy as np, pandas as pd, pyarrow.parquet as pq
from scipy import stats
from urbansim.world import tlc
D = tlc.tlc_dir()
man = tlc.borough_zones(D / "taxi_zone_lookup.csv")
df = pq.read_table(D / "fhvhv_tripdata_2026-09.parquet", columns=["request_datetime", "PULocationID"]).to_pandas()
df = df[df.PULocationID.isin(man)]
df = df[df.request_datetime.dt.day_of_week < 5]
t = df.request_datetime
print("pedidos com origem em Manhattan, dias úteis:", len(df))

def vmr_within_hours(times, bin_s, min_mean=0.0):
    """VMR das contagens por janela de bin_s segundos, calculado dentro de cada (dia, hora)."""
    b = times.dt.floor(f"{bin_s}s")
    counts = b.value_counts()
    days = pd.date_range("2026-09-01", "2026-09-30", freq="D")
    days = days[days.day_of_week < 5]
    full = pd.date_range(days[0], days[-1] + pd.Timedelta(days=1), freq=f"{bin_s}s", inclusive="left")
    full = full[full.normalize().isin(days)]
    c = counts.reindex(full, fill_value=0)
    g = pd.DataFrame({"c": c.values}, index=full).groupby([full.normalize(), full.hour])["c"]
    m, v, n = g.mean(), g.var(ddof=1), g.size()
    r = (v / m)[m > min_mean]
    return r, int(n.iloc[0]), m[m > min_mean]

print("\n1) Ingênuo: contagens por minuto no dia inteiro (mistura a variação da taxa)")
b = t.dt.floor("60s").value_counts()
day = b[(b.index >= "2026-09-16") & (b.index < "2026-09-17")]
print(f"   16/09: média {day.mean():.1f}/min, variância {day.var():.0f}, VMR {day.var()/day.mean():.1f}")

print("\n2) Dentro de cada hora (taxa quase constante), cidade inteira")
for bin_s in (60, 300):
    r, n, m = vmr_within_hours(t, bin_s)
    lo, hi = stats.chi2.ppf([0.025, 0.975], n - 1) / (n - 1)
    print(f"   janelas de {bin_s//60} min ({n} por hora): VMR mediano {r.median():.2f}  [p10 {r.quantile(.1):.2f}, p90 {r.quantile(.9):.2f}]; faixa de um Poisson 95%: [{lo:.2f}, {hi:.2f}]; {np.mean((r<lo)|(r>hi)):.0%} das horas fora")

print("\n3) Por zona, dentro da hora (a escala que o simulador usa)")
top = df.PULocationID.value_counts().index[:10]
rows = []
for z in top:
    r, n, m = vmr_within_hours(df.loc[df.PULocationID == z, "request_datetime"], 60, min_mean=0.5)
    rows.append((z, m.median(), r.median()))
for z, mm, rr in rows:
    print(f"   zona {z}: média {mm:.1f} pedidos/min, VMR mediano {rr:.2f}")
r_all = np.median([x[2] for x in rows])
print(f"   mediana das 10 maiores zonas: {r_all:.2f}")

print("\n4) Tendência dentro da hora: quanto da sobra é só a taxa mudando nos 60 min?")
b = t.dt.floor("60s").value_counts().sort_index()
b = b[b.index.day_of_week < 5]
s = pd.Series(b.values, index=b.index)
trend = s.rolling(15, center=True).mean()
resid_ratio = ((s - trend) ** 2).rolling(60, center=True).mean() / trend
print(f"   VMR em torno de uma média móvel de 15 min: mediana {resid_ratio.median():.2f}")
