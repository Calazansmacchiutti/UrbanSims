# N\* por comportamento dos motoristas: centro_movel · perfil `ride_hailing`

> Gerado por `urbansim compare` em 25/11/2026. Metas PROPOSTAS (DECISOES.md); precisão de N\*
> aprovada de ±3 veículos (P2). Ver PLANO §6 e MULTIAGENTE.md.

Mesmo cenário, mesma demanda e mesmas sementes. Só muda quem decide para onde vai o carro livre.

| Comportamento | N\* | IC 95% | p90 em N\* (min) | Utilização | Km vazio | Km reposicionando | Carros a menos que `parado` | Preço da anarquia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `plataforma` | **85** | [82, 86] | 6.65 | 58.2% | 49.2% | 38.8% | — | 0.96 |
| `plataforma_v2_memoria` | **84** | [82, 86] | 6.82 | 58.9% | 43.3% | 31.4% | — | 0.94 |
| `plataforma_v2_historico` | **89** | [87, 91] | 6.95 | 55.2% | 42.8% | 30.7% | — | — |
| `plataforma_v2_modelo` | **81** | [78, 83] | 6.88 | 60.5% | 38.5% | 25.8% | — | 0.91 |
| `plataforma_v2_uniforme` | **97** | [93, 99] | 6.86 | 49.8% | 44.1% | 32.6% | — | 1.09 |
| `plataforma_v2_embaralhado` | **90** | [87, 92] | 6.69 | 54.3% | 41.9% | 30.0% | — | 1.01 |
| `segue_oportunidade` | **82** | [79, 84] | 6.88 | 60.7% | 43.7% | 31.5% | — | 0.92 |
| `segue_oportunidade_historico` | **96** | [92, 98] | 6.79 | 51.3% | 41.7% | 29.9% | — | 1.08 |
| `segue_oportunidade_modelo` | **78** | [76, 80] | 6.83 | 63.3% | 38.1% | 25.2% | — | 0.88 |
| `segue_oportunidade_uniforme` | **92** | [90, 95] | 6.82 | 52.9% | 38.2% | 25.6% | — | 1.03 |
| `segue_oportunidade_embaralhado` | **94** | [92, 96] | 6.85 | 51.7% | 39.3% | 26.6% | — | 1.06 |

Meta: espera p90 ≤ 7.0 min e abandono ≤ 5%.

## Preço da anarquia (N\* do motorista autônomo / N\* de `plataforma_v2_historico`)

- `segue_oportunidade`: 82 / 89 = **0.92**
- `segue_oportunidade_historico`: 96 / 89 = **1.08**
- `segue_oportunidade_modelo`: 78 / 89 = **0.88**
- `segue_oportunidade_uniforme`: 92 / 89 = **1.03**
- `segue_oportunidade_embaralhado`: 94 / 89 = **1.06**

## Teste A/B (IC 95% pareado, efeito mínimo 1%)

Bootstrap com as **mesmas** sementes nos dois braços em cada linha (40 sementes comuns ou mais). Δ = N\*_b − N\*_a. Passa se o IC da Δ relativa ficar inteiro além do efeito mínimo no sentido da pergunta; **empate** se ficar inteiro dentro de ±1%. Critério registrado antes de rodar (PLANO §10.5).

| Gate | Pergunta | a → b (N\*) | Δ veículos [IC] | Δ relativa [IC] | Resultado |
| --- | --- | --- | --- | --- | --- |
| Q1 | A plataforma v2 ganha da E15? | `plataforma` 85 → `plataforma_v2_historico` 89 | +4 [+4; +7] | +4,7% [+4,7%; +8,2%] | **não passa** |
| Q2m | A previsão rende para o motorista? | `segue_oportunidade` 82 → `segue_oportunidade_historico` 96 | +14 [+11; +16] | +17,1% [+13,4%; +19,5%] | **não passa** |
| Q2m-u | … e vence o controle sem padrão? | `segue_oportunidade_uniforme` 92 → `segue_oportunidade_historico` 96 | +4 [+1; +6] | +4,3% [+1,1%; +6,5%] | **não passa** · controle de Q2m |
| Q2m-e | … e vence o controle embaralhado? | `segue_oportunidade_embaralhado` 94 → `segue_oportunidade_historico` 96 | +2 [-1; +4] | +2,1% [-1,1%; +4,3%] | **não passa** · controle de Q2m |
| Q2p | A previsão rende para a plataforma? | `plataforma_v2_memoria` 84 → `plataforma_v2_historico` 89 | +5 [+4; +6] | +6,0% [+4,7%; +7,2%] | **não passa** |
| Q2p-u | … e vence o controle sem padrão? | `plataforma_v2_uniforme` 95 → `plataforma_v2_historico` 89 | -6 [-9; -4] | -6,3% [-9,1%; -4,3%] | **passa** · controle de Q2p |
| Q2p-e | … e vence o controle embaralhado? | `plataforma_v2_embaralhado` 90 → `plataforma_v2_historico` 89 | -1 [-1; +1] | -1,1% [-1,1%; +1,1%] | **não passa** · controle de Q2p |
| Q3 | A coordenação rende (previsão historico)? | `plataforma_v2_historico` 89 → `segue_oportunidade_historico` 96 | +7 [+4; +8] | +7,9% [+4,5%; +9,1%] | **passa** |
| Q3o | A coordenação rende (previsão modelo)? | `plataforma_v2_modelo` 81 → `segue_oportunidade_modelo` 78 | -3 [-4; -2] | -3,7% [-5,0%; -2,4%] | **não passa** |

Avisos:
- Q2p-u: 5.2% das linhas do bootstrap bateram na borda da vizinhança: IC subestimado

## Curvas

![Espera p90](p90.svg)

![Utilização](utilizacao.svg)

## Replays

- `replay_segue_oportunidade_historico_x_plataforma_v2_historico.html`: segue_oportunidade_historico contra plataforma_v2_historico, N = 89, mesma semente
- `replay_segue_oportunidade_embaralhado_x_segue_oportunidade_historico.html`: segue_oportunidade_embaralhado contra segue_oportunidade_historico, N = 89, mesma semente

Clique num carro para ver a ficha: o que ele observou e o que decidiu.

## Variantes

| Nome | O que muda em `drivers:` |
| --- | --- |
| `plataforma` | `behavior: plataforma` |
| `plataforma_v2_memoria` | `behavior: plataforma`, `platform.count_incoming: True`, `platform.target_exponent: 0.667`, `platform.max_travel_min: 15` |
| `plataforma_v2_historico` | `behavior: plataforma`, `demand_view: historico`, `platform.count_incoming: True`, `platform.target_exponent: 0.667`, `platform.max_travel_min: 15` |
| `plataforma_v2_modelo` | `behavior: plataforma`, `demand_view: modelo`, `platform.count_incoming: True`, `platform.target_exponent: 0.667`, `platform.max_travel_min: 15` |
| `plataforma_v2_uniforme` | `behavior: plataforma`, `demand_view: uniforme`, `platform.count_incoming: True`, `platform.target_exponent: 0.667`, `platform.max_travel_min: 15` |
| `plataforma_v2_embaralhado` | `behavior: plataforma`, `demand_view: embaralhado`, `platform.count_incoming: True`, `platform.target_exponent: 0.667`, `platform.max_travel_min: 15` |
| `segue_oportunidade` | `behavior: segue_oportunidade` |
| `segue_oportunidade_historico` | `behavior: segue_oportunidade`, `demand_view: historico` |
| `segue_oportunidade_modelo` | `behavior: segue_oportunidade`, `demand_view: modelo` |
| `segue_oportunidade_uniforme` | `behavior: segue_oportunidade`, `demand_view: uniforme` |
| `segue_oportunidade_embaralhado` | `behavior: segue_oportunidade`, `demand_view: embaralhado` |

Zonas de 1.5 km; rodada de 0.5 min; reconsideração a cada
5 min parado; temperatura do logit 2.0 min.

## Avisos

- `plataforma_v2_historico`: a faixa analítica (42, 85) não continha N* = 89
- `plataforma_v2_uniforme`: a faixa analítica (42, 85) não continha N* = 97
- `plataforma_v2_embaralhado`: a faixa analítica (42, 85) não continha N* = 90
- `segue_oportunidade_historico`: a faixa analítica (42, 85) não continha N* = 96
- `segue_oportunidade_uniforme`: a faixa analítica (42, 85) não continha N* = 92
- `segue_oportunidade_embaralhado`: a faixa analítica (42, 85) não continha N* = 94

## Como reproduzir

```bash
uv run urbansim compare scenarios/centro_movel.yaml --profile ride_hailing --workers 12 --variants scenarios/ab_plataforma.yaml
```

9880 simulações.
