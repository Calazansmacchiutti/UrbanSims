# N\* por comportamento dos motoristas: despacho_lote · perfil `ride_hailing`

> Gerado por `urbansim compare` em 25/11/2026. Metas PROPOSTAS (DECISOES.md); precisão de N\*
> aprovada de ±3 veículos (P2). Ver PLANO §6 e MULTIAGENTE.md.

Mesmo cenário, mesma demanda e mesmas sementes. Só muda quem decide para onde vai o carro livre.

| Comportamento | N\* | IC 95% | p90 em N\* (min) | Utilização | Km vazio | Km reposicionando | Carros a menos que `parado` | Preço da anarquia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `plataforma` | **79** | [77, 80] | 7.00 | 61.8% | 46.4% | 35.3% | — | 1.04 |
| `plataforma_v2_memoria` | **78** | [76, 79] | 6.80 | 62.8% | 41.2% | 28.9% | — | 1.03 |
| `plataforma_v2_historico` | **76** | [74, 77] | 6.74 | 64.3% | 38.2% | 25.0% | — | — |
| `plataforma_v2_modelo` | **75** | [74, 76] | 6.84 | 65.1% | 37.6% | 24.2% | — | 0.99 |
| `plataforma_v2_uniforme` | **78** | [76, 80] | 6.92 | 62.8% | 37.2% | 23.5% | — | 1.03 |
| `plataforma_v2_embaralhado` | **77** | [76, 79] | 6.94 | 63.8% | 37.2% | 23.4% | — | 1.01 |
| `segue_oportunidade` | **78** | [75, 80] | 6.81 | 63.0% | 41.0% | 28.5% | — | 1.03 |
| `segue_oportunidade_historico` | **76** | [75, 78] | 6.92 | 64.5% | 36.3% | 22.7% | — | 1.00 |
| `segue_oportunidade_modelo` | **76** | [74, 78] | 6.90 | 64.1% | 35.5% | 22.0% | — | 1.00 |
| `segue_oportunidade_uniforme` | **78** | [77, 79] | 6.88 | 62.7% | 32.6% | 18.1% | — | 1.03 |
| `segue_oportunidade_embaralhado` | **80** | [78, 81] | 6.75 | 61.5% | 35.4% | 21.3% | — | 1.05 |

Meta: espera p90 ≤ 7.0 min e abandono ≤ 5%.

## Preço da anarquia (N\* do motorista autônomo / N\* de `plataforma_v2_historico`)

- `segue_oportunidade`: 78 / 76 = **1.03**
- `segue_oportunidade_historico`: 76 / 76 = **1.00**
- `segue_oportunidade_modelo`: 76 / 76 = **1.00**
- `segue_oportunidade_uniforme`: 78 / 76 = **1.03**
- `segue_oportunidade_embaralhado`: 80 / 76 = **1.05**

## Teste A/B (IC 95% pareado, efeito mínimo 1%)

Bootstrap com as **mesmas** sementes nos dois braços em cada linha (40 sementes comuns ou mais). Δ = N\*_b − N\*_a. Passa se o IC da Δ relativa ficar inteiro além do efeito mínimo no sentido da pergunta; **empate** se ficar inteiro dentro de ±1%. Critério registrado antes de rodar (PLANO §10.5).

| Gate | Pergunta | a → b (N\*) | Δ veículos [IC] | Δ relativa [IC] | Resultado |
| --- | --- | --- | --- | --- | --- |
| Q1 | A plataforma v2 ganha da E15? | `plataforma` 79 → `plataforma_v2_historico` 76 | -3 [-5; -3] | -3,8% [-6,2%; -3,8%] | **passa** |
| Q2m | A previsão rende para o motorista? | `segue_oportunidade` 78 → `segue_oportunidade_historico` 76 | -2 [-2; +0] | -2,6% [-2,6%; +0,0%] | **não passa** |
| Q2m-u | … e vence o controle sem padrão? | `segue_oportunidade_uniforme` 78 → `segue_oportunidade_historico` 76 | -2 [-3; -1] | -2,6% [-3,8%; -1,3%] | **passa** · controle de Q2m |
| Q2m-e | … e vence o controle embaralhado? | `segue_oportunidade_embaralhado` 80 → `segue_oportunidade_historico` 76 | -4 [-5; -2] | -5,0% [-6,2%; -2,5%] | **passa** · controle de Q2m |
| Q2p | A previsão rende para a plataforma? | `plataforma_v2_memoria` 78 → `plataforma_v2_historico` 76 | -2 [-3; +0] | -2,6% [-3,8%; +0,0%] | **não passa** |
| Q2p-u | … e vence o controle sem padrão? | `plataforma_v2_uniforme` 78 → `plataforma_v2_historico` 76 | -2 [-3; -1] | -2,6% [-3,9%; -1,3%] | **passa** · controle de Q2p |
| Q2p-e | … e vence o controle embaralhado? | `plataforma_v2_embaralhado` 77 → `plataforma_v2_historico` 76 | -1 [-3; +0] | -1,3% [-3,8%; +0,0%] | **não passa** · controle de Q2p |
| Q3 | A coordenação rende (previsão historico)? | `plataforma_v2_historico` 76 → `segue_oportunidade_historico` 76 | +0 [+0; +2] | +0,0% [+0,0%; +2,6%] | **não passa** |
| Q3o | A coordenação rende (previsão modelo)? | `plataforma_v2_modelo` 75 → `segue_oportunidade_modelo` 76 | +1 [+0; +2] | +1,3% [+0,0%; +2,7%] | **não passa** |

## Curvas

![Espera p90](p90.svg)

![Utilização](utilizacao.svg)

## Replays

- `replay_segue_oportunidade_historico_x_plataforma_v2_historico.html`: segue_oportunidade_historico contra plataforma_v2_historico, N = 76, mesma semente
- `replay_segue_oportunidade_embaralhado_x_segue_oportunidade_historico.html`: segue_oportunidade_embaralhado contra segue_oportunidade_historico, N = 76, mesma semente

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

- nenhum

## Como reproduzir

```bash
uv run urbansim compare scenarios/despacho_lote.yaml --profile ride_hailing --workers 12 --variants scenarios/ab_plataforma.yaml
```

7000 simulações.
