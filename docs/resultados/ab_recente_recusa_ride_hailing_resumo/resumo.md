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
| E1 | O recente corrige o centro_movel? (motorista) | **não passa** +1,3% [+0,0%; +2,7%] | **passa** -14,6% [-15,8%; -11,8%] | **não passa** +0,0% [-2,0%; +4,4%] | **não passa** +1,3% [+0,0%; +2,7%] |
| E1p | … e para a plataforma? | **não passa** +1,3% [+0,0%; +2,7%] | **passa** -6,7% [-8,0%; -5,6%] | **não passa** +0,0% [-2,2%; +4,3%] | **não passa** +0,0% [+0,0%; +2,7%] |
| E2 | O recente não piora? (motorista) | **não passa** +1,3% [+0,0%; +2,7%] | **passa** -14,6% [-15,8%; -11,8%] | **não passa** +0,0% [-2,0%; +4,4%] | **não passa** +1,3% [+0,0%; +2,7%] |
| E2p | … e para a plataforma? | **não passa** +1,3% [+0,0%; +2,7%] | **passa** -6,7% [-8,0%; -5,6%] | **não passa** +0,0% [-2,2%; +4,3%] | **não passa** +0,0% [+0,0%; +2,7%] |
| E3 | O recente ganha da memória crua? | **não passa** -1,3% [-1,3%; +1,3%] | **não passa** +0,0% [-1,2%; +1,3%] | **não passa** -4,1% [-6,0%; +0,0%] | **não passa** -1,3% [-1,4%; +1,3%] |
| Q3r | A coordenação rende com o recente? | **não passa** +0,0% [+0,0%; +2,7%] | **não passa** -1,2% [-2,4%; +0,0%] | **não passa** +2,2% [+0,0%; +6,7%] | **não passa** +1,3% [+0,0%; +2,6%] |
| D2a | A recusa custa carros? (motorista) | **não passa** -1,3% [-2,7%; +0,0%] | **não passa** -2,1% [-3,1%; +0,0%] | **não passa** +0,0% [-2,1%; +2,2%] | **não passa** +0,0% [-2,6%; +0,0%] |
| D2p | … e com a plataforma? | **não passa** -2,7% [-2,7%; +0,0%] | **não passa** -2,2% [-3,4%; -1,1%] | **não passa** +0,0% [-4,3%; +2,2%] | **não passa** -1,3% [-2,6%; +0,0%] |
| Q3d | A coordenação rende quando o motorista recusa? | **não passa** +1,4% [-1,3%; +2,7%] | **passa** +8,0% [+5,6%; +10,3%] | **não passa** +2,2% [+0,0%; +9,1%] | **não passa** +1,3% [-1,3%; +2,7%] |

![Floresta](floresta.svg)

Ponto cheio = passa; vazio = não passa ou empate.

## N\* por variante e desenho (IC 95% de cada um, não pareado)

| Variante | `base` | `centro_movel` | `demanda_baixa` | `despacho_lote` |
| --- | --- | --- | --- | --- |
| `segue_oportunidade` | 77 [75, 78] | 82 [79, 84] | 49 [47, 51] | 78 [75, 80] |
| `segue_oportunidade_historico` | 75 [74, 77] | 96 [92, 98] | 47 [45, 48] | 76 [75, 78] |
| `segue_oportunidade_recente` | 76 [75, 78] | 82 [80, 84] | 47 [47, 50] | 77 [75, 78] |
| `plataforma_v2_historico` | 75 [73, 76] | 89 [87, 91] | 46 [44, 47] | 76 [74, 77] |
| `plataforma_v2_recente` | 76 [74, 77] | 83 [81, 85] | 46 [45, 47] | 76 [75, 77] |
| `segue_oportunidade_historico_recusa` | 74 [73, 76] | 93 [92, 97] | 47 [46, 48] | 76 [74, 77] |
| `plataforma_v2_historico_recusa` | 73 [72, 75] | 87 [85, 90] | 46 [44, 47] | 75 [73, 76] |

## Relatórios de cada desenho

- `base`: [relatório](../base_ride_hailing_ab_recente_recusa/relatorio.md)
- `centro_movel`: [relatório](../centro_movel_ride_hailing_ab_recente_recusa/relatorio.md)
- `demanda_baixa`: [relatório](../demanda_baixa_ride_hailing_ab_recente_recusa/relatorio.md)
- `despacho_lote`: [relatório](../despacho_lote_ride_hailing_ab_recente_recusa/relatorio.md)

## Como reproduzir

```bash
uv run urbansim compare scenarios/base.yaml scenarios/centro_movel.yaml scenarios/demanda_baixa.yaml scenarios/despacho_lote.yaml --variants scenarios/ab_recente_recusa.yaml --workers 13 --out docs/resultados
```

19320 simulações.
