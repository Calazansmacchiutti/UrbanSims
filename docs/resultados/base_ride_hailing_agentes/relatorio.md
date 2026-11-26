# N\* por comportamento dos motoristas: base · perfil `ride_hailing`

> Gerado por `urbansim compare` em 24/11/2026. Metas PROPOSTAS (DECISOES.md); precisão de N\*
> aprovada de ±3 veículos (P2). Ver PLANO §6 e MULTIAGENTE.md.

Mesmo cenário, mesma demanda e mesmas sementes. Só muda quem decide para onde vai o carro livre.

| Comportamento | N\* | IC 95% | p90 em N\* (min) | Utilização | Km vazio | Km reposicionando | Carros a menos que `parado` | Preço da anarquia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `parado` | **111** | [108, 114] | 7.00 | 45.1% | 19.5% | 0.0% | — | 1.39 |
| `segue_demanda` | **102** | [99, 106] | 6.99 | 49.3% | 47.8% | 36.0% | 9 a menos | 1.27 |
| `segue_oportunidade` | **79** | [76, 81] | 6.83 | 64.6% | 40.5% | 26.9% | 32 a menos | 0.99 |
| `plataforma` | **80** | [78, 83] | 6.69 | 63.3% | 45.5% | 33.7% | 31 a menos | — |

Meta: espera p90 ≤ 7.0 min e abandono ≤ 5%.

## Preço da anarquia (N\* do motorista autônomo / N\* da plataforma)

- `segue_demanda`: 102 / 80 = **1.27**
- `segue_oportunidade`: 79 / 80 = **0.99**

## Curvas

![Espera p90](p90.svg)

![Utilização](utilizacao.svg)

## Replays

- `replay_parado_x_oportunidade.html`: parado contra segue_oportunidade, N = 79, mesma semente
- `replay_demanda_x_oportunidade.html`: manada contra equilíbrio, N = 79, mesma semente
- `replay_oportunidade_x_plataforma.html`: motoristas sozinhos contra a plataforma, N = 79, mesma semente

Clique num carro para ver a ficha: o que ele observou e o que decidiu.

## Comportamentos

| Nome | Quem decide | O que vê |
| --- | --- | --- |
| `parado` | ninguém | — (fica onde deixou o passageiro) |
| `segue_demanda` | cada motorista | pedidos dos últimos 15 min por zona |
| `segue_oportunidade` | cada motorista | pedidos e carros livres por zona |
| `plataforma` | a plataforma, por todos | a frota inteira; divide os livres na proporção da demanda (problema de transporte) |

Zonas de 1.5 km; rodada de 0.5 min; reconsideração a cada
5 min parado; temperatura do logit 2.0 min.

## Avisos

- `parado`: a faixa analítica (41, 84) não continha N* = 111
- `segue_demanda`: IC de N* com meia-largura 3.5 > 3.0 veículo mesmo com 200 réplicas
- `segue_demanda`: a faixa analítica (41, 84) não continha N* = 102

## Como reproduzir

```bash
uv run urbansim compare scenarios/base.yaml --profile ride_hailing --workers 12
```

29850 simulações.
