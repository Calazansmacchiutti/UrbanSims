# N\* por comportamento dos motoristas: base · perfil `ride_hailing`

> Gerado por `urbansim compare` em 25/11/2026. Metas PROPOSTAS (DECISOES.md); precisão de N\*
> aprovada de ±3 veículos (P2). Ver PLANO §6 e MULTIAGENTE.md.

Mesmo cenário, mesma demanda e mesmas sementes. Só muda quem decide para onde vai o carro livre.

| Comportamento | N\* | IC 95% | p90 em N\* (min) | Utilização | Km vazio | Km reposicionando | Carros a menos que `parado` | Preço da anarquia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `plataforma` | **77** | [76, 80] | 6.97 | 64.4% | 45.4% | 32.8% | — | 1.03 |
| `plataforma_v2_memoria` | **76** | [75, 77] | 6.99 | 65.5% | 40.3% | 26.2% | — | 1.01 |
| `plataforma_v2_historico` | **75** | [73, 76] | 6.65 | 65.8% | 37.7% | 23.6% | — | — |
| `plataforma_v2_modelo` | **75** | [73, 76] | 6.63 | 65.6% | 37.8% | 24.0% | — | 1.00 |
| `plataforma_v2_uniforme` | **77** | [76, 79] | 6.73 | 64.2% | 37.1% | 22.7% | — | 1.03 |
| `plataforma_v2_embaralhado` | **77** | [75, 78] | 6.67 | 64.2% | 37.3% | 22.9% | — | 1.03 |
| `segue_oportunidade` | **77** | [75, 78] | 6.71 | 64.5% | 40.7% | 27.1% | — | 1.03 |
| `segue_oportunidade_historico` | **75** | [74, 77] | 6.98 | 66.1% | 36.4% | 21.9% | — | 1.00 |
| `segue_oportunidade_modelo` | **75** | [73, 77] | 6.93 | 65.6% | 35.7% | 21.3% | — | 1.00 |
| `segue_oportunidade_uniforme` | **77** | [76, 79] | 6.76 | 64.2% | 32.9% | 17.5% | — | 1.03 |
| `segue_oportunidade_embaralhado` | **79** | [77, 80] | 6.73 | 62.9% | 35.6% | 20.6% | — | 1.05 |

Meta: espera p90 ≤ 7.0 min e abandono ≤ 5%.

## Preço da anarquia (N\* do motorista autônomo / N\* de `plataforma_v2_historico`)

- `segue_oportunidade`: 77 / 75 = **1.03**
- `segue_oportunidade_historico`: 75 / 75 = **1.00**
- `segue_oportunidade_modelo`: 75 / 75 = **1.00**
- `segue_oportunidade_uniforme`: 77 / 75 = **1.03**
- `segue_oportunidade_embaralhado`: 79 / 75 = **1.05**

## Teste A/B (IC 95% pareado, efeito mínimo 1%)

Bootstrap com as **mesmas** sementes nos dois braços em cada linha (40 sementes comuns ou mais). Δ = N\*_b − N\*_a. Passa se o IC da Δ relativa ficar inteiro além do efeito mínimo no sentido da pergunta; **empate** se ficar inteiro dentro de ±1%. Critério registrado antes de rodar (PLANO §10.5).

| Gate | Pergunta | a → b (N\*) | Δ veículos [IC] | Δ relativa [IC] | Resultado |
| --- | --- | --- | --- | --- | --- |
| Q1 | A plataforma v2 ganha da E15? | `plataforma` 77 → `plataforma_v2_historico` 75 | -2 [-4; -2] | -2,6% [-5,1%; -2,6%] | **passa** |
| Q2m | A previsão rende para o motorista? | `segue_oportunidade` 77 → `segue_oportunidade_historico` 75 | -2 [-2; +0] | -2,6% [-2,6%; +0,0%] | **não passa** |
| Q2m-u | … e vence o controle sem padrão? | `segue_oportunidade_uniforme` 77 → `segue_oportunidade_historico` 75 | -2 [-3; -1] | -2,6% [-3,9%; -1,3%] | **passa** · controle de Q2m |
| Q2m-e | … e vence o controle embaralhado? | `segue_oportunidade_embaralhado` 79 → `segue_oportunidade_historico` 75 | -4 [-4; -2] | -5,1% [-5,1%; -2,5%] | **passa** · controle de Q2m |
| Q2p | A previsão rende para a plataforma? | `plataforma_v2_memoria` 76 → `plataforma_v2_historico` 75 | -1 [-3; -1] | -1,3% [-3,8%; -1,3%] | **passa** · confirmado por Q2p-u, Q2p-e |
| Q2p-u | … e vence o controle sem padrão? | `plataforma_v2_uniforme` 77 → `plataforma_v2_historico` 75 | -2 [-4; -1] | -2,6% [-5,1%; -1,3%] | **passa** · controle de Q2p |
| Q2p-e | … e vence o controle embaralhado? | `plataforma_v2_embaralhado` 77 → `plataforma_v2_historico` 75 | -2 [-3; -1] | -2,6% [-3,9%; -1,3%] | **passa** · controle de Q2p |
| Q3 | A coordenação rende (previsão historico)? | `plataforma_v2_historico` 75 → `segue_oportunidade_historico` 75 | +0 [+0; +2] | +0,0% [+0,0%; +2,7%] | **não passa** |
| Q3o | A coordenação rende (previsão modelo)? | `plataforma_v2_modelo` 75 → `segue_oportunidade_modelo` 75 | +0 [+0; +2] | +0,0% [+0,0%; +2,7%] | **não passa** |

## Curvas

![Espera p90](p90.svg)

![Utilização](utilizacao.svg)

## Replays

- `replay_segue_oportunidade_historico_x_plataforma_v2_historico.html`: segue_oportunidade_historico contra plataforma_v2_historico, N = 75, mesma semente
- `replay_segue_oportunidade_embaralhado_x_segue_oportunidade_historico.html`: segue_oportunidade_embaralhado contra segue_oportunidade_historico, N = 75, mesma semente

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
uv run urbansim compare scenarios/base.yaml --profile ride_hailing --workers 12 --variants scenarios/ab_plataforma.yaml
```

7000 simulações.
