# Dimensionamento: base · perfil `ride_hailing`

> Gerado por `urbansim size` em 24/11/2026. Metas e tolerâncias são PROPOSTAS ainda não aprovadas
> (DECISOES.md, REQUISITOS §6 / P2).

## Resposta

**N\* = 113 motoristas ativos na janela**, IC de 95% **[111, 116]**,
com 200 réplicas por tamanho de frota e as mesmas sementes em todos os tamanhos.

| | N\*−1 = 112 | N\* = 113 | Meta |
| --- | --- | --- | --- |
| Espera p90 (min) | 7.02 | 6.96 | ≤ 7.0 |
| Abandono | 0.0% | 0.0% | ≤ 5% |
| Utilização da frota | 44.8% | 44.4% | — |

**Pergunta do cliente:** quantos motoristas ativos são necessários na janela de pico.

## Referências de escala

| Grandeza | Valor | O que significa |
| --- | --- | --- |
| Carga oferecida | 44.0 veículos | Veículos com passageiro, em média, na janela (λ · viagem média) |
| Piso com futuro conhecido | 55.2 veículos | Vazifeh 2018: menor frota que faria todas as viagens da janela com atraso de conexão ≤ 7.0 min, sabendo o futuro |
| Lacuna N\* − piso | 57.8 veículos | O que despacho, lote, rebalanceamento e pooling (M2) podem disputar |
| V4 | 79 ≤ 113 | Reencadear as viagens realizadas nunca usa mais veículos que a frota (verificação do motor) |

## Curva serviço × frota

![Espera p90](p90.svg)

![Abandono](abandono.svg)

| N | Espera p90 (min) | Abandono | Utilização | Cumpre |
| --- | --- | --- | --- | --- |
| 65 | 22.10 ± 1.01 | 2.1% | 87.6% | não |
| 77 | 11.54 ± 0.46 | 0.0% | 71.4% | não |
| 89 | 8.79 ± 0.21 | 0.0% | 59.1% | não |
| 101 | 7.75 ± 0.17 | 0.0% | 50.7% | não |
| 112 | 7.02 ± 0.14 | 0.0% | 44.8% | não |
| 113 | 6.96 ± 0.13 | 0.0% | 44.4% | sim |
| 125 | 6.36 ± 0.14 | 0.0% | 39.5% | sim |
| 137 | 5.89 ± 0.13 | 0.0% | 35.5% | sim |
| 149 | 5.50 ± 0.13 | 0.0% | 32.2% | sim |
| 161 | 5.11 ± 0.13 | 0.0% | 29.5% | sim |

## Replays

- `replay_limiar.html`: N\*−1 contra N\*, mesma semente. Perto do limiar, um veículo a mais
  costuma mudar pouco numa réplica isolada: a diferença aparece na média de muitas réplicas.
- `replay_contraste.html`: uma frota claramente pequena contra N\*, para ver filas e desistências.

Abra os arquivos no navegador. Cada replay é uma réplica só; a conclusão vem do IC.

## Premissas

| Item | Valor |
| --- | --- |
| Cidade | grade sintética 21 × 21 nós, quadra de 0.5 km (10 km de lado), 25.0 km/h sem congestionamento |
| Demanda | 120.0 pedidos/h em média, perfil horário [0.6, 1.0, 1.4, 1.0]; origens concentradas no centro, destinos uniformes |
| Paciência | 10.0 min até a atribuição (fixa; M2.1 a torna estocástica) |
| Despacho | `nearest`, sem rebalanceamento nem pooling |
| Janela de medição | 120–180 min (fixa no cenário) |
| Horizonte | 240 min |
| Critério | N cumpre a meta quando a MÉDIA das réplicas cumpre; IC de N\* por bootstrap das sementes |

## Faixa analítica e alargamentos

Faixa inicial (41, 84) pela carga oferecida (sizing/analytic.py).

- R = 10: hi = 84 não cumpre a meta; sobe para 168

## Avisos

- IC de N* com meia-largura 2.5 > 1.0 veículo mesmo com 200 réplicas
- a faixa analítica (41, 84) não continha N* = 113

## Como reproduzir

```bash
uv run urbansim size scenarios/base.yaml --profile ride_hailing --workers 12
```

11000 simulações.
