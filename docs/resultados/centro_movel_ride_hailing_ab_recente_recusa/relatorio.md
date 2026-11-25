# N\* por comportamento dos motoristas: centro_movel · perfil `ride_hailing`

> Gerado por `urbansim compare` em 25/11/2026. Metas PROPOSTAS (DECISOES.md); precisão de N\*
> aprovada de ±3 veículos (P2). Ver PLANO §6 e MULTIAGENTE.md.

Mesmo cenário, mesma demanda e mesmas sementes. Só muda quem decide para onde vai o carro livre.

| Comportamento | N\* | IC 95% | p90 em N\* (min) | Utilização | Km vazio | Km reposicionando | Carros a menos que `parado` | Preço da anarquia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `segue_oportunidade` | **82** | [79, 84] | 6.88 | 60.7% | 43.7% | 31.5% | — | 0.92 |
| `segue_oportunidade_historico` | **96** | [92, 98] | 6.79 | 51.3% | 41.7% | 29.9% | — | 1.08 |
| `segue_oportunidade_recente` | **82** | [80, 84] | 6.86 | 60.4% | 43.9% | 32.2% | — | 0.92 |
| `plataforma_v2_historico` | **89** | [87, 91] | 6.95 | 55.2% | 42.8% | 30.7% | — | — |
| `plataforma_v2_recente` | **83** | [81, 85] | 6.91 | 59.3% | 42.2% | 30.1% | — | 0.93 |
| `segue_oportunidade_historico_recusa` | **93** | [92, 97] | 7.00 | 51.8% | 40.9% | 29.3% | — | 1.04 |
| `plataforma_v2_historico_recusa` | **87** | [85, 90] | 6.89 | 55.9% | 42.1% | 30.6% | — | 0.98 |

Meta: espera p90 ≤ 7.0 min e abandono ≤ 5%.

## Preço da anarquia (N\* do motorista autônomo / N\* de `plataforma_v2_historico`)

- `segue_oportunidade`: 82 / 89 = **0.92**
- `segue_oportunidade_historico`: 96 / 89 = **1.08**
- `segue_oportunidade_recente`: 82 / 89 = **0.92**
- `segue_oportunidade_historico_recusa`: 93 / 89 = **1.04**

## Teste A/B (IC 95% pareado, efeito mínimo 1%)

Bootstrap com as **mesmas** sementes nos dois braços em cada linha (40 sementes comuns ou mais). Δ = N\*_b − N\*_a. Passa se o IC da Δ relativa ficar inteiro além do efeito mínimo no sentido da pergunta; **empate** se ficar inteiro dentro de ±1%; nos gates de não inferioridade (`nao_pior`), passa se o IC ficar inteiro abaixo de +1%. Critério registrado antes de rodar (PLANO §10.5 e §12.3).

| Gate | Pergunta | a → b (N\*) | Δ veículos [IC] | Δ relativa [IC] | Resultado |
| --- | --- | --- | --- | --- | --- |
| E1 | O recente corrige o centro_movel? (motorista) | `segue_oportunidade_historico` 96 → `segue_oportunidade_recente` 82 | -14 [-15; -11] | -14,6% [-15,8%; -11,8%] | **passa** |
| E1p | … e para a plataforma? | `plataforma_v2_historico` 89 → `plataforma_v2_recente` 83 | -6 [-7; -5] | -6,7% [-8,0%; -5,6%] | **passa** |
| E2 | O recente não piora? (motorista) | `segue_oportunidade_historico` 96 → `segue_oportunidade_recente` 82 | -14 [-15; -11] | -14,6% [-15,8%; -11,8%] | **passa** |
| E2p | … e para a plataforma? | `plataforma_v2_historico` 89 → `plataforma_v2_recente` 83 | -6 [-7; -5] | -6,7% [-8,0%; -5,6%] | **passa** |
| E3 | O recente ganha da memória crua? | `segue_oportunidade` 82 → `segue_oportunidade_recente` 82 | +0 [-1; +1] | +0,0% [-1,2%; +1,3%] | **não passa** |
| Q3r | A coordenação rende com o recente? | `plataforma_v2_recente` 83 → `segue_oportunidade_recente` 82 | -1 [-2; +0] | -1,2% [-2,4%; +0,0%] | **não passa** |
| D2a | A recusa custa carros? (motorista) | `segue_oportunidade_historico` 96 → `segue_oportunidade_historico_recusa` 94 | -2 [-3; +0] | -2,1% [-3,1%; +0,0%] | **não passa** |
| D2p | … e com a plataforma? | `plataforma_v2_historico` 89 → `plataforma_v2_historico_recusa` 87 | -2 [-3; -1] | -2,2% [-3,4%; -1,1%] | **não passa** |
| Q3d | A coordenação rende quando o motorista recusa? | `plataforma_v2_historico_recusa` 87 → `segue_oportunidade_historico_recusa` 94 | +7 [+5; +9] | +8,0% [+5,6%; +10,3%] | **passa** |

## Curvas

![Espera p90](p90.svg)

![Utilização](utilizacao.svg)

## Replays

- `replay_segue_oportunidade_historico_x_segue_oportunidade_recente.html`: segue_oportunidade_historico contra segue_oportunidade_recente, N = 89, mesma semente
- `replay_segue_oportunidade_historico_recusa_x_plataforma_v2_historico_recusa.html`: segue_oportunidade_historico_recusa contra plataforma_v2_historico_recusa, N = 89, mesma semente

Clique num carro para ver a ficha: o que ele observou e o que decidiu.

## Variantes

| Nome | O que muda em `drivers:` |
| --- | --- |
| `segue_oportunidade` | `behavior: segue_oportunidade` |
| `segue_oportunidade_historico` | `behavior: segue_oportunidade`, `demand_view: historico` |
| `segue_oportunidade_recente` | `behavior: segue_oportunidade`, `demand_view: recente` |
| `plataforma_v2_historico` | `behavior: plataforma`, `demand_view: historico`, `platform.count_incoming: True`, `platform.target_exponent: 0.667`, `platform.max_travel_min: 15` |
| `plataforma_v2_recente` | `behavior: plataforma`, `demand_view: recente`, `platform.count_incoming: True`, `platform.target_exponent: 0.667`, `platform.max_travel_min: 15` |
| `segue_oportunidade_historico_recusa` | `behavior: segue_oportunidade`, `demand_view: historico`, `reject_pickup_min: [4, 12]` |
| `plataforma_v2_historico_recusa` | `behavior: plataforma`, `demand_view: historico`, `reject_pickup_min: [4, 12]`, `platform.count_incoming: True`, `platform.target_exponent: 0.667`, `platform.max_travel_min: 15` |

Zonas de 1.5 km; rodada de 0.5 min; reconsideração a cada
5 min parado; temperatura do logit 2.0 min.

## Avisos

- `segue_oportunidade_historico`: a faixa analítica (42, 85) não continha N* = 96
- `plataforma_v2_historico`: a faixa analítica (42, 85) não continha N* = 89
- `segue_oportunidade_historico_recusa`: a faixa analítica (42, 85) não continha N* = 93
- `plataforma_v2_historico_recusa`: a faixa analítica (42, 85) não continha N* = 87

## Como reproduzir

```bash
uv run urbansim compare scenarios/centro_movel.yaml --profile ride_hailing --workers 12 --variants scenarios/ab_recente_recusa.yaml
```

5960 simulações.
