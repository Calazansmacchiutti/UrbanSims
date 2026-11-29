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

## E45b: paradas no embarque e no desembarque

Plano: `docs/PLANO.md` §27.5 (desenho) e §27.6 (testes), registrados antes do código.

### O que muda no motor

**Antes:** o carro chegava ao passageiro e saía com ele no mesmo instante.

**Agora, quando o cenário pede** (`stops: {boarding: {model: lyft_t4b, period: tarde}, alighting_min: 0}`):

1. **Na chegada, o carro para.** O evento `pickup` continua marcando a chegada, então a espera do passageiro, do
   pedido até a chegada, tem a mesma definição da TLC (`on_scene − request`). Em seguida abre um trecho parado
   (`boarding`, 0 km), e só depois começa a corrida.
2. **A duração do embarque é sorteada assim:**
   - **A mediana depende do local.** Vem da regressão quantílica do T4b ajustada na Lyft, que é a medida não
     censurada (a Uber registra os embarques longos no teto de 2 min).
   - **As entradas da regressão:** sete feições do OSM a 250 m (comércio, alimentação, hotel, escritório,
     estacionamento, meio-fio e estação), mais a fração de cruzamentos em arterial e o período do dia.
   - **A unidade de local:** a média dessas feições nos cruzamentos a até 650 m do ponto de embarque, e não a zona
     da TLC, que não existe em outras cidades.
   - **A forma e a cauda são as da Lyft em Manhattan**, iguais em toda parte.
   - **O sorteio:** escolhe um quantil u ao acaso, lê esse quantil na distribuição da Lyft e desloca a distribuição
     inteira até a mediana do local. A conta é t = max(0, Q(u) + m_local − Q(0,5)).
   - **O gerador de números é próprio**, então ligar o embarque não muda os outros sorteios do cenário.
3. **O desembarque** é um trecho parado (`alighting`) de duração fixa, escolhida no cenário. O padrão é 0, porque a
   TLC não mede o desembarque e o tempo fixo do 3f já cobre parte do fim da viagem.
4. **Os dois trechos contam como tempo ocupado.** No visualizador, aparecem como "ocupado". A zona mediadora sabe
   quando um carro parado vai ficar livre.

Sem `stops`, nada muda: os 317 testes passam, e os logs de referência ficaram idênticos.

### Os testes

| Teste | Critério | Resultado |
| --- | --- | --- |
| O sorteio reproduz o modelo (20 mil sorteios, local fixo) | mediana ±2%, p90 ±3% | passa (teste automático) |
| O motor usa o sorteio (rede de mentira) | parada entre a chegada e a corrida, 0 km; corrida e espera inalteradas; desembarque no fim; mesma semente, mesmo log | passa (teste automático) |
| A unidade de local (Manhattan, tarde, 65 zonas) | diferença mediana ≤ 5% entre a vizinhança de 650 m e a média da zona | **1,3%** (máxima 8,9%): passa |
| Plausibilidade (tarde simulada, 3 sementes, 91 mil embarques) | mediana e p90 a ±10% da Lyft em Manhattan nos dias pares, 16h–20h | mediana 0,63 contra 0,63 min (−0,1%); p90 2,94 contra 3,00 min (−2,0%): passa |

### Relatado: o Brooklyn

Mediana observada da Lyft na tarde, em 59 zonas do Brooklyn com pelo menos 200 embarques:

| Previsão | Erro mediano | Viés |
| --- | --- | --- |
| Vizinhança de 650 m (o que o motor usa) | 12,2% | +1,1% |
| Média da zona (a unidade do T4b) | 12,1% | +0,8% |
| Mediana global de Manhattan | 12,1% | +2,8% |

**À tarde, o local não ajuda no Brooklyn.** O T4b passou somando todos os períodos (13,4% contra 14,3%), mas na
tarde as três previsões empatam. O embarque varia pouco de um lugar para outro, e o que o modelo de local ganha é
pequeno. Isso não muda o desenho: a mediana local nunca piora a previsão, e a cauda já era global.

### Relatado: o efeito na frota, e um achado que importa

Mesma tarde de Manhattan, mesma frota (4.531 carros), média de 3 sementes:

| Montagem | Espera média | Utilização | Pedidos atendidos |
| --- | --- | --- | --- |
| Atrito aprendido (E45a) | 13,6 min | 82,8% | 75,5% |
| Atrito aprendido + embarque (E45b) | 18,6 min | 85,0% | 70,7% |
| Validação do §16 (rede antiga com fator de velocidade calibrado) | 4,1 min | | |

1. **O embarque custa caro.** A mediana é de só 0,6 min, mas a média passa de 1 min por viagem. Numa frota perto
   do limite, isso soma 5 min à espera média.
2. **A frota de 4.531 carros estava calibrada para a rede antiga.**
   - No §16, ela foi escolhida para reproduzir a espera da TLC (4,1 min) com um fator de velocidade único.
   - Essa calibração fica na borda da saturação: com 4.500 carros, a espera já ia a 7,5 min, e com 4.000, a 64 min.
   - Com o atrito aprendido, as viagens até o passageiro e as corridas ficam um pouco mais longas, o que basta para
     passar da borda.
   - Portanto, a espera de 13,6 min não é erro do atrito: as durações das corridas batem com a TLC a menos de 4%
     (E45a). O que mostra é que a frota calibrada absorvia, sem saber, o que faltava no motor.
3. **Consequência:** a validação de Manhattan do §16 (calibrar N pela espera e depois conferir fora da amostra)
   tem de ser refeita com o atrito e as paradas ligados, depois do E45c e do E45d. Essa é a medida de quanto o
   motor completo melhora, e precisa de critério registrado antes.

Resultados: `docs/resultados/e45/e45b.json`.
