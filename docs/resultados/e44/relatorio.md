# E44: os três modelos aprendidos em Nova York — resultados

> 27/11/2026. Plano em `docs/PLANO.md` §20 (critérios registrados antes de rodar) e §21 (desenho). Dados: viagens
> Uber e Lyft (TLC, `fhvhv`) de setembro de 2026, dias úteis sem o feriado de 07/09. Os dias ímpares treinam e os
> pares testam. Chicago (camada 3) não foi tocado.

## Resumo dos veredictos

| Teste | Critério registrado | Resultado | Veredicto |
| --- | --- | --- | --- |
| **T1** tempo de viagem, Manhattan | erro mediano ≤ 10% e viés nas curtas (< 2 km) dentro de ±10%; bater o fator único e o afim | nível linear 3f: **10,1%**, viés **+3,0%**; com o resíduo (nível 5): **5,4%**, viés **+1,4%**. Fator único: 15–23%; afim: 15,1% | **passa com o nível 5**; o linear fica na borda (10,1%) |
| **T2** transferência a Brooklyn e Queens | erro mediano ≤ 15% e bater os controles recalibrados no destino | 3f: Brooklyn 9,6–18,2%, Queens 13,0–22,8%, viés nas curtas de **+16% a +35%**. Fator único recalibrado: 10,4–13,6% | **falha**: o controle ganha em todos os períodos |
| **T4** tempo de parada, Brooklyn | p90 dentro de ±15% e bater a mediana global | p90: viés **+12,8%** (dentro dos ±15%), mas o p90 global sem condicionar erra só **0,8%** | **falha contra o controle** |
| **T5** classificador de semáforo, Brooklyn | precisão e revocação ≥ 0,8 | precisão **0,62**, revocação **0,95** | **falha** (precisão) |
| tags (regra do §20) | o modelo com tags tem de bater o afim sem tags em T1 e T2 | bate em T1 (10,1% contra 15,1%); em T2 não bate o afim recalibrado | as tags **ajudam dentro de Manhattan**, a transferência não prova nada |

Em uma frase: **o modelo descreve bem Manhattan, mas os custos absolutos de Manhattan não valem para Brooklyn e
Queens.** A forma do modelo se sustenta; a escala tem de vir de cada cidade.

## Modelo 1: tempo de viagem pela soma do caminho

**Método.** Uma viagem custa a soma de quatro termos ao longo da rota:

- segundos por km em cada classe de via (expressa, arterial, coletora, local);
- segundos por semáforo cruzado;
- segundos por cruzamento sem semáforo com via de mesma hierarquia (p1) e com via menor (p2);
- segundos por conversão que cruza o fluxo oposto.

Mais um intercepto fixo por viagem. A rota depende dos próprios custos. Por isso o ajuste é um **ponto fixo**:

1. roteia;
2. ajusta os custos por mínimos quadrados com limites (BVLS, Lawson e Hanson), ponderando cada célula por min(n, 500);
3. roteia de novo com os custos novos;
4. repete até a mudança ficar abaixo de 1%.

O roteamento usa o **grafo de conversões** (Ziliaskopoulos e Mahmassani, 1996), em que cada conversão é um arco
com custo próprio. A unidade de observação é a célula (zona de embarque, zona de desembarque, período). O alvo é a
média aparada a 5% do tempo de viagem da célula.

### Ablação em Manhattan (teste nos dias pares)

Erro relativo mediano por célula. Entre parênteses, o viés nas viagens curtas.

| Período | Fator único | 0 afim | 1 km por classe | 2 + cruzamentos e conversões | 3f + semáforo (tag) | 4f + semáforo completado |
| --- | --- | --- | --- | --- | --- | --- |
| madrugada (0–6 h) | 14,9 (−25) | 11,5 (+17) | 8,7 (+5) | 7,8 (+3) | **8,1 (+2)** | 8,0 (+2) |
| manhã (6–10 h) | 16,5 (−23) | 15,6 (+27) | 11,4 (+10) | 10,6 (+9) | **10,8 (+7)** | 11,0 (+7) |
| meio-dia (10–16 h) | 23,1 (−28) | 19,8 (+27) | 14,2 (+12) | 14,0 (+10) | **13,5 (+3)** | 13,6 (+4) |
| tarde (16–20 h) | 18,1 (−25) | 14,5 (+18) | 10,6 (+7) | 10,0 (+6) | **10,0 (+2)** | 10,0 (+3) |
| noite (20–24 h) | 18,3 (−27) | 14,2 (+21) | 10,5 (+9) | 9,3 (+4) | **8,5 (+1)** | 8,6 (+1) |
| **dia inteiro** | — | 15,1 (+21) | 11,0 (+9) | 10,2 (+6) | **10,1 (+3)** | 10,2 (+3) |
| dia inteiro, + resíduo (nível 5) | | | | | **5,4 (+1)** | |

**Leitura da ablação:**

1. **Separar o km por classe de via é o grande ganho.** O erro cai de 15% para 11%. É o que o fator único de
   hoje não faz: ele subestima as curtas em 25% porque trata 1 km de avenida igual a 1 km de rua local.
2. **O semáforo quase não muda o erro mediano** (10,2% → 10,1%), **mas corrige o viés nas curtas** (+6% → +3%,
   e no meio-dia +10% → +3%). É nas curtas que o semáforo pesa: elas têm muito cruzamento por km.
3. **Completar o semáforo com o classificador (nível 4) não ajuda em Manhattan.** Era o esperado: 77% dos
   cruzamentos já têm a tag.
4. **O resíduo (nível 5) leva o erro a 5,4%.** É um gradient boosting no log(observado / previsto), com as
   feições das zonas de origem e destino. Esse ganho é local: ele aprende o que Manhattan tem de particular, e
   por regra (§21.3) só se transfere se passar no T2. Como o T2 falhou já no termo linear, o nível 5 não se
   transfere.

### Parâmetros aprendidos (nível 3f, Manhattan)

| Período | expressa | arterial | coletora | local | semáforo | cruzamento sem semáforo | conversão cruzando | fixo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| madrugada | 52 km/h | 37 km/h | 39 km/h | 21 km/h | 5,4 s | 0 s | 28 s | 2,3 min |
| manhã | 35 | 16 | 42 | 17 | 6,3 s | 0 s | 0 s | 2,9 min |
| meio-dia | 34 | 12 | 120 (limite) | 16 | 16,2 s | 0 s | 0 s | 2,7 min |
| tarde | 29 | 15 | 48 | 15 | 11,2 s | 0 s | 0 s | 2,7 min |
| noite | 42 | 22 | 39 | 15 | 10,4 s | 0 s | 0 s | 2,2 min |

- **A arterial anda a 12–16 km/h de dia e a 22–37 km/h de noite e de madrugada.** É a ordem de grandeza do
  trânsito de Manhattan. A conferência contra as velocidades do NYC DOT é a checagem independente opcional do §20,
  ainda não feita.
- **O semáforo custa de 5 a 16 s por cruzamento**, dentro da faixa plausível registrada (3–40 s). Uma
  explicação provável para o valor baixo é a coordenação dos sinais nas avenidas: muitos sinais passam sem parar.
  Além disso, parte do atraso já está na velocidade da arterial.
- **O cruzamento sem semáforo sai 0 em todos os períodos.** Em Manhattan, 77% dos cruzamentos têm semáforo, e os
  que não têm são raros e fora das rotas. **Manhattan não tem informação para estimar p1 e p2.** Isso reforça a
  ressalva do usuário: esse custo é cultural e precisa de investigação própria em cada cidade.
- **A coletora no meio-dia bate no limite de 120 km/h.** A coletora quase não existe em Manhattan (poucos km na
  amostra), então o coeficiente fica solto. O limite de plausibilidade marca esse período como "não plausível".
- **O fixo de 2,2 a 2,9 min por viagem** junta o arranque, a manobra de saída e a de chegada.

## T2: por que a transferência falhou

Os custos de Manhattan foram aplicados sem reajuste. Os controles (fator único e afim) foram recalibrados nos dias
ímpares do próprio destino, como registrado.

| Destino, período | fator único (recalibrado) | 0 afim (recalibrado) | 1 | 2 | 3f | 4f |
| --- | --- | --- | --- | --- | --- | --- |
| Brooklyn, madrugada | 10,4 (−14) | 10,9 (+6) | 11,4 (+21) | 11,2 (+12) | **9,6 (+17)** | 10,1 (+18) |
| Brooklyn, manhã | 12,9 (−13) | 14,1 (+1) | 17,2 (+16) | 18,2 (+12) | 14,1 (+16) | 14,1 (+17) |
| Brooklyn, meio-dia | 13,6 (−17) | 14,4 (+1) | 20,8 (+21) | 19,3 (+22) | 15,4 (+19) | 17,8 (+23) |
| Brooklyn, tarde | 13,5 (−12) | 13,5 (+0) | 17,2 (+17) | 17,0 (+17) | 14,7 (+17) | 16,1 (+21) |
| Brooklyn, noite | 10,7 (−13) | 11,0 (+11) | 15,7 (+24) | 13,7 (+25) | 18,2 (+26) | 22,6 (+27) |
| Queens, madrugada | 11,0 (−11) | 11,5 (+18) | 18,5 (+36) | 13,5 (+27) | 13,0 (+27) | 16,8 (+31) |
| Queens, manhã | 13,4 (−8) | 14,9 (+21) | 18,2 (+37) | 18,0 (+37) | 16,0 (+27) | 18,5 (+31) |
| Queens, meio-dia | 12,9 (−16) | 14,2 (+14) | 20,9 (+33) | 18,8 (+39) | 13,9 (+23) | 21,1 (+38) |
| Queens, tarde | 12,4 (−12) | 13,6 (+7) | 17,3 (+28) | 17,3 (+28) | 13,8 (+25) | 19,1 (+32) |
| Queens, noite | 11,7 (−14) | 12,5 (+21) | 17,2 (+37) | 25,9 (+42) | 22,8 (+35) | 30,5 (+43) |

**Leitura:**

1. **O modelo de Manhattan superestima as viagens curtas fora de Manhattan em 16% a 35%.** Manhattan é mais lenta:
   arteriais a 12–16 km/h, semáforo a cada 80 m, fixo de quase 3 min. Brooklyn e Queens têm mais folga. O erro é
   sistemático, não ruído, e por isso aparece igual nos cinco períodos.
2. **Entre os níveis aprendidos, 3f é o melhor no destino** (melhor que 1 e 2 em 8 dos 10 casos). Ou seja, a
   **estrutura** do modelo (separar classe de via, contar semáforo) se transfere melhor que um modelo mais pobre.
   O que não se transfere é a **escala**.
3. **O semáforo completado pelo classificador (4f) piora a transferência.** O classificador prevê semáforo
   demais (ver T5) e soma custo onde não há sinal.
4. **O controle recalibrado tem uma vantagem que a cidade sem dados não tem:** ele usa as viagens do destino.
   Numa cidade sem viagens, o fator único não tem como ser recalibrado, e o modelo de Manhattan sem reajuste é o
   que existe. A comparação registrada é a correta para decidir, mas a leitura prática é esta: **sem pelo menos
   uma referência de velocidade local, nenhum dos dois serve.**

**Expectativa registrada (§21.6):** Brooklyn e Queens seriam o caso fácil, mesmo país e mesma cidade. Falhar aqui
significa que, para Chicago, Westminster e Cachoeirinha, os custos absolutos de Nova York também não valem. O
caminho que o resultado aponta é **separar forma e escala**:

- **a forma vem de Nova York:** as razões entre classes de via e o peso relativo do semáforo;
- **a escala vem de uma fonte da camada 1 da própria cidade:** velocidades oficiais (o DfT CGN05 em Westminster)
  ou velocidades de via publicadas.

Isso é uma proposta para aprovar, não foi rodado.

## Modelo 2: tempo de parar e embarcar (T4)

**Método.** O alvo é o tempo de embarque de cada viagem: `pickup − on_scene`, entre 0 e 15 min. Sai 0,2% das
viagens. O modelo é uma regressão quantílica linear (Koenker e Bassett, 1978) na mediana e no p90, com estas
variáveis:

- as feições da zona de embarque: comércio, alimentação, hotel, escritório, estacionamento, meio-fio e estação,
  em log(1 + contagem a 250 m), mais a fração de cruzamentos em arterial;
- o período;
- a empresa.

São 5,1 milhões de embarques em Manhattan. A mistura é 77% Uber e 23% Lyft.

| Teste | p50: modelo | p50: mediana global | p90: modelo | p90: p90 global |
| --- | --- | --- | --- | --- |
| Manhattan, dias pares | **8,1%** (viés +0,5%) | 11,8% | 12,5% (viés +12,4%) | **0,8%** |
| Brooklyn (T4) | **11,9%** (viés −0,1%) | 15,2% | 12,8% (viés +12,8%) | **0,8%** |

- **Na mediana, o local importa e o modelo ganha do controle**, inclusive em Brooklyn, sem reajuste.
- **No p90, o modelo perde para o p90 global.** A causa está na distribuição da Uber: 14% dos embarques duram
  exatamente 120–122 s e 7% duram 0 s. Os 120 s são o limite da taxa de espera da Uber: depois de 2 min, o
  passageiro paga a espera, então ele embarca antes disso. A Lyft não tem esse pico (p90 de 189 s). O p90 da
  cidade fica preso numa regra de cobrança, não no local. Além disso, a média ponderada dos quantis de cada empresa
  não é o quantil da mistura, o que soma viés para cima.
- **Leitura:** o embarque mediano depende do local e se transfere. A cauda depende da regra da plataforma. Na
  simulação, a regra de cobrança da plataforma simulada deve entrar como parâmetro de cenário, não como coisa
  aprendida.

## Modelo 3: "aqui tem semáforo?" (T5)

**Método.** Um gradient boosting (HistGradientBoosting) por cruzamento, com dois grupos de variáveis:

- **desenho das ruas:** grau, hierarquia máxima e mínima das vias, número de arteriais, fração de mão única,
  menor ângulo, velocidade máxima;
- **uso do solo** (variante `com_poi`).

O rótulo é a tag `highway=traffic_signals` do OSM, que a checagem contra o CDOT de Chicago mostrou ser confiável.
O limiar maximiza o F1 em validação cruzada espacial (blocos de 1 km, 5 dobras).

| Onde | Precisão | Revocação | F1 | Regra "grau ≥ 4 e arterial" (P / R / F1) |
| --- | --- | --- | --- | --- |
| Manhattan, CV espacial | 0,89 | 0,96 | 0,92 | 0,98 / 0,66 / 0,79 |
| **Brooklyn (T5)** | **0,62** | **0,95** | 0,75 | 0,88 / 0,38 / 0,53 |
| Queens | 0,32 | 0,92 | 0,47 | 0,72 / 0,42 / 0,53 |
| Manhattan + Brooklyn → Queens (exploratório) | 0,42 | 0,83 | 0,56 | 0,72 / 0,42 / 0,53 |

Contagens previstas contra as tags e o dado oficial:

| Cidade | Cruzamentos | Com tag | Previstos | Oficial |
| --- | --- | --- | --- | --- |
| Chicago | 22.226 | 2.922 | 15.445 | 2.834 a 3.035 (CDOT) |
| Queens | 15.916 | 3.371 | 9.825 | — |
| Westminster | 1.616 | 350 | 1.182 | — |
| Cachoeirinha | 1.761 | 9 | 737 | — |

- **É transferência negativa pela taxa de base.** Em Manhattan, 77% dos cruzamentos têm semáforo. O modelo
  aprende que "cruzamento de avenida com rua tem sinal", o que é verdade lá e falso em Chicago (13%) ou em Queens
  (21%).
- **Chicago é a prova mais clara:** o modelo prevê 15 mil semáforos, contra cerca de 3 mil reais. A tag do OSM de
  Chicago (2.922) bate com o oficial.
- **Treinar em duas cidades não resolve:** em Queens, o F1 sobe só de 0,47 para 0,56, e a regra simples ainda
  empata.
- **Leitura:** desenho de rua mais uso do solo não bastam para dizer onde há semáforo fora da cidade de treino.
  Isso **apoia o caminho do satélite e da imagem de rua** (faixa de pedestre ao lado do semáforo) que o usuário
  propôs para as cidades com tags fracas. Enquanto isso não existe, o simulador deve usar **a tag do OSM onde a
  cobertura é boa** e não o classificador.

## O que o E44 decide para o E45

| Decisão | Por quê |
| --- | --- |
| O motor recebe o modelo de custo por classe de via + semáforo (forma 3f), por período | ganha do fator único em Manhattan em todos os períodos e é a melhor forma aprendida no destino |
| A escala (velocidades) não vem de Nova York nas outras cidades | T2 falhou com viés sistemático nas curtas |
| p1 e p2 (cruzamento sem semáforo) ficam como parâmetro de cenário por cidade | Manhattan não os identifica; o usuário lembrou que são culturais |
| O classificador de semáforo não entra no motor | T5 falhou; ele piora a transferência (4f pior que 3f) |
| Embarque: mediana pelo modelo por local; cauda pela regra de cobrança da plataforma | T4: o local explica a mediana, a regra de 2 min explica o p90 |

## Propostas (aguardam aprovação, nada disso foi rodado)

1. **Forma de NY, escala local:** reajustar só um fator de escala por classe de via a partir de velocidades
   oficiais da cidade (camada 1: DfT em Westminster, velocidades publicadas de via em Chicago). O teste é o T2 de
   novo, com Brooklyn e Queens usando só velocidades do NYC DOT, sem viagens.
2. **Semáforo por imagem:** fase de coleta por satélite ou imagem de rua, com a faixa de pedestre como
   confirmação.
3. **Correção da taxa de base do classificador**, se a fase de imagem demorar: recalibrar a probabilidade para a
   fração de semáforos da cidade de destino (Saerens et al., 2002). Isso exige saber essa fração (oficial ou por
   amostra de imagem).
4. **Embarque por empresa**, com a regra de cobrança como variável explícita.

## Arquivos

| Arquivo | Conteúdo |
| --- | --- |
| `atrito.json` | ablação de Manhattan por período e nível, parâmetros, histórico do ponto fixo, nível 5 |
| `atrito_transferencia.json` | T2 em Brooklyn e Queens |
| `embarque.json` | T4 e os coeficientes da regressão quantílica |
| `semaforo.json` | T5, as três variantes, as contagens por cidade |
| `semaforo_exploratorio.json` | treino em duas cidades, teste em Queens |

Reprodução:

```
uv run python scripts/e44_sinais_embarque.py
uv run python scripts/e44_atrito.py
uv run python scripts/e44_atrito.py --transfer --levels 0,1,2,6,7
```
