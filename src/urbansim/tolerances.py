"""Tolerâncias numéricas num só lugar (REQUISITOS §6).

PROVISÓRIAS, exceto a precisão de N* (aprovada em 24/11/2026). A decisão final muda só este arquivo.
"""

CONFIDENCE = 0.95  # nível de todos os IC

# Réplicas adaptativas (RF-0.5): para quando a meia-largura do IC da espera p90 fica abaixo de
# max(P90_REL_HALF_WIDTH × média, P90_ABS_HALF_WIDTH_MIN).
P90_REL_HALF_WIDTH = 0.05
P90_ABS_HALF_WIDTH_MIN = 0.5
N_REPLICAS_MIN = 10
N_REPLICAS_MAX = 200

# Precisão de N* (RF-1.2): meia-largura do IC de N*, em veículos. APROVADA: ±3 (±1 não é atingível
# no cenário base com 200 réplicas, PLANO §5).
NSTAR_HALF_WIDTH = 3.0

# Verificação (RF-0.8)
LITTLE_REL_ERROR = 0.02  # V3: |L − λW| / L
ERLANG_RHOS = (0.5, 0.8, 0.9)  # V1

# Aquecimento fixo antes da janela de pico (D4), em minutos.
PEAK_WARMUP_MIN = 60.0
