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

---

# Os quatro passos do PLANO §22: passos C, D e A (27/11/2026)

Os critérios foram registrados no §22 antes de rodar. O passo B (semáforo pelo Mapillary) espera o token do
usuário. Nenhum dado de viagem de Chicago foi usado.

| Passo | Teste | Resultado | Veredicto |
| --- | --- | --- | --- |
| C. Taxa de base (EM de Saerens) | fração de semáforos a ±25% sem ver as tags; T5 refeito em Brooklyn | Brooklyn +32%, Queens +59%, Chicago +225%; Brooklyn P 0,65, R 0,91 | **falha** |
| D. Embarque por empresa | T4b: p50 e p90 por zona ≤ 15% e melhores que o global da empresa | Lyft p50 passa; Lyft p90 11,0% contra 9,9% do controle; Uber p90 não é identificável | **falha**, mas com o diagnóstico resolvido |
| A. Escala pela velocidade oficial | T2b: 4 de 5 períodos com erro ≤ 15%, viés nas curtas ±10% e melhor que o controle | no máximo 1 de 5 períodos, nas duas fontes e nas duas variantes | **falha** |

## Passo C: a taxa de base não é a única coisa que muda

O EM roda sem rótulos (Saerens, Latinne e Decaestecker, 2002). Ele parte da taxa de Manhattan (76,8%) e procura
a taxa do destino que melhor explica as probabilidades do classificador.

| Cidade | Fração real | Sem correção (prob. média) | EM | BBSE | Semáforos pelo EM | Reais |
| --- | --- | --- | --- | --- | --- | --- |
| Brooklyn (tag) | 50,6% | 71,9% | 66,6% | 69,2% | 6.393 | 4.860 |
| Queens (tag) | 21,2% | 56,8% | 33,8% | 41,4% | 5.373 | 3.371 |
| Chicago (oficial CDOT) | 13,2% | 61,5% | 42,9% | 54,8% | 9.530 | ~2.934 |
| Westminster (tag) | 21,7% | 64,9% | 47,2% | 61,1% | 763 | 350 |
| Cachoeirinha (tag) | 0,5% | 36,1% | 0,0% | 7,1% | 0 | 9 |

**Leitura.** A correção anda na direção certa em todas as cidades, mas para no meio do caminho. O EM só acerta se
um cruzamento com semáforo em Chicago tiver o mesmo "jeito" de um com semáforo em Manhattan (p(x | y) igual). Não
tem: em Chicago, um cruzamento de avenidas sem semáforo se parece com um sinalizado de Manhattan. Isso é mudança
de conceito, não de taxa. Nenhuma correção estatística da saída resolve isso, e o resultado reforça o passo B
(observar o semáforo na imagem). Em Cachoeirinha, a taxa vai a zero porque as 9 tags certamente subcontam.

## Passo D: o pico da Uber é carimbo, não comportamento

**Diagnóstico** (histograma por segundo, 3,9 milhões de embarques Uber e 1,2 milhão Lyft em Manhattan):

| | Uber | Lyft |
| --- | --- | --- |
| embarques de **120 s ou mais** (Manhattan / Brooklyn) | **18,8% / 19,2%** | **20,1% / 19,9%** |
| ... exatamente entre 120 e 122 s | 12,9% / 16,2% | 0,6% / 0,7% |
| ... acima de 122 s | 5,9% / 3,1% | 19,5% / 19,3% |
| densidade por segundo entre 100 e 119 s | 0,0022 | 0,0023 |
| embarques de 0 s | 7,2% / 4,8% | 0,1% / 0,1% |

1. **A fração de embarques longos é a mesma nas duas empresas.** Se o passageiro da Uber corresse para não pagar
   a espera, essa fração cairia.
2. **Não há acúmulo antes dos 120 s.** A densidade entre 100 e 119 s é igual nas duas.
3. **A Uber registra no teto de cerca de 2 min a maior parte dos embarques mais longos.** A massa que na Lyft fica
   acima de 122 s aparece, na Uber, empilhada em 120–122 s.
4. **Os 0 s são chegadas não marcadas.** O motorista aperta "cheguei" e "embarcou" juntos.

Portanto o embarque físico é o mesmo nas duas plataformas. O da Uber está censurado em 2 min. O p90 real fica
perto de **3,1 min** (Lyft), não nos 2,0 min que a Uber registra.

**T4b**, regressão quantílica por empresa, treinada em Manhattan e aplicada em Brooklyn sem reajuste:

| Empresa | p50: modelo vs controle | p90: modelo vs controle |
| --- | --- | --- |
| Uber | 12,4% vs 14,0% (passa) | 0,0% vs 0,0%: o p90 é 2,0 min em toda zona (censura); não há o que bater |
| Lyft | 13,4% vs 14,3% (passa) | 11,0% vs 9,9% (falha por 1,1 ponto) |

**Decisão para o E45.** O tempo de embarque do simulador vem da **Lyft**, que é a medida não censurada: mediana
de 0,67 min e p90 de 3,1 min em Manhattan. O local melhora um pouco a mediana, mas não a cauda, então a cauda fica
global. Os embarques da Uber não entram no ajuste do p90. A regra de cobrança de espera continua um parâmetro de
cenário, mas os dados não mostram efeito dela no comportamento.

## Passo A: uma escala única não conserta a transferência

As fontes de velocidade são públicas, sem viagens (camada 1b), de setembro de 2026, dias úteis:

| mph | madrugada | manhã | meio-dia | tarde | noite |
| --- | --- | --- | --- | --- | --- |
| **NYC DOT NBE** (registrada; só expressas, pontes e túneis) | | | | | |
| Manhattan | 36,3 | 26,0 | 23,1 | 18,6 | 25,7 |
| Brooklyn | 43,7 | 28,8 | 28,3 | 27,6 | 35,0 |
| Queens | 38,3 | 30,0 | 30,0 | 25,8 | 33,9 |
| **Ônibus MTA** (acrescentada; rotas locais, arteriais) | | | | | |
| Manhattan | 9,5 | 5,9 | 4,9 | 5,2 | 7,0 |
| Brooklyn | 9,8 | 6,6 | 6,0 | 6,1 | 7,9 |
| Queens | 10,8 | 8,1 | 7,8 | 7,7 | 9,5 |

A fonte de ônibus foi acrescentada depois do registro. O NBE de setembro de 2026 não tem nenhuma arterial, e a
fonte prevista para Chicago (Traffic Tracker) também vem de GPS de ônibus. Ela é reportada ao lado, com o mesmo
critério, e não substitui a registrada.

Erro mediano, com o viés nas curtas entre parênteses:

| Destino · fonte · período | r_p | sem escala | A1 (fixo mantido) | A2 (fixo escalado) | controle escalado |
| --- | --- | --- | --- | --- | --- |
| Brooklyn · NBE · madrugada | 1,20 | 9,6 (+17) | 13,6 (+3) | 15,3 (−3) | 13,6 (−23) |
| Brooklyn · NBE · manhã | 1,11 | 14,1 (+16) | 14,8 (+9) | 15,1 (+5) | 12,9 (−13) |
| Brooklyn · NBE · meio-dia | 1,22 | 15,4 (+19) | 14,6 (+1) | 15,2 (−3) | 13,7 (−15) |
| Brooklyn · NBE · tarde | 1,49 | 14,7 (+17) | 23,2 (−11) | 27,3 (−21) | 23,3 (−32) |
| Brooklyn · NBE · noite | 1,36 | 18,2 (+26) | 13,1 (+1) | 15,0 (−8) | 16,6 (−26) |
| Queens · NBE · madrugada | 1,06 | 13,0 (+27) | 10,6 (+22) | 10,3 (+21) | 18,1 (+4) |
| Queens · NBE · manhã | 1,16 | 16,0 (+27) | 12,8 (+15) | 13,1 (+10) | 19,2 (+12) |
| Queens · NBE · meio-dia | 1,30 | 13,9 (+23) | 17,4 (+3) | 19,0 (−5) | 24,0 (+5) |
| Queens · NBE · tarde | 1,39 | 13,8 (+25) | 18,6 (−2) | 21,7 (−10) | 12,2 (−10) |
| Queens · NBE · noite | 1,32 | 22,8 (+35) | 10,6 (+9) | 11,7 (+2) | 12,5 (−8) |
| Brooklyn · ônibus · madrugada | 1,03 | 9,6 (+17) | 9,4 (+15) | 9,4 (+14) | 10,4 (−10) |
| Brooklyn · ônibus · manhã | 1,13 | 14,1 (+16) | 15,3 (+7) | 16,0 (+3) | 13,2 (−15) |
| Brooklyn · ônibus · meio-dia | 1,24 | 15,4 (+19) | 14,7 (+1) | 15,8 (−4) | 13,7 (−16) |
| Brooklyn · ônibus · tarde | 1,16 | 14,7 (+17) | 13,6 (+5) | 13,7 (+0) | 13,5 (−13) |
| Brooklyn · ônibus · noite | 1,13 | 18,2 (+26) | 12,2 (+15) | 11,8 (+11) | 10,7 (−11) |
| Queens · ônibus · madrugada | 1,13 | 13,0 (+27) | 9,8 (+17) | 9,5 (+13) | 13,5 (−3) |
| Queens · ônibus · manhã | 1,39 | 16,0 (+27) | 17,6 (+2) | 21,3 (−8) | 13,2 (−7) |
| Queens · ônibus · meio-dia | 1,60 | 13,9 (+23) | 27,6 (−9) | 32,7 (−23) | 12,8 (−15) |
| Queens · ônibus · tarde | 1,48 | 13,8 (+25) | 21,5 (−6) | 25,8 (−16) | 13,2 (−15) |
| Queens · ônibus · noite | 1,35 | 22,8 (+35) | 11,2 (+7) | 13,0 (−0) | 12,0 (−11) |

**Leitura:**

1. **A escala oficial conserta o viés das viagens curtas.** Na A1 com NBE, ele cai de +17–35% para perto de zero
   em vários períodos.
2. **Mas o erro mediano sobe à tarde e no meio-dia.** Ao dividir tudo por r_p, as viagens longas passam a ser
   previstas curtas demais. **A diferença entre Manhattan e os outros distritos não é uma escala uniforme.** Ela
   está no que pesa nas curtas: o tempo fixo, o custo por cruzamento e as ruas locais. Uma velocidade média de
   via (expressa ou rota de ônibus) não mede isso.
3. **O controle (o fator único escalado pela mesma razão) também falha**, e em geral com erro parecido. A
   informação de velocidade da cidade, sozinha, não basta para nenhum dos dois.

## O que isso decide

- **Não existe, hoje, uma transferência validada do tempo de viagem para uma cidade sem viagens.** O resultado é
  negativo, mas é o mais útil do E44. A forma do modelo não transferiu sozinha (T2), e uma escala única tirada de
  velocidade oficial também não (T2b). Para o E47 (Chicago), o relatório tem de dizer isso antes de abrir o lacre.
- **A próxima pergunta é por que as curtas de Manhattan são lentas.** Hipótese: o fixo por viagem (manobra,
  estacionar em fila dupla, achar o passageiro) e o atraso por cruzamento dependem da densidade urbana, não da
  velocidade da via. Ela pode ser testada **dentro** de Nova York sem tocar Chicago: deixar o fixo e o custo por
  semáforo dependerem de variáveis da camada 1 da zona (densidade de cruzamentos, de comércio, de vagas de
  meio-fio), ajustando nos cinco distritos juntos e testando num distrito deixado de fora. Fica como proposta: não
  foi registrada e não foi rodada.
- **Embarque:** a medida física é a da Lyft (passo D). Isso já pode ir para o E45.
- **Semáforo:** só a observação direta resolve (passo B). A correção estatística falhou (passo C).

---

# PLANO §23: atrito dependente da atividade da zona (E44k, 27/11/2026)

O critério foi registrado no §23 antes de rodar. Brooklyn e Queens estão completas. A dobra de Manhattan
tem 4 de 5 períodos (a noite ainda roda) e não decide, porque é extrapolação. Nenhuma viagem de Chicago foi
usada.

## O método, em uma frase

O modelo é o 3f do E44, mas o tempo fixo por viagem e os custos por semáforo e por cruzamento mudam com a
atividade comercial do entorno. Essa atividade é a contagem de comércios, restaurantes e escritórios do OSM num
raio de 250 m, em escala log, e entra no modelo pela média de u entre a origem e o destino.

A diferença para o 3f fica nos extremos: em vez de um custo por evento, o modelo aprende dois, um para a zona
pouco ativa (u = 0) e outro para a muito ativa (u = 1), e interpola entre eles. O ajuste junta dois distritos e o
teste é no terceiro, que o modelo nunca viu.

## Resultado

Erro mediano em %, com o viés nas viagens curtas entre parênteses. **Negrito** marca o período que passa no
critério: erro ≤ 15%, curtas a ±10% e erro menor que os dois controles.

| Deixado de fora · período | 3d | Controle 1: 3f conjunto | Controle 2: fator do treino | Referência: 3f só de Manhattan | Teto: fator recalibrado no destino |
| --- | --- | --- | --- | --- | --- |
| Brooklyn · madrugada | 11,8 (+7) | 10,9 (+8) | 10,4 (−15) | 9,6 (+17) | 10,4 (−14) |
| Brooklyn · manhã | 18,7 (+0) | 13,5 (+11) | 13,4 (−17) | 14,1 (+16) | 12,9 (−13) |
| Brooklyn · meio-dia | 15,8 (+6) | 11,7 (+16) | 13,9 (−19) | 15,4 (+19) | 13,6 (−17) |
| Brooklyn · tarde | 19,5 (−4) | 11,8 (+13) | 13,5 (−13) | 14,7 (+17) | 13,5 (−12) |
| Brooklyn · noite | 13,0 (+11) | 10,2 (+18) | 10,8 (−14) | 18,2 (+26) | 10,7 (−13) |
| **Queens · madrugada** | **8,5 (+9)** | 9,3 (+13) | 21,1 (+6) | 13,0 (+27) | 11,0 (−11) |
| **Queens · manhã** | **10,0 (+0)** | 11,5 (+9) | 29,9 (+23) | 16,0 (+27) | 13,4 (−8) |
| **Queens · meio-dia** | **9,7 (−1)** | 10,8 (+2) | 42,0 (+20) | 13,9 (+23) | 12,9 (−16) |
| **Queens · tarde** | **8,9 (−4)** | 10,6 (+2) | 30,8 (+16) | 13,8 (+25) | 12,4 (−12) |
| Queens · noite | 10,4 (+3) | 10,1 (+8) | 31,7 (+12) | 22,8 (+35) | 11,7 (−14) |

- **Queens passa**, com 4 de 5 períodos. Na noite, o 3d perde para o controle 1 por 0,3 ponto.
- **Brooklyn falha**, com 0 de 5.
- **O E44k falha**: o §23.4 pede os dois distritos.

Os parâmetros aprendidos (3d, por dobra):

| Dobra · período | semáforo u = 0 → u = 1 (s) | fixo u = 0 → u = 1 (min) | 3f conjunto: semáforo (s) e fixo (min) |
| --- | --- | --- | --- |
| Brooklyn fora · madrugada | 7,3 → 7,5 | 1,79 → 3,20 | 9,0 e 2,73 |
| Brooklyn fora · meio-dia | 4,4 → 23,2 | 0,78 → 5,67 | 29,5 e 3,60 |
| Brooklyn fora · tarde | 3,1 → 15,0 | 0,79 → 4,80 | 21,9 e 3,37 |
| Brooklyn fora · noite | 4,0 → 13,5 | 1,23 → 4,10 | 17,5 e 3,34 |
| Brooklyn fora · manhã | 2,0 → 11,8 | 1,02 → 4,74 | 17,0 e 3,62 |
| Queens fora · madrugada | 9,5 → 5,4 | 0,38 → 2,75 | 7,4 e 1,84 |
| Queens fora · manhã | 14,6 → 8,2 | −1,23 → 4,43 | 13,8 e 2,04 |
| Queens fora · meio-dia | 15,3 → 18,4 | −0,99 → 4,82 | 22,6 e 2,18 |
| Queens fora · tarde | 14,0 → 12,9 | −0,92 → 4,21 | 17,9 e 2,36 |
| Queens fora · noite | 11,3 → 10,2 | −0,32 → 3,66 | 13,2 e 2,38 |

**Dobra de Manhattan** (só reportada; treino em Brooklyn e Queens, Manhattan com ū = 1,04, fora da faixa):

| Período | 3d | Controle 1: 3f conjunto | Controle 2: fator do treino | Teto | semáforo u = 0 → u = 1 (s) | fixo u = 0 → u = 1 (min) |
| --- | --- | --- | --- | --- | --- | --- |
| madrugada | 13,4 (−7) | 12,0 (−1) | 17,2 (−34) | 14,9 (−25) | 12,0 → 17,8 | 2,54 → 1,02 |
| manhã | 14,4 (−2) | 13,1 (−2) | 23,2 (−38) | 16,5 (−23) | 19,0 → 33,1 | 1,63 → 0,07 |
| meio-dia | 14,3 (−10) | 15,5 (−15) | 33,3 (−50) | 23,1 (−28) | 24,1 → 33,6 | 1,30 → 1,13 |
| tarde | 12,7 (−3) | 12,1 (−6) | 24,3 (−41) | 18,1 (−25) | 23,2 → 30,7 | 0,94 → 1,06 |
| noite | 11,3 (−6) | 11,1 (−5) | 24,6 (−42) | 18,3 (−27) | 16,7 → 23,9 | 2,13 → 1,45 |

## Leitura

1. **A atividade explica o viés das viagens curtas.** Nas três dobras, o 3d deixa o viés das curtas perto de
   zero ou menor que o do controle 1: Brooklyn de +11–18% para −4 a +11%, Queens para −4 a +9%, Manhattan para
   −2 a −10%. Essa parte da hipótese se confirma.
2. **Mas o modelo não sabe onde pôr o efeito.** Nas dobras de Brooklyn e Queens, o que cresce com a atividade é
   o **tempo fixo**, de cerca de 1 min para 4–5 min. Na dobra de Manhattan, o fixo fica parado ou cai, e quem
   cresce é o **semáforo**, de 12–24 s para 18–34 s. Na dobra de Brooklyn os dois crescem juntos. Um efeito
   físico teria a mesma forma em todas as dobras. A conclusão é que fixo e semáforo carregam a mesma informação
   (zonas ativas têm mais semáforos por km e viagens mais curtas), e o ajuste reparte o tempo entre os dois
   conforme os distritos de treino. **Os parâmetros não são identificados separadamente.**
3. **Por que Brooklyn falha.** Treinado em Manhattan (muito ativa) e Queens (pouco ativa), o modelo põe parte
   do efeito em semáforo caro nas zonas ativas. Brooklyn tem muitos semáforos e está no meio da escala (ū =
   0,43). Assim, as viagens médias e longas somam semáforo demais e o erro mediano sobe, mesmo com as curtas
   corrigidas (à tarde: viés −4%, mas erro de 19,5%).
4. **O fixo negativo da dobra de Queens** (−1,2 a −0,3 min em u = 0) não tem sentido físico. Queens fica perto
   do fim da escala (ū médio de 0,09), e o extremo u = 0 é extrapolação da reta. O fixo efetivo em Queens fica
   entre 0 e 0,6 min.
5. **Treinar em dois distritos já ajuda, mesmo sem densidade.** O controle 1 bate o 3f só de Manhattan em 9 dos
   10 períodos de Brooklyn e Queens. Em Brooklyn, fica perto do teto, o fator recalibrado com as viagens do
   próprio destino. Na dobra de Manhattan, ele faz 12–15,5% sem ter visto Manhattan. Esse é o resultado mais
   robusto do §23: **o que transfere melhor é o modelo ajustado em vários distritos**, não o de um só.
6. **O controle 2** (fator único sem viagens do destino) vai mal fora do treino (21–42% em Queens, 17–33% em
   Manhattan). É o mesmo problema da escala única do passo A.

## O que isso decide

- **O 3d, como registrado, não vai para o E47.**
- **Uma variante só com o fixo variando não está justificada.** A dobra de Manhattan mostra que o efeito também
  pode ir para o semáforo. Escolher o fixo agora seria ajustar a forma aos mesmos dados. Qualquer variante
  precisa de um distrito novo para o teste (o Bronx, cuja rede ainda não foi baixada) e de registro antes.
- **O controle 1 (3f conjunto) é o melhor candidato transferível hoje.** Ele não muda o modelo, só treina em
  mais lugares. Para o E47, a proposta natural é treinar o 3f nos três distritos juntos.
- **O risco do índice continua** (§24.2, passo E): se o OSM de Chicago tem menos POIs, ū sai baixo. Isso vale
  para qualquer variante que use a atividade.

## Custo

Cada período custa de 1,6 a 3,8 h de CPU, porque o ponto fixo de rotas roda nos dois distritos de treino, para
dois modelos e dois pontos de partida. As 15 execuções rodaram em paralelo. O lançador foi encerrado duas vezes
pelo Claude Code por falta de memória, e os processos já iniciados continuaram.

---

# PLANO §24.2, passo E: o índice de atividade do OSM transfere? (T6, 27/11/2026)

**Método.** O Overture Places junta lugares da Meta, da Microsoft e da Foursquare, sem dados do OSM. Por isso
serve de régua independente da completude do OSM. Em cada cidade, os lugares das três categorias do índice
(tabela fixada no §24.2 antes de contar) foram contados a até 250 m de cada cruzamento, como já se faz com o
OSM, e as duas contagens foram comparadas.

- **Correlação.** Pergunta se o OSM ordena bem as zonas de Nova York, das mais às menos ativas.
- **Razão k.** É a mediana de OSM / Overture por cruzamento. Pergunta se o OSM de outra cidade é tão completo
  quanto o de Nova York.

Release 2026-11-18.0, com confiança ≥ 0,5 e só lugares abertos. Nenhuma viagem foi lida.

| Cidade | Lugares do Overture no retângulo | Mediana por cruzamento, OSM / Overture | k | k / k_NY | Veredito |
| --- | --- | --- | --- | --- | --- |
| Manhattan | 323.590 | 42 / 170 | 0,190 | | correlação nas zonas 0,889 |
| Brooklyn | 216.787 | 8 / 41 | 0,231 | | correlação 0,800 |
| Queens | 197.108 | 3 / 13 | 0,310 | | correlação 0,859 |
| **Nova York (juntos)** | | | **0,255** | 1 | **correlação 0,897: passa (≥ 0,8)** |
| Chicago | 249.289 | 2 / 10 | 0,185 | **0,73** | **falha** (fora de ±25%) |
| Westminster | 162.648 | 67 / 247 | 0,243 | 0,95 | **passa** |
| Cachoeirinha | 8.538 | 0 / 15 | 0,000 | 0,00 | **falha** |

O k por categoria (mesma regra, cruzamentos com pelo menos 10 lugares da categoria no Overture):

| Cidade | comércio | alimentação | escritório |
| --- | --- | --- | --- |
| Manhattan | 0,31 | 0,34 | 0,012 |
| Brooklyn | 0,36 | 0,39 | 0,042 |
| Queens | 0,50 | 0,39 | 0,040 |
| Chicago | 0,26 | 0,40 | 0,008 |
| Westminster | 0,43 | 0,47 | 0,063 |
| Cachoeirinha | 0 | 0 | 0 |

## Leitura

1. **Em Nova York o índice do OSM ordena bem as zonas.** A correlação com o Overture é de 0,90 nos três
   distritos juntos. O §23 não foi enganado por um índice ruim dentro de Nova York.
2. **O OSM de Chicago é menos completo que o de Nova York.** O k sai 27% abaixo, logo além do limite de 25%.
   O problema está no comércio (0,26 contra 0,31–0,50 em Nova York). A alimentação está igual (0,40). A
   comparação justa é com Queens, que tem densidade parecida (mediana de 13 lugares do Overture por cruzamento,
   contra 10 em Chicago): lá o k é 0,31, então Chicago fica cerca de 40% abaixo. Era o risco escrito no §21 e no
   §23. Com o índice do OSM, Chicago pareceria menos ativa do que é, e um modelo com atividade preveria viagens
   rápidas demais.
3. **Westminster passa.** Lá o OSM é tão completo quanto em Nova York.
4. **Em Cachoeirinha, o OSM quase não tem POIs** (mediana zero por cruzamento). Qualquer índice tirado dele vale
   zero lá. O Overture tem 8,5 mil lugares na cidade e é a única fonte usável.
5. **O componente "escritório" do OSM é quase vazio em toda parte** (k de 0,01 a 0,06). No Overture,
   "serviços profissionais" inclui muitos negócios sem sala comercial. Na prática, o índice do §23 foi feito de
   comércio e alimentação.
6. **O k varia dentro de Nova York com a densidade** (0,19 em Manhattan, 0,31 em Queens). A régua não é
   perfeitamente proporcional, então um k único por cidade é uma aproximação. Isso pesa a favor da saída (a)
   do §24.2.

## O que isso decide

- **O T6 passa em Nova York e em Westminster, e falha em Chicago e Cachoeirinha.**
- **Pela regra do §24.2:** se um índice de atividade for usado fora de Nova York, ele tem de vir do Overture em
  todas as cidades (saída a), não do OSM corrigido por k (saída b). O item 6 mostra que um k único não basta, e
  Cachoeirinha não tem o que corrigir.
- **Para o candidato atual do E47, o 3f ajustado em vários distritos (§23), o T6 não pesa.** Esse modelo não usa
  índice de atividade. O T6 só volta a importar se uma variante com atividade for registrada e testada num
  distrito novo, e aí já com o índice do Overture.
- **Também vale para o classificador de semáforo** (E44, nível 4): ele usa as contagens de POIs do OSM como
  variáveis. O baixo k de Chicago é mais um motivo para a correção estatística ter falhado (passo C), e reforça
  o Mapillary (passo B).

Atribuição: Overture Maps Foundation, Places 2026-11-18.0 (CDLA-Permissive-2.0 / Apache-2.0). O projeto guarda
só contagens agregadas.

---

# PLANO §25.2, etapa a (E44n): perfil de verossimilhança e diagnóstico de rota (28/11/2026)

**Método.** O perfil de um parâmetro é feito assim:

1. o parâmetro fica preso num valor de uma grade;
2. os outros dez são reajustados, com os mesmos limites do §23;
3. anota-se o erro de treino em cada ponto da grade.

As rotas são as do ajuste final do §23 em cada dobra e período. Com elas fixas, cada ponto do perfil leva
segundos.

- **Faixa de 1%.** É o intervalo da grade em que o erro de treino fica a até 1% do mínimo.
- **Condicionamento.** Mede quão achatada é a direção mais fraca do bloco (fixo e semáforo), depois de
  reajustados os outros parâmetros. É a razão entre o maior e o menor autovalor, com cada parâmetro escalado pela
  largura da sua faixa plausível. Valores perto de 1 indicam bem determinado; valores na casa dos milhares,
  crista.

Nenhuma viagem nova foi aberta.

## Resultado pelo critério registrado

| Dobra (deixada de fora) | Períodos com faixa de 1% > metade da plausível: s₀ / s₁ / a₀ / a₁ | Condicionamento | Razão de desvio por terço de ū (pouco → muito ativo) | Diferença |
| --- | --- | --- | --- | --- |
| Manhattan | 0 / 0 / 2 / 0 | 9 a 11 | 0,90 · 0,91 · 0,92 | +0,02 |
| Brooklyn | 0 / 0 / 1 / 0 | 17 a 27 | 0,98 · 0,95 · 0,97 | −0,01 |
| Queens | 0 / 0 / 0 / 0 | 12 a 24 | 0,93 · 0,94 · 0,96 | +0,03 |

- **Nenhum parâmetro passa da regra de "não identificado".** A regra exige 3 de 5 períodos numa dobra.
- **A etapa d não é acionada.** A distância declarada pela TLC fica de 2% a 10% abaixo da rota do modelo,
  provavelmente porque a amostra de 20 cruzamentos por zona inclui pontos longe de onde as pessoas embarcam. Essa
  diferença não muda com a atividade da zona (de −0,01 a +0,03, contra o gatilho de 0,10). A rota única não está
  empurrando tempo para o termo errado.

## O que cada dobra estimou, numa escala comum de atividade

A escala u de cada dobra vem dos seus dois distritos de treino. Por isso, "u = 1" não é a mesma zona nas três
dobras. Para comparar, a tabela usa a atividade z da zona: z = 2,5 é a mediana de Queens e um pouco abaixo da de
Brooklyn. Entre colchetes está a faixa de 1% nos extremos da escala de cada dobra.

| Período | s em z = 2,5 (s): treino M+Q / B+Q / M+B | Fixo em z = 2,5 (min): M+Q / B+Q / M+B | Faixa de 1% de s₁, nas três dobras (s) |
| --- | --- | --- | --- |
| madrugada | 7 / 15 / 9 | 2,3 / 1,7 / 1,0 | [7,5] · [15–20] · [5] |
| manhã | 5 / 27 / 13 | 2,1 / 0,8 / 0,2 | [10–12,5] · [27,5–37,5] · [5–10] |
| meio-dia | 10 / 30 / 16 | 2,5 / 1,2 / 0,5 | [20–27,5] · [30–37,5] · [15–22,5] |
| tarde | 11 / 27 / 14 | 1,8 / 1,0 / 0,2 | [15–20] · [27,5–35] · [10–15] |
| noite | 7 / 21 / 11 | 2,2 / 1,8 / 0,7 | [12,5–15] · [22,5–25] · [10] |

Treino M+Q é a dobra de Brooklyn, B+Q a de Manhattan e M+B a de Queens.

## Leitura

1. **A leitura do §23 precisa ser corrigida.** Lá se escreveu que fixo e semáforo "não são identificados
   separadamente". O perfil mostra outra coisa.
   - **Dentro de cada dobra, os dados determinam bem os dois termos.** A faixa de 1% do semáforo tem de 0 a 10 s
     de largura, e o condicionamento fica entre 9 e 27, longe de uma crista.
   - **O que acontece é que dobras diferentes chegam, com segurança, a valores diferentes.** No mesmo nível de
     atividade (z = 2,5), o semáforo ao meio-dia sai 10 s quando o treino é Manhattan + Queens, 30 s com Brooklyn
     + Queens e 16 s com Manhattan + Brooklyn. As faixas de 1% não se sobrepõem.
2. **Isso é heterogeneidade entre distritos, não falta de informação.** Cada par de distritos de treino "prefere"
   uma divisão diferente, porque os distritos diferem em algo que o modelo não tem. Pode ser a forma da relação
   com a atividade, que talvez não seja uma reta, ou algo do próprio distrito, como meio-fio, pontes, vias
   expressas ou o padrão de embarque. O semáforo sai mais caro sempre que Manhattan fica fora do treino. Isso
   sugere que, sem Manhattan, o modelo põe no semáforo um custo que, com Manhattan, vai para outros termos.
3. **O erro no distrito deixado de fora muda pouco dentro da faixa de 1%:** de 0,2 a 2,7 pontos percentuais, e o
   maior é no fixo de zonas pouco ativas (a₀). Dentro de uma dobra, a escolha fina da divisão não decide a
   transferência. O que decide é a dobra, isto é, quais distritos entram no treino.
4. **O que isso muda nas próximas etapas:**
   - **Etapa b.** O critério de consistência entre dobras (§25.3) passa a ser o teste central. Se o fixo medido
     pela distância das viagens for parecido nas três dobras, a heterogeneidade estava no fixo. Se não for, está
     em outro lugar.
   - **Etapa c.** O modelo hierárquico já prevê essa situação: a variância entre distritos τ é justamente a
     heterogeneidade que a etapa a encontrou. Com 5 distritos, τ fica melhor estimado, e a faixa de incerteza do
     distrito novo fica mais larga, como deve ser.
   - **Etapa d.** Não roda.

Resultados por dobra e período: `docs/resultados/e44/perfil.json`.

---

# PLANO §25.3, etapa b (E44o): o tempo fixo medido pela distância de cada viagem (28/11/2026)

**Método.** A etapa tem dois estágios.

1. **Estágio 1: o tempo fixo direto das viagens.** Cada célula é uma combinação de zona de origem, zona de destino e
   período. Em cada célula com pelo menos 50 viagens (só dias ímpares), ajusta-se uma reta mediana do tempo contra
   a distância declarada. A reta é robusta a viagens atípicas. O intercepto é o tempo de uma viagem de distância
   zero.
   - Desse intercepto se tiram as conversões da rota, pelo custo do 3f conjunto.
   - O que sobra é o tempo fixo da célula.
   - Uma reta a(ū) liga o tempo fixo à atividade da zona, ajustada direto nas células.
   - A regressão inversa (distância contra tempo) dá o outro extremo do viés por erro na distância.
2. **Estágio 2: o 3d com o fixo preso ("3e").** O 3d do §23 é reajustado com a(ū) fixo nos valores do estágio 1. O
   resultado prevê o distrito deixado de fora, nos dias pares.

## Resultado pelo critério registrado

| Critério (§25.3) | Exigido | Obtido | |
| --- | --- | --- | --- |
| Consistência entre dobras: mesmo sinal de a₁ − a₀, a₁ variando até 1 min, s₀ e s₁ entre 10 e 40 s | ≥ 4 de 5 períodos | 0 de 5 | falha |
| Não piorar: erro do 3e ≤ 3d + 1 p.p. | todos os períodos menos 1, em Brooklyn e Queens | Brooklyn piora em 1, Queens em 3 | falha |

**A etapa b falha.** Pela pipeline do §25.6, a etapa c segue com a variante c′: o 3d com o prior a ~ N(1,5; 1,5²).

## Por dobra e período (erro mediano no distrito de fora, %; viés de viagens curtas entre parênteses)

| Distrito de fora | Período | Fixo do estágio 1, a₀ → a₁ (min) | 3e | 3d | Controle 1 | Semáforo do 3e, s₀ / s₁ (s) |
| --- | --- | --- | --- | --- | --- | --- |
| Brooklyn | madrugada | 3,48 → 1,61 | 11,9 (+4) | 11,8 (+7) | 10,9 | 2 / 10 |
| Brooklyn | manhã | 2,96 → 2,94 | 17,7 (+2) | 18,7 (0) | 13,5 | 0 / 16 |
| Brooklyn | meio-dia | 3,50 → 7,44 | 18,0 (+18) | 15,8 (+6) | 11,7 | 2 / 21 |
| Brooklyn | tarde | 3,39 → 5,98 | 20,2 (+5) | 19,5 (−4) | 11,8 | 1 / 15 |
| Brooklyn | noite | 2,86 → 4,53 | 13,9 (+15) | 13,0 (+11) | 10,2 | 3 / 14 |
| Queens | madrugada | 1,03 → 1,47 | 9,1 (+10) | 8,5 (+9) | 9,3 | 7 / 8 |
| Queens | manhã | 2,55 → 3,57 | 12,6 (+23) | 10,0 (0) | 11,5 | 7 / 12 |
| Queens | meio-dia | 2,15 → 7,29 | 11,5 (+23) | 9,7 (−1) | 10,8 | 12 / 16 |
| Queens | tarde | 2,00 → 5,96 | 10,6 (+14) | 8,9 (−4) | 10,6 | 10 / 12 |
| Queens | noite | 0,80 → 4,23 | 10,5 (+8) | 10,4 (+3) | 10,1 | 10 / 10 |
| Manhattan | madrugada | 1,69 → 2,07 | 13,1 (+5) | 13,4 (−7) | 12,0 | 14 / 16 |
| Manhattan | manhã | 0,95 → 2,27 | 14,3 (+14) | 14,4 (−2) | 13,1 | 22 / 28 |
| Manhattan | meio-dia | 1,83 → 2,99 | 13,9 (−1) | 14,3 (−10) | 15,5 | 24 / 29 |
| Manhattan | tarde | 1,21 → 2,39 | 12,6 (+6) | 12,7 (−3) | 12,1 | 24 / 28 |
| Manhattan | noite | 0,83 → 2,49 | 10,6 (+5) | 11,3 (−6) | 11,1 | 19 / 22 |

O Controle 1 é o 3f conjunto. Manhattan não decide e aparece só como informação.

## Leitura

1. **O fixo medido pela distância sai alto demais.** Ele fica entre 1 e 7,4 min, contra 0,2 a 2,5 min no 3d. O 3e
   superestima as viagens curtas em até 23%.
2. **A causa provável é o erro na distância declarada.**
   - Dentro de uma célula, a distância varia pouco, e parte dessa variação é ruído: desvios, arredondamento do
     taxímetro, embarque longe do centro da zona.
   - Ruído na variável explicativa achata a inclinação e infla o intercepto. É o viés clássico de erro nas variáveis.
   - A inclinação direta dá 2,3 a 3,5 min/km, de 17 a 26 km/h. A inversa dá de 3,8 a 14 min/km. Entre as duas cabe
     quase qualquer fixo, então o limite da regressão inversa não informa nada.
3. **O fixo do estágio 1 também cresce com a atividade de forma implausível:** ao meio-dia, 7,3 min nas zonas mais
   ativas. Para compensar, o estágio 2 empurra o semáforo para perto de zero em Brooklyn (0 a 3 s nas zonas pouco
   ativas).
4. **Há uma exceção.** Na dobra de Manhattan (treino em Brooklyn e Queens), o 3e fica igual ou melhor que o 3d nos 5
   períodos, com semáforo plausível (14 a 29 s). Mas é a dobra que não decide, e o critério de consistência pede as
   três dobras.
5. **Conclusão.** A variação de distância dentro de uma célula não basta para separar o tempo fixo. Sem um dado
   melhor (GPS de trajeto ou tempo parado), o fixo só pode ser contido por um prior, que é a variante c′ da etapa c.

Resultados por dobra e período: `docs/resultados/e44/fixo.json`.

---

# PLANO §25.5, etapa c (E44p): média comum entre distritos e previsão de um distrito novo (28/11/2026)

**Método.** Bayes empírico em dois níveis, na variante c′, porque a etapa b falhou.

1. **Nível 1.** O 3d do §23 é ajustado em cada distrito de treino sozinho (Manhattan, Brooklyn e Queens), em cada
   período. Para o fixo, usa-se o prior a ~ N(1,5; 1,5²) min. Cada ajuste dá 11 parâmetros θ_b.
2. **Nível 2.** Para cada parâmetro k, os três θ_bk são tratados como sorteios de N(μ_k, τ_k²).
   - O prior de μ_k vem de engenharia:
     - semáforo lognormal com mediana de 22 s;
     - cruzamento entre 0 e 20 s e conversão entre 0 e 30 s;
     - ritmo entre 8 e 60 km/h;
     - fixo N(1,5; 1,5²).
   - A posterior de μ_k é calculada numa grade, e o ponto usado é a moda.
   - A dispersão entre distritos é τ_k = λ × largura plausível. λ é escolhido deixando um distrito de treino de fora
     e prevendo-o com o μ dos outros dois.
3. **Distrito novo.** A previsão pontual usa μ. A faixa de 80% sorteia 400 θ de N(μ, τ² + var μ).
4. **Ordem.** μ, λ e os controles foram congelados num commit antes de ler qualquer viagem do Bronx ou de Staten Island.

## O que foi congelado

| Período | λ escolhido | Erro da validação no treino (λ = 0,05 → 0,8) | Semáforo de μ, u₀ / u₁ (s) | Fixo de μ, u₀ / u₁ (min) | μ plausível |
| --- | --- | --- | --- | --- | --- |
| madrugada | 0,05 | 19,9 → 29,9% | 14 / 14 | 0,94 / 1,16 | sim |
| manhã | 0,05 | 16,8 → 18,7% | 15 / 26 | 0,46 / 0,78 | sim |
| meio-dia | 0,05 | 17,4 → 22,3% | 26 / 25 | −1,85 / 2,23 | não (fixo < 0) |
| tarde | 0,05 | 14,2 → 16,7% | 22 / 24 | −0,70 / 1,86 | não (fixo < 0) |
| noite | 0,05 | 18,5 → 24,0% | 17 / 18 | −0,30 / 2,08 | não (fixo < 0) |

λ ficou no menor valor da grade registrada em todos os períodos. A validação queria um λ ainda menor, mas a grade
não foi estendida depois de ver o resultado.

## Resultado no distrito novo (erro mediano, %; viés de viagens curtas entre parênteses)

| Distrito | Período | Células | Hierárquico | Controle 1 (3f conjunto) | Controle 2 (fator do treino) | Teto (fator do destino) | Cobertura da faixa de 80% |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Bronx | madrugada | 861 | **8,5 (−1)** | 9,8 (+3) | 15,1 (−11) | 13,9 (−18) | 72% |
| Bronx | manhã | 1.226 | 16,6 (−14) | 12,2 (0) | 14,3 (−11) | 14,5 (−20) | 34% |
| Bronx | meio-dia | 1.289 | 14,7 (−29) | 10,9 (+3) | 17,7 (−10) | 15,8 (−20) | 38% |
| Bronx | tarde | 1.204 | 13,8 (−20) | 11,3 (0) | 17,0 (−7) | 14,3 (−16) | 35% |
| Bronx | noite | 1.134 | 10,4 (−13) | 8,8 (+4) | 19,6 (−11) | 14,3 (−23) | 62% |
| Staten Island | madrugada | 87 | 13,0 (+23) | 11,2 (+25) | 22,5 (+29) | 10,4 (+5) | 53% |
| Staten Island | manhã | 187 | 13,5 (+52) | 11,8 (+50) | 41,5 (+105) | 10,1 (+44) | 49% |
| Staten Island | meio-dia | 218 | 13,6 (+25) | 14,8 (+32) | 47,7 (+75) | 11,2 (+20) | 47% |
| Staten Island | tarde | 178 | 15,5 (–) | 15,0 (–) | 48,7 (–) | 13,2 (–) | 41% |
| Staten Island | noite | 149 | 19,1 (+33) | 11,8 (+31) | 43,2 (+61) | 9,8 (+15) | 34% |

"–": nenhuma célula curta. Staten Island tem menos de 300 células com 20 ou mais viagens em todos os períodos. Pela
regra registrada, ela só é reportada e não decide.

## Veredito pelo critério registrado

Um período passa se cumprir tudo:
- erro de até 15%;
- viés de viagens curtas dentro de ±10%;
- vencer o Controle 1 e o Controle 2;
- μ plausível.

O critério exige 4 de 5 períodos no Bronx.

**O Bronx passa só na madrugada: 1 de 5. A etapa c falha.** Nos outros quatro períodos, o hierárquico perde para o
3f conjunto e subestima as viagens curtas em 13% a 29%.

## Leitura

1. **O 3f conjunto, sem dependência da atividade, continua sendo o melhor modelo transferível.** No Bronx ele
   vence o hierárquico em 4 de 5 períodos, com viés de curtas perto de zero. Em Staten Island ele também fica à
   frente na maioria dos períodos.
2. **A falha vem de extrapolação, não da hierarquia em si.**
   - Cada distrito cobre só um trecho da escala de atividade:
     - Manhattan fica perto de u = 1;
     - Queens, perto de u = 0,2;
     - o Bronx, em u = 0,06, abaixo de todos.
   - O θ_b de Manhattan em u = 0 é extrapolação da sua reta, e por isso sai com fixo de −1,6 a −7,2 min. A média
     comum herda esse valor: o fixo de μ em u₀ fica negativo em 3 períodos.
   - O Bronx está justamente nessa ponta. Por isso o hierárquico erra para baixo nas viagens curtas, que são as que
     mais pesam o fixo.
   - Na madrugada, o fixo de μ ficou perto de 1 min nos dois extremos, e o hierárquico venceu todos os
     controles. Na manhã, o fixo também é positivo, mas baixo (0,5 min), e o viés de curtas ainda chega a −14%.
3. **A faixa de 80% é estreita demais.** A cobertura vai de 34% a 72%, contra 80% esperados. Com três distritos, a
   validação escolhe a menor dispersão possível. Três distritos não bastam para estimar a variância entre eles.
4. **Uma reta por distrito, mediada entre distritos, não é o mesmo que uma reta ajustada sobre todos.** O 3d
   conjunto do §23 usava todos os distritos juntos para estimar a inclinação da atividade. Aqui, cada inclinação é
   estimada só dentro de um trecho curto e depois tirada a média.

## O que isso fecha no §25

| Etapa | Resultado |
| --- | --- |
| a (perfil) | fixo e semáforo são bem determinados dentro de cada dobra; as dobras discordam entre si |
| b (fixo pela distância) | falha: o erro na distância declarada infla o intercepto |
| c (hierárquico, c′) | falha: 1 de 5 períodos no Bronx; extrapolação da reta de atividade |
| d (rota) | não acionada |

Nenhuma das quatro etapas produziu um modelo que dependa da atividade e transfira melhor que o 3f conjunto. Para o
E45, o modelo transferível continua sendo o 3f conjunto: custos fixos por tipo de via e por evento, iguais em toda a
cidade.

Resultados: `docs/resultados/e44/hier_congelado.json` (congelado antes do teste) e `docs/resultados/e44/hier.json`.

# PLANO §26: síntese do E44 e o ajuste final nos cinco distritos (E44j / E44r)

O E44 termina com uma decisão simples: o modelo que vai para o motor é o **3f conjunto**. Ele tem um ritmo (min/km)
por classe de via, um custo por semáforo, por cruzamento sem controle e por conversão cruzando o fluxo, e um tempo
fixo por viagem. Os custos são os mesmos em toda a cidade, com um conjunto por período do dia. Os modelos que
dependiam da atividade da área (3d, hierárquico, resíduo, classificador de semáforo) não transferiram em nenhum
teste registrado e ficaram de fora.

## Como foi o ajuste final

- **Método.** O mesmo do controle 1 do §25:
  - Rota inicial pelo OSM. Cada viagem vira uma linha com os km por classe de via e as contagens de eventos ao
    longo da rota.
  - Mínimos quadrados com limites (BVLS) dão os custos.
  - Os custos novos refazem as rotas, e o ciclo se repete até as rotas pararem de mudar (ponto fixo; 6 a 8
    voltas).
  - Duas partidas diferentes chegaram ao mesmo erro de treino, a menos de 0,01%.
- **Treino.** Os dias ímpares dos cinco distritos juntos: Manhattan, Brooklyn, Queens, Bronx e Staten Island.
- **Sem critério de aprovação.** É o ajuste final, não um teste. O teste cego que resta é Chicago (E47).
- **O que se relata.** O erro nos dias pares de cada distrito: dias novos dos mesmos lugares, e não transferência.

## Os custos aprendidos

Velocidade equivalente (km/h) por classe de via e custos por evento. Entre parênteses, o ajuste anterior, só com
três distritos (Manhattan, Brooklyn e Queens).

| Período | expressa | arterial | coletora | local | semáforo (s) | cruz. (s) | conversão (s) | fixo (min) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| madrugada | 49,5 (48,5) | 53,6 (54,8) | 59,7 (65,3) | 36,4 (35,8) | 10,1 (10,1) | 0,0 (0,0) | 30,9 (31,2) | 1,93 (1,96) |
| manha | 37,9 (37,0) | 33,5 (33,8) | 101,6 (100,0) | 37,1 (35,4) | 20,0 (19,8) | 0,0 (0,0) | 40,8 (28,3) | 2,08 (2,31) |
| meio_dia | 33,8 (32,6) | 26,1 (24,4) | 120,0 (120,0) | 47,0 (42,6) | 30,5 (29,5) | 0,0 (0,0) | 18,2 (6,7) | 2,63 (2,97) |
| tarde | 29,3 (28,5) | 29,2 (28,4) | 101,0 (93,1) | 34,3 (32,2) | 23,8 (23,1) | 0,0 (0,0) | 25,5 (15,1) | 2,28 (2,48) |
| noite | 41,9 (40,8) | 41,3 (39,5) | 120,0 (120,0) | 41,9 (40,5) | 18,3 (17,5) | 0,0 (0,0) | 20,3 (18,6) | 2,50 (2,63) |

**O que mudou com Bronx e Staten Island no treino:** quase nada.
- O semáforo, as velocidades da expressa, da arterial e da local, e o tempo fixo mudam até 12% (o tempo fixo cai de 0,03 a 0,34 min).
- A conversão é o custo que mais se move: sobe 10 a 12 s ao meio-dia e à tarde. Ela é pouco determinada, porque
  conversões e semáforos aparecem quase sempre juntos.
- O tempo fixo é positivo em todos os períodos, de 1,9 a 2,6 min. Isso cobre a saída e a chegada, que o grafo não
  vê.

**Dois sinais de alerta na checagem de plausibilidade:**
1. **A coletora sai rápida demais.** Em quatro períodos, a velocidade passa de 100 km/h e encosta no limite de
   120 km/h. Isso não é velocidade real de rua.
   - A leitura mais provável: a classe coletora (tertiary no OSM) é pouco usada nas rotas e aparece misturada a
     trechos que o ajuste não separa. O coeficiente dela absorve folga de outras classes, sem que isso mude o erro.
   - No motor, isso pode atrair rotas para as coletoras. A conferência de plausibilidade do E45a (§27.3) mostra se
     isso pesa nos tempos de viagem.
2. **A conversão passa do limite plausível** na madrugada (31 s) e na manhã (41 s).

O cruzamento sem controle continua em zero em todos os períodos, como em todos os ajustes do E44.

## Erro nos dias pares

Mediana do erro relativo absoluto do tempo médio por célula origem–destino. Entre parênteses, o ajuste de três
distritos.

| Período | Manhattan | Brooklyn | Queens | Bronx | Staten Island |
| --- | --- | --- | --- | --- | --- |
| madrugada | 8,8% (9,0%) | 9,5% (9,7%) | 8,5% (8,5%) | 9,5% (9,8%) | 10,9% (11,2%) |
| manha | 11,7% (11,7%) | 11,4% (11,8%) | 10,9% (11,0%) | 11,9% (12,2%) | 11,2% (11,8%) |
| meio_dia | 14,2% (14,1%) | 11,3% (11,6%) | 10,4% (11,2%) | 10,3% (10,9%) | 15,1% (14,8%) |
| tarde | 11,1% (10,9%) | 11,2% (11,4%) | 9,8% (9,8%) | 10,8% (11,3%) | 15,1% (15,0%) |
| noite | 9,6% (9,4%) | 9,6% (9,6%) | 8,4% (8,7%) | 8,5% (8,8%) | 12,1% (11,8%) |

Viés nas viagens curtas: o tempo previsto contra o observado nas células curtas. O número de células curtas está
entre parênteses.

| Período | Manhattan | Brooklyn | Queens | Bronx | Staten Island |
| --- | --- | --- | --- | --- | --- |
| madrugada | −3% (313) | +5% (80) | +10% (51) | +3% (92) | +26% (3) |
| manha | +2% (341) | +6% (103) | +10% (53) | −1% (87) | +52% (2) |
| meio_dia | −3% (347) | +11% (102) | +8% (45) | +2% (94) | +33% (1) |
| tarde | −3% (332) | +8% (95) | +0% (43) | +1% (88) | — |
| noite | −2% (319) | +12% (89) | +5% (44) | +3% (82) | +30% (2) |

## Leitura

1. **Ao entrar no treino, o Bronx melhora 0,3 a 0,6 ponto.** Manhattan quase não muda. Com custos iguais em toda a
   cidade, há pouco a ganhar com mais distritos: o modelo já estava perto do que essas variáveis explicam.
2. **O erro fica entre 8% e 15%** em todos os distritos e períodos. Staten Island é o pior caso, com 11% a 15%.
3. **Brooklyn superestima as viagens curtas** em 5% a 12%, em todos os períodos. Um custo único para a cidade não
   acerta ao mesmo tempo as curtas de Manhattan e as de Brooklyn.
4. **Os vieses de Staten Island não dizem nada:** saem de 1 a 3 células.

Resultados: `docs/resultados/e44/conjunto5.json`. O arquivo que o motor lê é
`src/urbansim/world/network/friction_models/conjunto5.json`.
