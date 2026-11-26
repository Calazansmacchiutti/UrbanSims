# Pesquisa: otimização quântica de frota (inspiração: Alexandre Pfeifer, IBM)

> Feita em 25/11/2026 por busca na web: imprensa, arXiv, IEEE e blogs da IBM. Ponto de partida: a referência ao
> trabalho que Alexandre Pfeifer (IBM) apresenta, uma modelagem quântica para carregar uma frota de veículos
> **minimizando o tamanho da frota, o tempo, a distância e os caminhões necessários**. Esta nota só investiga e
> registra. Nada foi implementado; a §7 traz uma proposta que depende de aprovação.

## 1. Quem é e o que se encontrou

- **Alexandre Pfeifer** é o líder de negócios de computação quântica da IBM para a América Latina desde 2024
  (Bloomberg Línea, Convergência Digital, palestra no Qiskit Fall Fest 2026). Nas entrevistas, ele fala do roteiro
  da IBM para um computador tolerante a falhas em 2029, da dificuldade de escalar sem perder precisão e da
  falta de talentos na região.
- **Não achei artigo técnico, código ou caso publicado em nome dele** sobre carregamento de frota. O problema que
  ele descreve é, porém, um caso de uso conhecido da IBM: roteamento e carregamento de veículos formulado como
  QUBO e resolvido com QAOA. A IBM tem trabalhos publicados nessa linha:
  - com a ExxonMobil (roteamento marítimo, IEEE TQE 2021);
  - com uma montadora de veículos comerciais (entregas com muitas paradas, relatório de logística da IBM);
  - uma patente de roteamento híbrido clássico-quântico com decomposição em subgrupos.
- **Conclusão:** a apresentação dele deve ser uma versão comercial dessa linha. As referências técnicas que
  podemos verificar estão na §8.

## 2. O problema, em linguagem de pesquisa operacional

"Carregar uma frota minimizando frota, tempo, distância e caminhões" junta três problemas clássicos:

| Peça | Nome na literatura | Complexidade |
|---|---|---|
| Quais pedidos vão em qual caminhão, respeitando a capacidade | Bin packing (1D por peso; 2D/3D por dimensões) | NP-difícil |
| Em que ordem cada caminhão visita os clientes | Roteamento de veículos com capacidade (CVRP), com janelas de tempo (VRPTW) | NP-difícil |
| Quantos caminhões usar | Objetivo de frota mínima (*fleet-size VRPTW*) | NP-difícil junto com os dois acima |
| Tudo junto, com a geometria da carga | 2L-CVRP / 3L-CVRP (roteamento com carregamento) | NP-difícil |

Os quatro objetivos costumam ser tratados em ordem lexicográfica: primeiro o número de veículos, depois a
distância ou o tempo. É assim nos benchmarks de Solomon e de Gehring e Homberger. A alternativa é uma soma
ponderada, o que numa QUBO equivale a escolher os pesos das penalidades.

## 3. Como o problema vira um problema quântico

```mermaid
flowchart LR
    P["Problema com restrições<br/>CVRP / VRPTW + carga"] --> F{"Formulação binária"}
    F -->|"nó-posição<br/>x[v,i,t]"| Q1["QUBO<br/>~ n²·K variáveis"]
    F -->|"arco<br/>x[i,j,v]"| Q2["QUBO<br/>precisa corrigir subciclos"]
    F -->|"rota (set partitioning)<br/>y[r]"| Q3["QUBO pequena,<br/>rotas geradas antes"]
    Q1 --> PEN["Restrições viram penalidades<br/>A·(Σx − 1)²"]
    Q2 --> PEN
    Q3 --> PEN
    PEN --> S{"Solver"}
    S --> QAOA["QAOA / VQE<br/>porta lógica (IBM, Qiskit)"]
    S --> QA["Recozimento quântico<br/>(D-Wave)"]
    S --> CL["Clássicos sobre a mesma QUBO<br/>recozimento simulado, tabu"]
    QAOA --> POS["Pós-processamento:<br/>reparar soluções inviáveis"]
    QA --> POS
    CL --> POS
```

- **QUBO** (otimização binária quadrática sem restrições) é a forma de entrada comum de QAOA e do recozimento.
  Cada restrição vira uma penalidade quadrática. O peso dela tem de ser grande o bastante para não compensar
  violá-la, e pequeno o bastante para não achatar a paisagem de energia. Calibrar esses pesos é a maior fonte
  de soluções inviáveis.
- **Harwood et al. (IBM e ExxonMobil, 2021)** compararam formulações de roteamento com janela de tempo
  (sequência, arco e rota) por métricas de dificuldade da QUBO resultante. A formulação por rotas gera a QUBO
  menor, mas desloca o trabalho para a geração das rotas.
- **Contagem de qubits:**
  - A formulação nó-posição cresce com n²·K (n clientes, K veículos).
  - Para instâncias em que haveria vantagem, o estudo da Volkswagen e de Jülich (2025) estima mais de 200 mil
    qubits na QUBO contra cerca de 7.685 numa formulação de ordem superior (HOBO).
  - Num recozedor, uma QUBO densa cabe só até cerca de 169 variáveis.
- **Frota mínima direto na QUBO:** a "geração gulosa de rotas" quântica (arXiv 2405.03054, 2024) monta as rotas
  uma por vez e conta quantas precisou. É o trabalho mais próximo do objetivo "frota mínima" com janelas de tempo.
- **Carregamento:**
  - Q4RealBPP (Romero et al., *Scientific Reports* 2023) e Rahmani et al. (2024) tratam o bin packing 3D de forma
    híbrida, com estabilidade da carga e limite de peso.
  - Não achei trabalho que resolva roteamento e carregamento 3D juntos numa só formulação quântica.

## 4. O que a evidência mostra hoje

| Trabalho | Hardware | Tamanho | Resultado |
|---|---|---|---|
| QAOA para VRP no IBM System One (arXiv 2505.01614, 2025) | porta lógica, IBM | poucos clientes | funciona de ponta a ponta; limitado pela profundidade do circuito e pela decoerência |
| Dial-a-ride com janelas de tempo (Eder, 2026) | D-Wave + reparo clássico | até 14 pedidos | perto do ótimo |
| Ride pooling (Cattelan e Yarkoni, *Sci. Rep.* 2024) | metaheurísticas e quânticos | pequeno | formulação; compara com as QUBOs de TSP e VRP |
| Despacho de micromobilidade (Goto e Ohzeki, 2026) | recozimento | pequeno | QUBO com demanda bayesiana; comparado a solvers clássicos |
| Rotas da Aisin, caminhões (*Sci. Rep.* 2023) | recozimento, um caminhão por vez | industrial, decomposto | o quântico entra como sub-rotina |
| Einride com IonQ (2026) | íon aprisionado, até 130 qubits | lacunas da escala de caminhões | fluxo híbrido |
| Branch-price-and-cut com pricing quântico (arXiv 2412.15665) | recozimento | subproblemas | "promissor *se* o hardware avançar" |
| Volkswagen e Jülich, estimativa de recursos (arXiv 2509.11469, 2025) | — | escala de vantagem | **vantagem improvável no hardware atual (NISQ)** |

**Leitura honesta:**
- Nenhum trabalho mostra vantagem quântica em roteamento ou carregamento de frota contra os melhores solvers
  clássicos (OR-Tools, LKH-3, HGS-CVRP, Gurobi).
- Tudo o que funciona é híbrido. O clássico decompõe o problema, o quântico resolve um pedaço pequeno, e o
  clássico repara o resultado.
- O próprio grupo de otimização da IBM, junto com o ZIB (Koch et al., **QOBLIB**, 2025), define o padrão de prova.
  O benchmark não depende do modelo, compara com as melhores heurísticas clássicas e não aceita ganhar de uma
  baseline fraca.

## 5. O ponto central para o UrbanSimulation: o nosso problema já é polinomial

O nosso N* é a frota mínima para atender pedidos de uma pessoa por carro, sem carga. Ele usa três partes, e
**todas já têm algoritmo exato e polinomial**:

| Parte | Como resolvemos | Complexidade | Uma QUBO ajudaria? |
|---|---|---|---|
| Piso offline: frota mínima com as viagens conhecidas | cobertura mínima de caminhos = emparelhamento bipartido máximo | P (Hopcroft-Karp) | **Não.** Seria resolver um problema fácil com um método aproximado. |
| Despacho em lote | problema de designação (húngaro) | P, O(n³) | **Não.** O mesmo motivo. |
| Reposicionamento da plataforma | problema de transporte | P (programação linear com solução inteira) | **Não.** |
| N* sob demanda estocástica | simulação + bisseção + bootstrap | não é um problema de otimização único | Não se aplica. |

O problema de Pfeifer é difícil por causa de **capacidade, várias paradas por veículo e geometria da carga**.
O nosso não tem nenhum dos três. Pôr QAOA no nosso despacho trocaria um ótimo garantido por um aproximado.
Seria um resultado negativo previsível, e não uma inspiração útil.

## 6. Onde a inspiração entra de verdade

Ela entra quando o problema fica NP-difícil. Há três extensões naturais do projeto que fazem isso:

1. **Corrida compartilhada (*pooling*):** dois ou mais passageiros por carro. A designação vira um problema de
   emparelhamento de viagens com desvio máximo (Alonso-Mora et al. 2017), que é NP-difícil. Existe QUBO publicada
   para isso (Cattelan e Yarkoni 2024). É a extensão mais próxima do que já temos.
2. **Variante logística:** caminhões com capacidade, entregas com janela de tempo e frota mínima. É o problema de
   Pfeifer propriamente dito. Reaproveita a rede real versionada (Cachoeirinha, Westminster), o gerador de
   demanda e o EventLog.
3. **Carregamento:** bin packing 1D (peso) primeiro e 2D/3D depois, como sub-rotina de quantos caminhões são
   necessários.

```mermaid
flowchart TB
    R["Rede real versionada<br/>(já existe)"] --> I["Gerador de instâncias<br/>clientes, pesos, janelas"]
    D["Gerador de demanda<br/>Poisson / Cox (já existe)"] --> I
    I --> C1["Exato clássico<br/>MILP, instâncias pequenas: o ótimo"]
    I --> C2["Heurística clássica forte<br/>OR-Tools / HGS"]
    I --> Q["QUBO do mesmo problema"]
    Q --> Q1["QAOA no simulador Qiskit<br/>≤ ~25 qubits"]
    Q --> Q2["Recozimento simulado<br/>(baseline sobre a QUBO)"]
    C1 --> M["Mesmas métricas:<br/>gap ao ótimo, % viável, tempo, qubits"]
    C2 --> M
    Q1 --> M
    Q2 --> M
```

## 7. Proposta (só no radar: em 26/11/2026 o usuário decidiu não trabalhar nisto agora)

**E40: bancada de frota mínima de caminhões, clássica contra quântica.** Rascunho dos critérios, a registrar antes
de rodar:

- **Pergunta:** numa instância CVRP com frota mínima gerada sobre a nossa rede real, a QUBO resolvida com QAOA
  (simulada) chega ao mesmo número de caminhões que o ótimo clássico?
- **Instâncias:** 4 a 12 clientes (o limite do simulador clássico de circuitos) e 30 sementes por tamanho.
- **Métricas:**
  - taxa de soluções viáveis;
  - acerto no número de caminhões;
  - gap de distância ao ótimo;
  - tempo;
  - qubits e profundidade do circuito.
- **Baseline obrigatória:** recozimento simulado sobre a **mesma** QUBO. Ela separa o que vem da formulação do que
  vem do método quântico.
- **Quando conta como falha:**
  - QAOA com viabilidade abaixo de 90%; ou
  - pior que o recozimento simulado na mesma QUBO; ou
  - acerto de frota abaixo do OR-Tools.

  Esse é o resultado esperado pela literatura, e registrá-lo também é uma entrega: mostra com dado o porquê da
  §4.
- **Dependências novas:** `qiskit`, `qiskit-optimization` e `ortools`, num extra opcional `quantum`.
- **Fica fora:** hardware real da IBM, que exige conta e fila, e carregamento 3D. Os dois ficam para uma segunda
  rodada.

## 8. Fontes

- Pfeifer e a IBM Quantum na América Latina:
  - [Bloomberg Línea](https://www.bloomberglinea.com.br/tech/computacao-quantica-ja-causa-impacto-em-corrida-por-competitividade-diz-chefe-da-ibm/)
  - [Convergência Digital](https://convergenciadigital.com.br/mercado/ibm-avanca-para-computacao-quantica-tolerante-a-falhas/)
  - [Spacemoney](https://www.spacemoney.com.br/tecnologia/computacao-quantica-ibm-microsoft-escala)
  - [Qiskit Fall Fest 2026](https://qiskitfallfest.com.br/)
- IBM e ExxonMobil:
  - Harwood et al., *Formulating and Solving Routing Problems on Quantum Computers*, IEEE TQE 2 (2021),
    [DOAJ](https://doaj.org/article/310738c0cf864cf98371f115fae7b3a6)
  - [Notícia na CACM](https://cacm.acm.org/news/250641-ibm-and-exxonmobil-are-building-quantum-algorithms-to-solve-maritime-routing-problems/fulltext)
- [IBM, *Exploring quantum computing use cases for logistics*](https://ibm.com/downloads/documents/us-en/107a02e97cc8fc9f)
- [Tutorial de roteamento de veículos do Qiskit Optimization](https://qiskit.org/ecosystem/optimization/tutorials/07_examples_vehicle_routing.html)
- [QAOA para VRP em hardware IBM (arXiv 2505.01614)](https://arxiv.org/html/2505.01614v2)
- [Estimativa de recursos para CVRP, Volkswagen e Jülich (arXiv 2509.11469)](https://arxiv.org/html/2509.11469v1)
- [Geração gulosa de rotas quântica, frota mínima com janelas de tempo (arXiv 2405.03054)](https://arxiv.org/abs/2405.03054)
- [Sub-rotinas quânticas em branch-price-and-cut (arXiv 2412.15665)](https://arxiv.org/html/2412.15665v1)
- [Tabu híbrido com D-Wave (arXiv 2501.12652)](https://arxiv.org/html/2501.12652v2)
- [Ride pooling em QUBO (Cattelan e Yarkoni 2024)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11347610/)
- [Despacho de micromobilidade por recozimento (arXiv 2601.20887)](https://arxiv.org/abs/2601.20887)
- [Rotas de caminhões da Aisin (*Sci. Rep.* 2023)](https://www.nature.com/articles/s41598-023-31765-8.pdf)
- [Einride com IonQ (arXiv 2604.11758)](https://arxiv.org/html/2604.11758v1)
- Bin packing:
  - [Q4RealBPP (arXiv 2308.02787)](https://ar5iv.labs.arxiv.org/html/2308.02787)
  - [Bin packing 3D híbrido (arXiv 2408.15365)](https://arxiv.org/pdf/2408.15365)
- Benchmark:
  - [QOBLIB, Koch et al. 2025 (arXiv 2504.03832)](https://arxiv.org/abs/2504.03832)
  - [Blog da IBM](https://www.ibm.com/quantum/blog/qoblib)
- Revisões:
  - [*Quantum Computing in Transport Science* (arXiv 2503.21302)](https://arxiv.org/pdf/2503.21302)
  - [*Quantum Computing in Logistics and Supply Chain* (arXiv 2402.17520)](https://arxiv.org/pdf/2402.17520)

Cuidado: boa parte das fontes são preprints. As afirmações de desempenho precisam ser lidas no artigo original
antes de citar números numa apresentação.
