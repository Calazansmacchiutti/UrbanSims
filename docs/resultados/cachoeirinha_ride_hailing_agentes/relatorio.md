# N\* por comportamento dos motoristas: cachoeirinha · perfil `ride_hailing`

> Gerado por `urbansim compare` em 25/11/2026. Metas PROPOSTAS (DECISOES.md); precisão de N\*
> aprovada de ±3 veículos (P2). Ver PLANO §6 e MULTIAGENTE.md.

Mesmo cenário, mesma demanda e mesmas sementes. Só muda quem decide para onde vai o carro livre.

| Comportamento | N\* | IC 95% | p90 em N\* (min) | Utilização | Km vazio | Km reposicionando | Carros a menos que `parado` | Preço da anarquia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `parado` | **17** | [16, 18] | 6.67 | 61.9% | 40.1% | 0.0% | — | 1.21 |
| `segue_demanda` | **15** | [14, 16] | 6.10 | 64.4% | 50.0% | 22.3% | 2 a menos | 1.07 |
| `segue_oportunidade` | **14** | [14, 15] | 6.53 | 69.9% | 50.3% | 21.2% | 3 a menos | 1.00 |
| `plataforma` | **14** | [14, 15] | 6.55 | 69.7% | 52.1% | 24.1% | 3 a menos | — |

Meta: espera p90 ≤ 7.0 min e abandono ≤ 5%.

## Preço da anarquia (N\* do motorista autônomo / N\* de `plataforma`)

- `segue_demanda`: 15 / 14 = **1.07**
- `segue_oportunidade`: 14 / 14 = **1.00**



## Curvas

![Espera p90](p90.svg)

![Utilização](utilizacao.svg)

## Replays

- `replay_parado_x_oportunidade.html`: parado contra segue_oportunidade, N = 14, mesma semente
- `replay_demanda_x_oportunidade.html`: manada contra equilíbrio, N = 14, mesma semente
- `replay_oportunidade_x_plataforma.html`: motoristas sozinhos contra a plataforma, N = 14, mesma semente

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

- nenhum

## Como reproduzir

```bash
uv run urbansim compare scenarios/cachoeirinha.yaml --profile ride_hailing --workers 12
```

600 simulações.
