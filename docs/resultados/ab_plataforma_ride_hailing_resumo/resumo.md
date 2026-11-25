# Teste A/B em 4 desenhos · perfil `ride_hailing`

> Gerado por `urbansim compare` em 25/11/2026. Critério registrado antes de rodar (PLANO §10.5):
> IC 95% pareado da diferença relativa de N\*, efeito mínimo de 1%. O desenho
> `base` decide; os outros dizem se a conclusão generaliza.

## Gates por desenho

Cada célula: resultado, Δ relativa e IC. **passa** = IC inteiro além de 1% no sentido da pergunta;
**empate** = IC inteiro dentro de ±1%; **não passa** = o resto. Um gate de controle (`veto_de`)
que não passa veta o gate que ele controla.

| Gate | Pergunta | `base` | `centro_movel` | `demanda_baixa` | `despacho_lote` |
| --- | --- | --- | --- | --- | --- |
| Q1 | A plataforma v2 ganha da E15? | **passa** -2,6% [-5,1%; -2,6%] | **não passa** +4,7% [+4,7%; +8,2%] | **passa** -8,0% [-11,8%; -6,1%] | **passa** -3,8% [-6,2%; -3,8%] |
| Q2m | A previsão rende para o motorista? | **não passa** -2,6% [-2,6%; +0,0%] | **não passa** +17,1% [+13,4%; +19,5%] | **não passa** -4,1% [-7,8%; +0,0%] | **não passa** -2,6% [-2,6%; +0,0%] |
| Q2m-u | … e vence o controle sem padrão? | **passa** -2,6% [-3,9%; -1,3%] | **não passa** +4,3% [+1,1%; +6,5%] | **não passa** +0,0% [-2,2%; +2,2%] | **passa** -2,6% [-3,8%; -1,3%] |
| Q2m-e | … e vence o controle embaralhado? | **passa** -5,1% [-5,1%; -2,5%] | **não passa** +2,1% [-1,1%; +4,3%] | **não passa** -2,1% [-6,0%; +0,0%] | **passa** -5,0% [-6,2%; -2,5%] |
| Q2p | A previsão rende para a plataforma? | **passa** -1,3% [-3,8%; -1,3%] | **não passa** +6,0% [+4,7%; +7,2%] | **não passa** -2,1% [-6,4%; +0,0%] | **não passa** -2,6% [-3,8%; +0,0%] |
| Q2p-u | … e vence o controle sem padrão? | **passa** -2,6% [-5,1%; -1,3%] | **passa** -6,3% [-9,1%; -4,3%] | **passa** -11,5% [-15,1%; -9,6%] | **passa** -2,6% [-3,9%; -1,3%] |
| Q2p-e | … e vence o controle embaralhado? | **passa** -2,6% [-3,9%; -1,3%] | **não passa** -1,1% [-1,1%; +1,1%] | **não passa** -2,1% [-4,3%; +0,0%] | **não passa** -1,3% [-3,8%; +0,0%] |
| Q3 | A coordenação rende (previsão historico)? | **não passa** +0,0% [+0,0%; +2,7%] | **passa** +7,9% [+4,5%; +9,1%] | **não passa** +2,2% [+0,0%; +6,8%] | **não passa** +0,0% [+0,0%; +2,6%] |
| Q3o | A coordenação rende (previsão modelo)? | **não passa** +0,0% [+0,0%; +2,7%] | **não passa** -3,7% [-5,0%; -2,4%] | **não passa** +2,2% [+0,0%; +4,4%] | **não passa** +1,3% [+0,0%; +2,7%] |

![Floresta](floresta.svg)

Ponto cheio = passa; vazio = não passa ou empate.

## N\* por variante e desenho (IC 95% de cada um, não pareado)

| Variante | `base` | `centro_movel` | `demanda_baixa` | `despacho_lote` |
| --- | --- | --- | --- | --- |
| `plataforma` | 77 [76, 80] | 85 [82, 86] | 50 [49, 51] | 79 [77, 80] |
| `plataforma_v2_memoria` | 76 [75, 77] | 84 [82, 86] | 47 [46, 48] | 78 [76, 79] |
| `plataforma_v2_historico` | 75 [73, 76] | 89 [87, 91] | 46 [44, 47] | 76 [74, 77] |
| `plataforma_v2_modelo` | 75 [73, 76] | 81 [78, 83] | 46 [45, 47] | 75 [74, 76] |
| `plataforma_v2_uniforme` | 77 [76, 79] | 97 [93, 99] | 52 [51, 53] | 78 [76, 80] |
| `plataforma_v2_embaralhado` | 77 [75, 78] | 90 [87, 92] | 47 [46, 48] | 77 [76, 79] |
| `segue_oportunidade` | 77 [75, 78] | 82 [79, 84] | 49 [47, 51] | 78 [75, 80] |
| `segue_oportunidade_historico` | 75 [74, 77] | 96 [92, 98] | 47 [45, 48] | 76 [75, 78] |
| `segue_oportunidade_modelo` | 75 [73, 77] | 78 [76, 80] | 47 [46, 48] | 76 [74, 78] |
| `segue_oportunidade_uniforme` | 77 [76, 79] | 92 [90, 95] | 47 [46, 48] | 78 [77, 79] |
| `segue_oportunidade_embaralhado` | 79 [77, 80] | 94 [92, 96] | 48 [47, 51] | 80 [78, 81] |

## Relatórios de cada desenho

- `base`: [relatório](../base_ride_hailing_ab_plataforma/relatorio.md)
- `centro_movel`: [relatório](../centro_movel_ride_hailing_ab_plataforma/relatorio.md)
- `demanda_baixa`: [relatório](../demanda_baixa_ride_hailing_ab_plataforma/relatorio.md)
- `despacho_lote`: [relatório](../despacho_lote_ride_hailing_ab_plataforma/relatorio.md)

## Como reproduzir

```bash
uv run urbansim compare scenarios/base.yaml scenarios/centro_movel.yaml scenarios/demanda_baixa.yaml scenarios/despacho_lote.yaml --variants scenarios/ab_plataforma.yaml --workers 13 --out docs/resultados
```

30760 simulações.
