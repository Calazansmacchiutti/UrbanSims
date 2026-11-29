# E45: o motor recebe o atrito aprendido

Plano: `docs/PLANO.md` §27. Este relatório cobre a etapa **E45a**: os custos aprendidos no E44 passam a ser os pesos
do grafo do motor. As etapas E45b (paradas), E45c (atraso para sair) e E45d (portões) vêm depois.

## E45a: o que muda no motor

**Antes:** cada aresta custava km ÷ (velocidade do OSM × fator único), e as rotas saíam de um Dijkstra entre
cruzamentos.

**Agora, quando o cenário pede** (`network: {kind: osm, friction: {model: conjunto5, period: tarde}}`):

1. **As rotas são calculadas no grafo de conversões**, o mesmo em que o modelo foi aprendido.
   - Cada trecho de rua com sentido vira um nó, e cada conversão possível vira um arco.
   - O custo de um arco é o ritmo da classe de via × km, mais o semáforo, o cruzamento ou a conversão cruzando o
     fluxo que houver no ponto de entrada.
   - Assim o custo de virar à esquerda num semáforo é diferente do custo de seguir reto, coisa que um grafo só de
     cruzamentos não consegue representar.
2. **A tabela de tempos entre cruzamentos** vem de um Dijkstra por origem no grafo de conversões, que sai do nó de
   partida e vai até o nó de chegada de cada cruzamento.
3. **O tempo de um passo da rota depende do passo anterior**, porque a conversão depende de onde o carro vinha.
   - Por isso a rede agora entrega os tempos da rota inteira de uma vez.
   - O motor, o reposicionamento e o replay usam essa entrega.
   - Uma rota cortada no meio (um carro desviado durante o reposicionamento) recebe os mesmos tempos da rota
     completa até ali.
4. **O tempo fixo do modelo** (2,3 min à tarde) entra só no trecho com passageiro. Ele foi ajustado sobre o tempo
   da TLC entre o embarque e o desembarque, e não existe no trecho até o embarque.
5. **Os semáforos** vêm da tag do OSM.
6. **O fator de velocidade único fica proibido junto com o atrito.** A escala já vem dentro do modelo.

Sem o pedido no cenário, nada muda: os 312 testes passam, e os logs de referência saíram idênticos.

## Os testes (registrados no §27.3 antes de rodar)

### Equivalências em Manhattan (2.000 pares aleatórios de cruzamentos, tarde)

| Conferência | Critério | Maior diferença | Resultado |
| --- | --- | --- | --- |
| Tabela do motor = custo da mesma rota calculado pelo código de aprendizado | < 10⁻³ min | 1,0 × 10⁻¹² min | passa |
| Soma dos passos da rota = tempo da tabela | < 10⁻⁶ min | 1,0 × 10⁻¹² min | passa |
| Com ritmo igual em todas as vias e sem eventos, tabela = motor antigo com a mesma velocidade | < 10⁻⁶ min | 1,0 × 10⁻¹² min | passa |

A montagem da rede de Manhattan com atrito leva 4,9 s.

### Plausibilidade: uma tarde simulada contra a TLC

- **Montagem.**
  - Manhattan, das 16h às 20h, com os pedidos do dia 16/09, o mesmo traço da validação do §16.
  - Frota de 4.531 carros (a calibrada na validação), despacho pelo carro mais próximo, 3 sementes.
- **Comparação.** A mediana da duração das viagens com passageiro, por faixa de distância, contra a mediana da TLC
  nos dias pares úteis, no mesmo horário.
- **Critério.** Todas as faixas a menos de 15% e o viés das curtas a menos de 10%.
- **O que este teste é.** Uma conferência de montagem, e não de transferência: Manhattan está no treino do modelo.

| Faixa | Simulado (min) | TLC (min) | Diferença | Viagens simuladas | Viagens TLC |
| --- | --- | --- | --- | --- | --- |
| 0–2 km | 8,7 | 8,9 | −1,1% | 24.907 | 100.269 |
| 2–5 km | 16,2 | 16,3 | −0,8% | 43.267 | 214.254 |
| 5–10 km | 25,4 | 26,4 | −3,7% | 21.842 | 79.187 |

**Passa.** As três faixas ficam a menos de 4% da TLC, e o viés das curtas é −1%.

### Ressalvas

1. **As faixas não medem a distância do mesmo jeito.**
   - Na simulação, é o comprimento da rota no grafo.
   - Na TLC, é a distância declarada pela plataforma.
   - Uma viagem pode cair numa faixa vizinha. Isso afeta mais as bordas das faixas do que as medianas.
2. **A coletora rápida demais** (100 km/h ou mais em quatro períodos; veja o relatório do E44) não estragou os
   tempos à tarde. Pode ainda desviar algumas rotas para coletoras. Se uma etapa futura precisar das rotas, e não
   só dos tempos, isso tem de ser olhado.
3. **Ainda faltam pedaços.** A parada no embarque e o atraso para sair ainda não estão no motor: são o E45b e o
   E45c. Por enquanto, o tempo fixo do 3f é o único termo que cobre o que o grafo não vê.

Resultados: `docs/resultados/e45/e45a.json`.
