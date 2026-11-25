# N\* por comportamento dos motoristas: cachoeirinha · perfil `ride_hailing`

> Gerado por `urbansim compare` em 25/11/2026. Metas PROPOSTAS (DECISOES.md); precisão de N\*
> aprovada de ±3 veículos (P2). Ver PLANO §6 e MULTIAGENTE.md.

Mesmo cenário, mesma demanda e mesmas sementes. Só muda quem decide para onde vai o carro livre.

| Comportamento | N\* | IC 95% | p90 em N\* (min) | Utilização | Km vazio | Km reposicionando | Carros a menos que `parado` | Preço da anarquia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `plataforma` | **15** | [14, 15] | 6.00 | 63.3% | 52.7% | 28.2% | — | 1.00 |
| `plataforma_v2_memoria` | **15** | [14, 15] | 6.02 | 63.7% | 52.4% | 27.2% | — | 1.00 |
| `plataforma_v2_historico` | **15** | [14, 15] | 5.68 | 62.9% | 50.5% | 25.7% | — | — |
| `plataforma_v2_modelo` | **14** | [14, 15] | 6.98 | 69.2% | 49.8% | 20.6% | — | 0.93 |
| `plataforma_v2_uniforme` | **16** | [15, 17] | 6.79 | 64.8% | 53.2% | 21.9% | — | 1.07 |
| `plataforma_v2_embaralhado` | **16** | [15, 16] | 5.78 | 61.4% | 53.4% | 26.6% | — | 1.07 |
| `segue_oportunidade` | **15** | [14, 15] | 6.01 | 63.4% | 50.5% | 25.0% | — | 1.00 |
| `segue_oportunidade_historico` | **15** | [14, 15] | 5.74 | 62.3% | 48.5% | 23.3% | — | 1.00 |
| `segue_oportunidade_modelo` | **14** | [14, 15] | 6.98 | 68.7% | 47.7% | 18.3% | — | 0.93 |
| `segue_oportunidade_uniforme` | **16** | [15, 16] | 6.13 | 62.3% | 51.1% | 22.0% | — | 1.07 |
| `segue_oportunidade_embaralhado` | **16** | [15, 16] | 6.27 | 62.5% | 50.8% | 21.1% | — | 1.07 |

Meta: espera p90 ≤ 7.0 min e abandono ≤ 5%.

## Preço da anarquia (N\* do motorista autônomo / N\* de `plataforma_v2_historico`)

- `segue_oportunidade`: 15 / 15 = **1.00**
- `segue_oportunidade_historico`: 15 / 15 = **1.00**
- `segue_oportunidade_modelo`: 14 / 15 = **0.93**
- `segue_oportunidade_uniforme`: 16 / 15 = **1.07**
- `segue_oportunidade_embaralhado`: 16 / 15 = **1.07**

## Teste A/B (IC 95% pareado, efeito mínimo 1%)

Bootstrap com as **mesmas** sementes nos dois braços em cada linha (40 sementes comuns ou mais). Δ = N\*_b − N\*_a. Passa se o IC da Δ relativa ficar inteiro além do efeito mínimo no sentido da pergunta; **empate** se ficar inteiro dentro de ±1%; nos gates de não inferioridade (`nao_pior`), passa se o IC ficar inteiro abaixo de +1%. Critério registrado antes de rodar (PLANO §10.5 e §12.3).

| Gate | Pergunta | a → b (N\*) | Δ veículos [IC] | Δ relativa [IC] | Resultado |
| --- | --- | --- | --- | --- | --- |
| Q1 | A plataforma v2 ganha da E15? | `plataforma` 15 → `plataforma_v2_historico` 15 | +0 [-1; +0] | +0,0% [-6,7%; +0,0%] | **não passa** |
| Q2m | A previsão rende para o motorista? | `segue_oportunidade` 15 → `segue_oportunidade_historico` 15 | +0 [-1; +1] | +0,0% [-6,7%; +7,1%] | **não passa** |
| Q2m-u | … e vence o controle sem padrão? | `segue_oportunidade_uniforme` 16 → `segue_oportunidade_historico` 15 | -1 [-2; -1] | -6,2% [-12,5%; -6,2%] | **passa** · controle de Q2m |
| Q2m-e | … e vence o controle embaralhado? | `segue_oportunidade_embaralhado` 16 → `segue_oportunidade_historico` 15 | -1 [-2; +0] | -6,2% [-12,5%; +0,0%] | **não passa** · controle de Q2m |
| Q2p | A previsão rende para a plataforma? | `plataforma_v2_memoria` 15 → `plataforma_v2_historico` 15 | +0 [-1; +0] | +0,0% [-6,7%; +0,0%] | **não passa** |
| Q2p-u | … e vence o controle sem padrão? | `plataforma_v2_uniforme` 16 → `plataforma_v2_historico` 15 | -1 [-2; -1] | -6,2% [-12,5%; -6,2%] | **passa** · controle de Q2p |
| Q2p-e | … e vence o controle embaralhado? | `plataforma_v2_embaralhado` 16 → `plataforma_v2_historico` 15 | -1 [-2; +0] | -6,2% [-12,5%; +0,0%] | **não passa** · controle de Q2p |
| Q3 | A coordenação rende (previsão historico)? | `plataforma_v2_historico` 15 → `segue_oportunidade_historico` 15 | +0 [-1; +1] | +0,0% [-6,7%; +7,1%] | **não passa** |
| Q3o | A coordenação rende (previsão modelo)? | `plataforma_v2_modelo` 14 → `segue_oportunidade_modelo` 14 | +0 [-1; +1] | +0,0% [-6,7%; +7,1%] | **não passa** |

## Curvas

![Espera p90](p90.svg)

![Utilização](utilizacao.svg)

## Replays

- `replay_segue_oportunidade_historico_x_plataforma_v2_historico.html`: segue_oportunidade_historico contra plataforma_v2_historico, N = 15, mesma semente
- `replay_segue_oportunidade_embaralhado_x_segue_oportunidade_historico.html`: segue_oportunidade_embaralhado contra segue_oportunidade_historico, N = 15, mesma semente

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
uv run urbansim compare scenarios/cachoeirinha.yaml --profile ride_hailing --workers 12 --variants scenarios/ab_plataforma.yaml
```

6600 simulações.
