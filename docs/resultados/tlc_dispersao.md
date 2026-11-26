# A demanda real é Poisson? Índice de dispersão com os dados da TLC

> 25/11/2026. Pedidos de Uber e Lyft com origem em Manhattan, dias úteis de setembro de 2026 (5.333.831 pedidos).
> Script: `scripts/tlc_dispersao.py`. Decide se o processo de Poisson não homogêneo do gerador de demanda é adequado.

**Índice de dispersão (VMR)** = variância ÷ média das contagens de pedidos por janela. Num processo de Poisson ele
vale 1 em qualquer escala. Com n janelas, (n − 1) · VMR segue uma qui-quadrado com n − 1 graus de liberdade, o que dá
a faixa que um Poisson produziria só por acaso.

| Teste | VMR | Faixa de um Poisson (95%) | Leitura |
| --- | --- | --- | --- |
| Dia inteiro, cidade, por minuto (16/09) | 38,4 | ~1 | a taxa muda muito ao longo do dia: é o que o "não homogêneo" modela |
| Dentro de cada hora, cidade, por minuto | 2,01 (p10 1,31; p90 7,43) | [0,67; 1,39] | 87% das horas fora: sobra variância |
| Dentro de cada hora, cidade, por 5 min | 3,32 | [0,35; 1,99] | cresce com a janela: flutuações lentas da taxa |
| Cidade, em torno de uma média móvel de 15 min | 1,42 | ~1 | parte da sobra era tendência dentro da hora |
| **Por zona, dentro da hora, por minuto** (10 maiores zonas) | **1,07** (de 1,03 a 1,17) | [0,67; 1,39] | **praticamente Poisson** |

## Leitura

1. **A demanda real é um Poisson com taxa que oscila** (um processo de Cox). Quando a taxa flutua com coeficiente
   de variação CV, o índice fica VMR ≈ 1 + média × CV². Os dois níveis batem com uma oscilação de cerca de 7% a 12%
   em torno da média da hora: na cidade (média de 183 pedidos/min) isso vira VMR 2,0; numa zona (média de 5/min),
   só 1,07.
2. **Na escala em que o simulador decide (zona e minuto), o Poisson é uma boa aproximação.**
3. **No agregado da cidade, o Poisson subestima os picos de poucos minutos.** Uma rajada de 5 min concentra mais
   pedidos do que um Poisson preveria, o que pode exigir mais carros do que o modelo indica em cidades de grande
   volume. A tendência dentro da hora explica parte disso (VMR cai de 2,01 para 1,42 quando a média é de 15 min).
4. **O que melhorar no gerador:** perfil de demanda por 15 min em vez de por hora (captura a tendência) e um fator
   aleatório na taxa, com CV de ~10% (processo de Cox), para reproduzir as rajadas.

## Implementado: processo de Cox (PLANO §18)

O gerador agora aceita `demand.cox: {cv, tau_min}`. Calibrado nestes números (média de 183,3 pedidos/min,
VMR 2,01 em 1 min e 3,32 em 5 min): **CV = 7,42% e τ = 1,53 min**. Para usar a calibração de Manhattan num cenário:

```yaml
demand:
  cox: {cv: 0.0742, tau_min: 1.53}
```
