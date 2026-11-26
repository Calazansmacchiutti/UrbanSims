# N\* por comportamento dos motoristas: base · perfil `ride_hailing`

> Gerado por `urbansim compare` em 25/11/2026. Metas PROPOSTAS (DECISOES.md); precisão de N\*
> aprovada de ±3 veículos (P2). Ver PLANO §6 e MULTIAGENTE.md.

Mesmo cenário, mesma demanda e mesmas sementes. Só muda quem decide para onde vai o carro livre.

| Comportamento | N\* | IC 95% | p90 em N\* (min) | Utilização | Km vazio | Km reposicionando | Carros a menos que `parado` | Preço da anarquia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `plataforma` | **77** | [76, 80] | 6.97 | 64.4% | 45.4% | 32.8% | — | 1.03 |
| `plataforma_historico` | **76** | [75, 78] | 6.86 | 64.9% | 43.0% | 30.1% | — | 1.01 |
| `plataforma_modelo` | **76** | [75, 78] | 6.89 | 64.7% | 42.7% | 29.7% | — | 1.01 |
| `plataforma_modelo_B` | **76** | [74, 77] | 6.87 | 64.9% | 41.3% | 28.0% | — | 1.01 |
| `plataforma_modelo_BC` | **75** | [74, 76] | 6.86 | 65.7% | 41.0% | 27.6% | — | 1.00 |
| `plataforma_v2` | **75** | [73, 76] | 6.63 | 65.6% | 37.8% | 24.0% | — | — |
| `plataforma_v2_historico` | **75** | [73, 76] | 6.65 | 65.8% | 37.7% | 23.6% | — | 1.00 |
| `segue_oportunidade` | **77** | [75, 78] | 6.71 | 64.5% | 40.7% | 27.1% | — | 1.03 |
| `segue_oportunidade_historico` | **75** | [74, 77] | 6.98 | 66.1% | 36.4% | 21.9% | — | 1.00 |
| `segue_oportunidade_modelo` | **75** | [73, 77] | 6.93 | 65.6% | 35.7% | 21.3% | — | 1.00 |

Meta: espera p90 ≤ 7.0 min e abandono ≤ 5%.

## Preço da anarquia (N\* do motorista autônomo / N\* de `plataforma_v2`)

- `segue_oportunidade`: 77 / 75 = **1.03**
- `segue_oportunidade_historico`: 75 / 75 = **1.00**
- `segue_oportunidade_modelo`: 75 / 75 = **1.00**

## Curvas

![Espera p90](p90.svg)

![Utilização](utilizacao.svg)

## Replays

- `replay_plataforma_x_plataforma_v2.html`: plataforma contra plataforma_v2, N = 75, mesma semente
- `replay_segue_oportunidade_modelo_x_plataforma_v2.html`: segue_oportunidade_modelo contra plataforma_v2, N = 75, mesma semente

Clique num carro para ver a ficha: o que ele observou e o que decidiu.

## Variantes

| Nome | O que muda em `drivers:` |
| --- | --- |
| `plataforma` | `behavior: plataforma` |
| `plataforma_historico` | `behavior: plataforma`, `demand_view: historico` |
| `plataforma_modelo` | `behavior: plataforma`, `demand_view: modelo` |
| `plataforma_modelo_B` | `behavior: plataforma`, `demand_view: modelo`, `platform.count_incoming: True` |
| `plataforma_modelo_BC` | `behavior: plataforma`, `demand_view: modelo`, `platform.count_incoming: True`, `platform.target_exponent: 0.667` |
| `plataforma_v2` | `behavior: plataforma`, `demand_view: modelo`, `platform.count_incoming: True`, `platform.target_exponent: 0.667`, `platform.max_travel_min: 15` |
| `plataforma_v2_historico` | `behavior: plataforma`, `demand_view: historico`, `platform.count_incoming: True`, `platform.target_exponent: 0.667`, `platform.max_travel_min: 15` |
| `segue_oportunidade` | `behavior: segue_oportunidade` |
| `segue_oportunidade_historico` | `behavior: segue_oportunidade`, `demand_view: historico` |
| `segue_oportunidade_modelo` | `behavior: segue_oportunidade`, `demand_view: modelo` |

Zonas de 1.5 km; rodada de 0.5 min; reconsideração a cada
5 min parado; temperatura do logit 2.0 min.

## Avisos

- nenhum

## Como reproduzir

```bash
uv run urbansim compare scenarios/base.yaml --profile ride_hailing --workers 12 --variants scenarios/variantes_plataforma.yaml
```

6400 simulações.
