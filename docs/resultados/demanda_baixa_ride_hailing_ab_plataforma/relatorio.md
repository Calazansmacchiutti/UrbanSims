# N\* por comportamento dos motoristas: demanda_baixa · perfil `ride_hailing`

> Gerado por `urbansim compare` em 25/11/2026. Metas PROPOSTAS (DECISOES.md); precisão de N\*
> aprovada de ±3 veículos (P2). Ver PLANO §6 e MULTIAGENTE.md.

Mesmo cenário, mesma demanda e mesmas sementes. Só muda quem decide para onde vai o carro livre.

| Comportamento | N\* | IC 95% | p90 em N\* (min) | Utilização | Km vazio | Km reposicionando | Carros a menos que `parado` | Preço da anarquia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `plataforma` | **50** | [49, 51] | 6.90 | 48.6% | 58.0% | 48.4% | — | 1.09 |
| `plataforma_v2_memoria` | **47** | [46, 48] | 6.92 | 52.2% | 49.9% | 37.7% | — | 1.02 |
| `plataforma_v2_historico` | **46** | [44, 47] | 6.73 | 52.9% | 45.7% | 32.8% | — | — |
| `plataforma_v2_modelo` | **46** | [45, 47] | 6.70 | 52.5% | 45.9% | 33.6% | — | 1.00 |
| `plataforma_v2_uniforme` | **52** | [51, 53] | 6.83 | 46.4% | 45.0% | 32.7% | — | 1.13 |
| `plataforma_v2_embaralhado` | **47** | [46, 48] | 6.71 | 51.9% | 43.3% | 29.9% | — | 1.02 |
| `segue_oportunidade` | **49** | [47, 51] | 6.90 | 50.0% | 53.3% | 42.3% | — | 1.07 |
| `segue_oportunidade_historico` | **47** | [45, 48] | 6.80 | 51.9% | 44.7% | 31.7% | — | 1.02 |
| `segue_oportunidade_modelo` | **47** | [46, 48] | 6.82 | 51.2% | 42.9% | 30.3% | — | 1.02 |
| `segue_oportunidade_uniforme` | **47** | [46, 48] | 6.96 | 51.9% | 37.7% | 22.7% | — | 1.02 |
| `segue_oportunidade_embaralhado` | **48** | [47, 51] | 6.87 | 51.2% | 42.5% | 28.5% | — | 1.04 |

Meta: espera p90 ≤ 7.0 min e abandono ≤ 5%.

## Preço da anarquia (N\* do motorista autônomo / N\* de `plataforma_v2_historico`)

- `segue_oportunidade`: 49 / 46 = **1.07**
- `segue_oportunidade_historico`: 47 / 46 = **1.02**
- `segue_oportunidade_modelo`: 47 / 46 = **1.02**
- `segue_oportunidade_uniforme`: 47 / 46 = **1.02**
- `segue_oportunidade_embaralhado`: 48 / 46 = **1.04**

## Teste A/B (IC 95% pareado, efeito mínimo 1%)

Bootstrap com as **mesmas** sementes nos dois braços em cada linha (40 sementes comuns ou mais). Δ = N\*_b − N\*_a. Passa se o IC da Δ relativa ficar inteiro além do efeito mínimo no sentido da pergunta; **empate** se ficar inteiro dentro de ±1%. Critério registrado antes de rodar (PLANO §10.5).

| Gate | Pergunta | a → b (N\*) | Δ veículos [IC] | Δ relativa [IC] | Resultado |
| --- | --- | --- | --- | --- | --- |
| Q1 | A plataforma v2 ganha da E15? | `plataforma` 50 → `plataforma_v2_historico` 46 | -4 [-6; -3] | -8,0% [-11,8%; -6,1%] | **passa** |
| Q2m | A previsão rende para o motorista? | `segue_oportunidade` 49 → `segue_oportunidade_historico` 47 | -2 [-4; +0] | -4,1% [-7,8%; +0,0%] | **não passa** |
| Q2m-u | … e vence o controle sem padrão? | `segue_oportunidade_uniforme` 47 → `segue_oportunidade_historico` 47 | +0 [-1; +1] | +0,0% [-2,2%; +2,2%] | **não passa** · controle de Q2m |
| Q2m-e | … e vence o controle embaralhado? | `segue_oportunidade_embaralhado` 48 → `segue_oportunidade_historico` 47 | -1 [-3; +0] | -2,1% [-6,0%; +0,0%] | **não passa** · controle de Q2m |
| Q2p | A previsão rende para a plataforma? | `plataforma_v2_memoria` 47 → `plataforma_v2_historico` 46 | -1 [-3; +0] | -2,1% [-6,4%; +0,0%] | **não passa** |
| Q2p-u | … e vence o controle sem padrão? | `plataforma_v2_uniforme` 52 → `plataforma_v2_historico` 46 | -6 [-8; -5] | -11,5% [-15,1%; -9,6%] | **passa** · controle de Q2p |
| Q2p-e | … e vence o controle embaralhado? | `plataforma_v2_embaralhado` 47 → `plataforma_v2_historico` 46 | -1 [-2; +0] | -2,1% [-4,3%; +0,0%] | **não passa** · controle de Q2p |
| Q3 | A coordenação rende (previsão historico)? | `plataforma_v2_historico` 46 → `segue_oportunidade_historico` 47 | +1 [+0; +3] | +2,2% [+0,0%; +6,8%] | **não passa** |
| Q3o | A coordenação rende (previsão modelo)? | `plataforma_v2_modelo` 46 → `segue_oportunidade_modelo` 47 | +1 [+0; +2] | +2,2% [+0,0%; +4,4%] | **não passa** |

## Curvas

![Espera p90](p90.svg)

![Utilização](utilizacao.svg)

## Replays

- `replay_segue_oportunidade_historico_x_plataforma_v2_historico.html`: segue_oportunidade_historico contra plataforma_v2_historico, N = 46, mesma semente
- `replay_segue_oportunidade_embaralhado_x_segue_oportunidade_historico.html`: segue_oportunidade_embaralhado contra segue_oportunidade_historico, N = 46, mesma semente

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

- `plataforma`: a faixa analítica (21, 48) não continha N* = 50
- `plataforma_v2_uniforme`: a faixa analítica (21, 48) não continha N* = 52
- `segue_oportunidade`: a faixa analítica (21, 48) não continha N* = 49

## Como reproduzir

```bash
uv run urbansim compare scenarios/demanda_baixa.yaml --profile ride_hailing --workers 12 --variants scenarios/ab_plataforma.yaml
```

6880 simulações.
