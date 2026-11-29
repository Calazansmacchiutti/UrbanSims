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

## PLANO §27.7–27.8: o atraso de aceite (E45c)

### O que se mede

Na TLC, a espera do passageiro vai do pedido até o carro chegar. Ela tem duas partes: o tempo até um motorista
aceitar a corrida e começar a andar, e a viagem até o passageiro. O motor só tinha a viagem. O E45c põe um atraso
fixo `d` entre a atribuição e a partida do carro. Se o carro estava se reposicionando, o atraso corre junto com o
fim da quadra em que ele está, e o total é o maior dos dois.

### Como se estimou `d`

O piso do E43 não serve direto, porque mistura o aceite com a viagem e fica negativo de madrugada. Então:

1. **Frota de referência N₀.** Na tarde de 16/09 (16h–20h, pedidos reais, atrito e embarque da tarde ligados),
   uma bisseção em passos de 50 carros, com 1 semente, procura a frota cuja espera média das 18h às 19h bate com a
   TLC (4,01 min). Deu **N₀ = 4.900** (3,88 min).
2. **Diferença por zona e hora.** Com N₀ e 3 sementes sem atraso, compara-se o p10 da espera da TLC com o p10 da
   simulação em cada zona-hora com pelo menos 50 pedidos dos dois lados. O p10 é o piso: são os pedidos com carro
   perto, nos quais quase toda a espera é aceite.
3. **`d` = mediana dessas diferenças**, com piso em zero.

| Frota | Espera média 18h–19h (3 sementes) | Zonas-hora | `d` mediano | p10 – p90 | Diferenças negativas |
| --- | --- | --- | --- | --- | --- |
| 3.900 | 81,6 min (saturada) | 164 | −5,68 min | −67,6 a 1,30 | 62% |
| **4.900 (N₀)** | 4,4 min | 221 | **0,98 min** | 0,03 a 1,67 | 10% |
| 5.900 | 0,7 min | 221 | 1,19 min | 0,72 a 1,82 | 0% |

**Pela regra registrada, a estimativa é "dominada pela frota":** as medianas variam mais de 0,2 min entre
N₀ − 1.000 e N₀ + 1.000. A variação vem toda do lado saturado. Do lado folgado, `d` fica estável, entre 0,98 e
1,19 min, e é plausível para o tempo de um motorista ver e aceitar uma corrida.

### Plausibilidade (§27.8): reprovada

Critério: com N₀ e o atraso ligado (3 sementes), a mediana de |p10 simulado − p10 da TLC| por zona-hora tem de
ficar em até 0,2 min, e menor do que sem o atraso.

| Montagem, frota 4.900 | Mediana do erro absoluto do p10 | Espera média 18h–19h | Zonas-hora |
| --- | --- | --- | --- |
| Sem atraso | 0,98 min | 4,4 min | 191 |
| Com atraso de 0,98 min | 0,78 min | 32,4 min | 191 |

O atraso melhora o piso, mas o erro (0,78 min) fica muito acima de 0,2 min. **O E45c não passa.**

### Por quê: o atraso empurra a frota para a saturação

- N₀ está à beira do penhasco de saturação. Na bisseção, 4.900 carros davam 3,9 min de espera, e 4.850 já davam
  15,5 min.
- O atraso é tempo em que o carro está ocupado com o pedido sem andar. Somar quase 1 min a cada viagem equivale a
  tirar algumas centenas de carros da frota, e isso basta para cair do penhasco: a espera média vai de 4,4 para
  32,4 min.
- Com fila, a espera de quase toda zona-hora sobe, inclusive o p10. Por isso o erro do piso não cai para perto
  de zero.
- O problema é o mesmo do E45b: a frota foi calibrada sem a peça nova, e qualquer tempo ocupado a mais a derruba.
  Estimar `d` com a frota fixa e depois ligá-lo não é consistente, porque a frota que reproduz a espera da TLC
  com o atraso ligado é maior que N₀.

### O que isso implica para o desenho

A estimativa sequencial (primeiro N₀, depois `d`, depois conferir com N₀) não fecha perto da saturação. Uma
correção natural é estimar os dois juntos: para cada `d`, recalibrar N pela espera média e medir o erro do p10, e
escolher o par que zera esse erro. Isso é um desenho novo e precisa ser registrado no PLANO antes de rodar. O
valor 0,98 min continua no `accept.json` como estimativa do lado folgado, marcado como não validado.

Resultados: `docs/resultados/e45/e45c.json`.

## PLANO §28.7: a fronteira medida (E45d0)

Só relatório: nada no motor mudou. Dados: OSM para os portões (camada 1) e TLC de setembro de 2026 para os fluxos
(camada 2).

### Os portões

São os pontos onde as pontes e os túneis de via principal do OSM cruzam a divisa do município. Cruzamentos a menos
de 400 m uns dos outros (as duas mãos de uma ponte) viram um portão só, e cada portão se liga ao nó de via
principal mais perto na rede versionada.

- Saíram **19 portões**, de 48 cruzamentos.
- Lá estão todas as travessias conhecidas da ilha: os túneis Brooklyn–Battery, Holland, Lincoln e Queens–Midtown;
  as pontes do Brooklyn, de Manhattan, de Williamsburg, de Queensboro, a RFK e a George Washington; e as pontes do
  rio Harlem.
- **A ponte de Roosevelt Island ficou de fora.** A ilha é Manhattan, mas não está na rede: ela só se liga ao resto
  pela ponte para o Queens.
- **Por que o OSM e não a rede.** A rede versionada não guarda as pontes até a divisa: o recorte do maior componente
  fortemente conexo corta os fins de via. Por isso o cruzamento vem do OSM, consultado em um espelho público do
  Overpass, porque o servidor principal estava sobrecarregado.

### O saldo fecha todos os dias no negativo

| | Dias | Saldo ocupado por dia (entram − saem) |
| --- | --- | --- |
| Todos os dias de setembro | 30 | de −14.338 a −39.698; **negativo em 30 de 30** |
| Dias úteis (sem 07/09) | 21 | média −27.202, desvio padrão 6.923 |
| Fins de semana | 8 | de −20.697 a −31.216 |

- **Saem mais carros ocupados do que entram em todos os dias do mês.** Como o estoque de carros na ilha não se
  esvazia, a diferença tem de voltar vazia. Esse é o fluxo latente do §28.2.
- **ρ = 0,339 nos dias úteis e 0,318 no mês.** Em média, um terço dos carros que levam alguém para fora da ilha
  voltam vazios.
- **O saldo varia de um dia para o outro.** O desvio é de 25% da média. O ρ é um valor médio, e o relatório do
  E45d2 deve mostrar o dia usado.

### O atraso de retorno

- O atraso é a corrida lá fora mais a volta.
- A volta de cada zona é a duração mediana das corridas que entram na ilha vindas dela. É dado, e não uma velocidade
  suposta. Ela inclui o trecho dentro da ilha, então superestima um pouco.
- Uma primeira versão usava a distância em linha reta dividida por uma velocidade. Deu 6,5 km/h, o que não é
  plausível, e foi descartada.

| Destino | Fatia das saídas | Atraso p10 | Mediana | p90 |
| --- | --- | --- | --- | --- |
| Queens | 32% | 45 min | 69 min | 116 min |
| Brooklyn | 25% | 40 min | 58 min | 86 min |
| Bronx | 18% | 28 min | 42 min | 64 min |
| Newark (EWR) | 5% | 56 min | 66 min | 91 min |
| Staten Island | 0,4% | 78 min | 97 min | 124 min |
| Fora de NYC (zona 265) | 19% | | | |

### O perfil latente por hora (dia útil médio)

Os dois perfis têm o mesmo total, 27.202 carros por dia, e por isso os dois fecham o estoque em 24 h.

| | Ocupados entram | Ocupados saem | Vazios entram (retorno com atraso) | Vazios entram (constante) |
| --- | --- | --- | --- | --- |
| 16h–20h | 10.461 | 16.216 | 5.337 | 4.534 |
| 18h–19h | 2.834 | 4.047 | 1.376 | 1.133 |

- **Na janela da validação (16h–20h), saem 5.755 carros ocupados a mais do que entram.**
  - Com o retorno com atraso, os vazios repõem 93% disso.
  - Com o perfil constante, repõem 79%.
  - Os dois perfis diferem em uns 800 carros em quatro horas. É isso que o controle do T-d e do T-e vai medir.
- **O estoque do dia útil médio oscila uns 6.000 carros**, pelo retorno com atraso: o mínimo é por volta das 5h, e o
  máximo vai do meio-dia às 18h. No §16 essa oscilação não existia, porque a frota era fixa.
- **A carga muda muito.** Na janela de 16h–20h, os pedidos dentro da ilha somam uns 36 mil, e os que saem dela,
  16 mil. O §16 deixava de fora 31% dos pedidos que começam em Manhattan, e é a eles que a frota calibrada nunca
  atendeu.

### Limites que pesam no E45d1

1. **19% das saídas vão para a zona "Outside of NYC"** (Nova Jersey, Westchester), que não tem polígono. A volta
   delas está medida, porque há corridas que entram vindas dessa zona, mas o portão não. Os candidatos naturais são
   os da margem do Hudson e do norte: Holland, Lincoln, George Washington e Henry Hudson.
2. **O portão de cada zona de fora é o mais perto do centróide, em linha reta.** É grosseiro: a Williamsburg fica
   com 20% das saídas, porque a zona do aeroporto JFK, sozinha 7% das saídas, cai mais perto dela. O §28.1 pede o portão de menor custo, e
   no E45d1 ele sai do grafo do lado de dentro mais a distância do lado de fora.
3. **Vazios que saem da ilha não estão no saldo**, como já registrado no §28.6.

Resultados: `docs/resultados/e45/e45d0.json`.

## PLANO §28.7: a região aberta no motor (E45d1)

O motor passa a aceitar uma condição de contorno própria, sem nada de Nova York (§28.8):
- **nascimentos:** um carro aparece livre num nó e numa hora, marcado como chegado com passageiro ou vazio;
- **pedidos de saída:** o carro busca e leva o passageiro até um portão e ali sai da frota. Esse trecho não ganha o
  tempo fixo do 3f, porque o desembarque é do lado de fora.

O log ganha a lista de nascimentos e saídas. A utilização passa a dividir pelo tempo em que cada carro esteve
presente, e não pela frota inicial vezes a janela. O mediador dos motoristas não conta como "vai ficar livre aqui"
um carro que vai sair.

| Teste | Resultado |
| --- | --- |
| **T-a** sem a condição de contorno | a suíte inteira passa (326 testes), e os logs de referência ficam idênticos |
| **T-b** conservação (grade sintética) | em 60 instantes, os carros com trecho aberto são exatamente inicial + nascidos − saídos; quem sai não tem trecho depois nem é chamado de novo; quem nasce começa a linha do tempo no nascimento e segue sem buracos até o horizonte; vale com e sem motoristas agentes |

## PLANO §28.5: Manhattan aberta contra a TLC (E45d2)

O que se testou: com a borda ligada (carros que chegam de fora, ocupados ou vazios, e corridas que terminam num
portão), a espera simulada ainda despenca com uma pequena mudança da frota inicial? O critério registrado antes de
rodar era que ±5% de frota mudassem a espera em no máximo ±50% (T-d). Atrito e embarque da tarde ligados, sem o
atraso de aceite do E45c, 1 processo.

### Calibração no 09/09 (alvo: 4,33 min de espera média entre 18h e 19h, saídas incluídas)

| Frota inicial | 1000 | 5000 | 5100 | 5150 | 5250 | 5500 | 6000 | 7000 | 9000 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| retorno com atraso (min) | 93,7 | 12,0 | **4,46** | 3,74 | 3,04 | 2,23 | 1,08 | 0,64 | 0,50 |
| constante, o controle (min) | 97,9 | 23,9 | – | – | 11,7 | 3,03 | 1,60 | 0,72 | 0,54 |

A frota calibrada fica em 5.100 carros com o perfil de retorno e 5.400 com o constante (4,06 min).

### Os testes

| Teste | Retorno com atraso | Constante | Critério | Resultado |
| --- | --- | --- | --- | --- |
| **T-d** frota ×0,95 | 27,9 min (+370%) | 18,6 min (+254%) | ±50% | **falha** |
| **T-d** frota ×1,05 | 2,74 min (−54%) | 2,51 min (−52%) | ±50% | **falha** |
| espera na frota calibrada, 3 sementes | 4,46 / 5,81 / 7,58 | média 5,25 | – | a própria semente já tira do alvo |
| **T-e** 16/09, mesma frota | 39,1 min (TLC 4,18) | 33,3 min | ±25% e melhor que o controle | **falha** (+836%; o controle fica menos longe) |
| **T-c** entradas ocupadas por hora | erro abaixo de 1% | – | ±5% | passa, mas por construção: são dados de entrada |
| **T-c** saídas atendidas por hora | +10%, −2%, −10%, **−33%** (16h a 19h) | – | ±5% | **falha** |

**O penhasco continua.** Na ilha fechada (E45c, 16/09) a espera saltava de 3,9 para 15,5 min entre 4.900 e 4.850
carros. Com a borda aberta, o salto é o mesmo e quase no mesmo lugar: de 4,5 min em 5.100 carros para 28 min em
4.845. O 16/09 mostra o mesmo de outro jeito. Ele tem só 1% a mais de pedidos e 2% a menos de chegadas ocupadas que
o 09/09, e isso basta para levar a espera de 4,5 para 39 min. Na TLC, os dois dias têm quase a mesma espera (4,33 e
4,18 min).

A falha do T-c nas saídas não é dos portões. É a fila: com espera longa, as corridas para fora são atendidas tarde,
e às 19h faltam 33% delas. O estoque na ilha cresce durante a janela (5.100 → 6.400–7.800 no 09/09, → 9.200 no
16/09), porque as chegadas seguem a agenda e as saídas esperam na fila. Mesmo assim a espera fica longa: o estoque
cresce tarde demais para desfazer a fila que se formou antes das 18h.

### O que isso diz

Pelo critério registrado em §28.7, **a hipótese da borda cai**: abrir a região não remove a instabilidade da
calibração. O motivo, olhando o desenho, é que a borda é aberta mas não responde. Os nascimentos seguem uma agenda
fixa e não sabem se há fila dentro da ilha. Então o sistema continua sendo uma fila com oferta fixa, e uma fila com
oferta fixa perto da saturação sempre tem esse penhasco: a espera explode quando a utilização encosta em 1.

A TLC mostra o contrário: espera estável entre dias com cargas diferentes. Alguma coisa ajusta a oferta à demanda.
Os candidatos são a entrada e a saída de motoristas do aplicativo conforme a espera ou o preço dinâmico, e o
reposicionamento para onde há fila. Nenhum dos dois está no motor calibrado. Isso aponta para a mudança de alvo
prevista: em vez de calibrar um número de carros (que é instável por natureza), calibrar uma **lei de oferta**, por
exemplo a taxa com que motoristas entram ou saem em função da espera recente. Essa lei seria a parte aprendida e
transferível da condição de contorno (§28.8), no lugar de N(t₀). Precisa de desenho próprio no PLANO antes de rodar.

Os perfis de entrada ficam como estão: o de retorno com atraso fecha a conservação por hora (as entradas batem com a
TLC por construção), e a comparação com o controle constante não é informativa enquanto os dois saturam.
