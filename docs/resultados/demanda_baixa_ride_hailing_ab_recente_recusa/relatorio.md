# N\* por comportamento dos motoristas: demanda_baixa · perfil `ride_hailing`

> Gerado por `urbansim compare` em 25/11/2026. Metas PROPOSTAS (DECISOES.md); precisão de N\*
> aprovada de ±3 veículos (P2). Ver PLANO §6 e MULTIAGENTE.md.

Mesmo cenário, mesma demanda e mesmas sementes. Só muda quem decide para onde vai o carro livre.

| Comportamento | N\* | IC 95% | p90 em N\* (min) | Utilização | Km vazio | Km reposicionando | Carros a menos que `parado` | Preço da anarquia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `segue_oportunidade` | **49** | [47, 51] | 6.90 | 50.0% | 53.3% | 42.3% | — | 1.07 |
| `segue_oportunidade_historico` | **47** | [45, 48] | 6.80 | 51.9% | 44.7% | 31.7% | — | 1.02 |
| `segue_oportunidade_recente` | **47** | [47, 50] | 6.98 | 52.0% | 52.1% | 40.7% | — | 1.02 |
| `plataforma_v2_historico` | **46** | [44, 47] | 6.73 | 52.9% | 45.7% | 32.8% | — | — |
| `plataforma_v2_recente` | **46** | [45, 47] | 6.89 | 53.0% | 48.2% | 35.8% | — | 1.00 |
| `segue_oportunidade_historico_recusa` | **47** | [46, 48] | 6.92 | 50.9% | 44.3% | 31.9% | — | 1.02 |
| `plataforma_v2_historico_recusa` | **46** | [44, 47] | 6.74 | 52.2% | 45.6% | 33.4% | — | 1.00 |

Meta: espera p90 ≤ 7.0 min e abandono ≤ 5%.

## Preço da anarquia (N\* do motorista autônomo / N\* de `plataforma_v2_historico`)

- `segue_oportunidade`: 49 / 46 = **1.07**
- `segue_oportunidade_historico`: 47 / 46 = **1.02**
- `segue_oportunidade_recente`: 47 / 46 = **1.02**
- `segue_oportunidade_historico_recusa`: 47 / 46 = **1.02**

## Teste A/B (IC 95% pareado, efeito mínimo 1%)

Bootstrap com as **mesmas** sementes nos dois braços em cada linha (40 sementes comuns ou mais). Δ = N\*_b − N\*_a. Passa se o IC da Δ relativa ficar inteiro além do efeito mínimo no sentido da pergunta; **empate** se ficar inteiro dentro de ±1%; nos gates de não inferioridade (`nao_pior`), passa se o IC ficar inteiro abaixo de +1%. Critério registrado antes de rodar (PLANO §10.5 e §12.3).

| Gate | Pergunta | a → b (N\*) | Δ veículos [IC] | Δ relativa [IC] | Resultado |
| --- | --- | --- | --- | --- | --- |
| E1 | O recente corrige o centro_movel? (motorista) | `segue_oportunidade_historico` 47 → `segue_oportunidade_recente` 47 | +0 [-1; +2] | +0,0% [-2,0%; +4,4%] | **não passa** |
| E1p | … e para a plataforma? | `plataforma_v2_historico` 46 → `plataforma_v2_recente` 46 | +0 [-1; +2] | +0,0% [-2,2%; +4,3%] | **não passa** |
| E2 | O recente não piora? (motorista) | `segue_oportunidade_historico` 47 → `segue_oportunidade_recente` 47 | +0 [-1; +2] | +0,0% [-2,0%; +4,4%] | **não passa** |
| E2p | … e para a plataforma? | `plataforma_v2_historico` 46 → `plataforma_v2_recente` 46 | +0 [-1; +2] | +0,0% [-2,2%; +4,3%] | **não passa** |
| E3 | O recente ganha da memória crua? | `segue_oportunidade` 49 → `segue_oportunidade_recente` 47 | -2 [-3; +0] | -4,1% [-6,0%; +0,0%] | **não passa** |
| Q3r | A coordenação rende com o recente? | `plataforma_v2_recente` 46 → `segue_oportunidade_recente` 47 | +1 [+0; +3] | +2,2% [+0,0%; +6,7%] | **não passa** |
| D2a | A recusa custa carros? (motorista) | `segue_oportunidade_historico` 47 → `segue_oportunidade_historico_recusa` 47 | +0 [-1; +1] | +0,0% [-2,1%; +2,2%] | **não passa** |
| D2p | … e com a plataforma? | `plataforma_v2_historico` 46 → `plataforma_v2_historico_recusa` 46 | +0 [-2; +1] | +0,0% [-4,3%; +2,2%] | **não passa** |
| Q3d | A coordenação rende quando o motorista recusa? | `plataforma_v2_historico_recusa` 46 → `segue_oportunidade_historico_recusa` 47 | +1 [+0; +4] | +2,2% [+0,0%; +9,1%] | **não passa** |

## Curvas

![Espera p90](p90.svg)

![Utilização](utilizacao.svg)

## Replays

- `replay_segue_oportunidade_historico_x_segue_oportunidade_recente.html`: segue_oportunidade_historico contra segue_oportunidade_recente, N = 46, mesma semente
- `replay_segue_oportunidade_historico_recusa_x_plataforma_v2_historico_recusa.html`: segue_oportunidade_historico_recusa contra plataforma_v2_historico_recusa, N = 46, mesma semente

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

- `segue_oportunidade`: a faixa analítica (21, 48) não continha N* = 49

## Como reproduzir

```bash
uv run urbansim compare scenarios/demanda_baixa.yaml --profile ride_hailing --workers 12 --variants scenarios/ab_recente_recusa.yaml
```

4280 simulações.
