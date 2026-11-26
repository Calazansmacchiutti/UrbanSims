# Revisão de literatura

> Organizada pelos blocos de [ARQUITETURA.md](ARQUITETURA.md) e pelos entregáveis de [ENTREGAVEIS.md](ENTREGAVEIS.md).
> Referências verificadas na web em 23/11/2026. Na maioria dos casos li apenas o resumo e registros
> bibliográficos, sem o texto completo; números citados vêm dos resumos e devem ser conferidos antes de uso formal.

## Conclusão em uma linha

A literatura já tem três jeitos baratos de **limitar N\* antes de simular** (filas espaciais, redes de filas
fechadas e o limite ótimo com demanda conhecida). Quase todo trabalho de RL **fixa o tamanho da frota**. O
espaço deste projeto é estimar a frota mínima condicionada à política e ao cenário, com metamodelo e
critério de robustez.

## 1. Fluxograma: da literatura para a arquitetura

```mermaid
flowchart LR
    subgraph T["Temas da literatura"]
        L1["Filas e dimensionamento analítico<br/>Besbes 2022 · Zhang 2016 ·<br/>George 2011 · Benjaafar 2022"]
        L2["Frota mínima com demanda conhecida<br/>Vazifeh 2018"]
        L3["Rebalanceamento<br/>Pavone 2012"]
        L4["Compartilhamento<br/>Santi 2014 · Alonso-Mora 2017"]
        L5["Estudos de frota por agentes<br/>Fagnant 2014 · Spieser 2014 ·<br/>Chen 2016"]
        L6["Simuladores e ambientes<br/>FleetPy · AMoDeus · OpenHail"]
        L7["RL para frota<br/>Qin 2022 · Xu 2018 ·<br/>Gammelli 2021 · Pilot 2025"]
        L8["Demanda sintética<br/>Hörl e Balac 2021"]
        L9["Metodologia de simulação<br/>Welch · MSER-5 · Ankenman 2010"]
        L10["Energia e declividade<br/>Fiori 2016 · NREL"]
    end

    subgraph A["Blocos da arquitetura (entregáveis)"]
        B1["Verificação analítica [M0.2]"]
        B2["Estimador analítico de faixa de N*<br/>NOVO"]
        B3["Limite inferior offline<br/>NOVO"]
        B4["FleetSizer [M1.1, M1.2]"]
        B5["RebalancingPolicy [M2.2]"]
        B6["Pooling [M2.4]"]
        B7["SupplyModel e recarga [M3.2]"]
        B8["Ponte RL e momento da decisão [M6.1]"]
        B9["DemandModel calibrado [M4.5]"]
        B10["Aquecimento e réplicas [M0.1, M0.5]"]
        B11["Metamodelo [M5.3]"]
        B12["Energia por trecho [M4.2]"]
    end

    L1 --> B1
    L1 --> B2
    B2 --> B4
    L2 --> B3
    B3 --> B4
    L3 --> B5
    L4 --> B6
    L5 --> B7
    L5 --> B9
    L6 --> B8
    L6 --> B7
    L7 --> B8
    L7 --> B5
    L8 --> B9
    L9 --> B10
    L9 --> B11
    L10 --> B12
```

Os blocos marcados **NOVO** não existem no plano atual e são propostos pela revisão (seção 4).

## 2. Fichas por tema

### 2.1 Filas e dimensionamento analítico → M0.2, M1 e um novo estimador de faixa

| Referência | Ideia central | Uso no projeto |
| --- | --- | --- |
| Besbes, Castro e Lobel (2022). *Spatial Capacity Planning*. Operations Research 70(2):1271–1291. [doi](https://doi.org/10.1287/opre.2021.2112) | A regra da raiz quadrada (Erlang) não equilibra espera e utilização quando há tempo de busca espacial; a margem de segurança precisa crescer com a carga oferecida elevada a **2/3** | Teste de escala para o FleetSizer: N\* − carga deve crescer ~λ^(2/3), e não ~λ^(1/2). Mostra também que Erlang C sozinho é uma verificação fraca (M0.2) |
| Zhang e Pavone (2016). *Control of robotic mobility-on-demand systems: a queueing-theoretical perspective*. IJRR. [arXiv](https://arxiv.org/abs/1404.4391) | Rede de Jackson para frotas autônomas com rebalanceamento; estudo de caso em Manhattan | Modelo analítico de referência para N\* com rebalanceamento |
| George e Xia (2011). *Fleet-sizing and service availability for a vehicle rental system via closed queueing networks*. EJOR 211(1):198–207. [doi](https://doi.org/10.1016/j.ejor.2010.12.015) | Frota como rede de filas fechada; disponibilidade em função de N; frota que maximiza lucro | Base teórica da curva serviço × N e da camada de custo (M1.4) |
| Benjaafar, Wu, Liu e Gunnarsson (2022). *Dimensioning On-Demand Vehicle Sharing Systems*. Management Science 68(2):1218–1232. [doi](https://doi.org/10.1287/mnsc.2021.3957) | Limites inferior e superior **em forma fechada** para a frota mínima que cumpre uma meta de serviço | Faixa inicial da bisseção, o que corta rodadas de simulação |

### 2.2 Frota mínima com demanda conhecida → novo limite inferior

| Referência | Ideia central | Uso no projeto |
| --- | --- | --- |
| Vazifeh, Santi, Resta, Strogatz e Ratti (2018). *Addressing the minimum fleet problem in on-demand urban mobility*. Nature 557:534–538. [doi](https://doi.org/10.1038/s41586-018-0095-1) | "Rede de compartilhamento de veículos": frota mínima ótima quando as viagens são conhecidas; versão em tempo real ~30% menor que a frota de táxis de NYC | Limite inferior offline. A distância entre N\* da política online e esse limite mede o "preço de não conhecer o futuro" |

### 2.3 Rebalanceamento → M2.2

| Referência | Ideia central | Uso no projeto |
| --- | --- | --- |
| Pavone, Smith, Frazzoli e Rus (2012). *Robotic load balancing for mobility-on-demand systems*. IJRR 31(7):839–854. [doi](https://doi.org/10.1177/0278364912444766) | Modelo fluido; a política ótima de rebalanceamento sai de um **programa linear** | Heurística padrão de M2.2 e baseline para o RL |

### 2.4 Compartilhamento → M2.4

| Referência | Ideia central | Uso no projeto |
| --- | --- | --- |
| Santi et al. (2014). *Quantifying the benefits of vehicle pooling with shareability networks*. PNAS 111(37):13290–13294. [doi](https://doi.org/10.1073/pnas.1403657111) | Grafo de viagens compartilháveis; em NYC, quilometragem total cai 40% ou mais | Estimar o potencial de pooling antes de implementá-lo |
| Alonso-Mora et al. (2017). *On-demand high-capacity ride-sharing via dynamic trip-vehicle assignment*. PNAS 114(3):462–467. [doi](https://doi.org/10.1073/pnas.1611675114) | Atribuição viagem-veículo dinâmica; 3.000 veículos de capacidade 4 atendem 98% da demanda de táxis de NYC | Algoritmo de referência para M2.4; mostra o tamanho do efeito do pooling sobre N |

### 2.5 Estudos de frota por agentes → M3, M4.5

| Referência | Ideia central | Uso no projeto |
| --- | --- | --- |
| Fagnant e Kockelman (2014). *The travel and environmental implications of shared autonomous vehicles, using agent-based model scenarios*. TR Part C 40. [doi](https://doi.org/10.1016/j.trc.2013.12.001) | Cidade em **grade** com viagens sintéticas; 1 veículo compartilhado substitui ~11 particulares | Muito próximo do protótipo atual: bom ponto de comparação para a fase de grade |
| Spieser et al. (2014). *Toward a systematic approach to the design and evaluation of automated mobility-on-demand systems: a case study in Singapore*. Road Vehicle Automation, Springer. [doi](https://doi.org/10.1007/978-3-319-05990-7_20) | Critica estudos de frota baseados em simulação com **demanda irrealista**; usa dados medidos de Singapura | Justifica M4.5 (demanda calibrada) como portão antes de qualquer número absoluto |
| Chen, Kockelman e Hanna (2016). *Operations of a shared, autonomous, electric vehicle fleet*. TR Part A 94:243–254. [ideas](https://ideas.repec.org/a/eee/transa/v94y2016icp243-254.html) | Frota elétrica em grade calibrada em Austin; **tamanho da frota muito sensível ao tempo de recarga e à autonomia** | Se a frota for elétrica, M3.2 vira caminho crítico, e não item paralelo |

### 2.6 Simuladores e ambientes → M6.1 e decisão A4 da arquitetura

| Referência | Ideia central | Uso no projeto |
| --- | --- | --- |
| Engelhardt et al. (2022). *FleetPy: a modular open-source simulation tool for mobility on-demand services*. [arXiv 2207.14246](https://arxiv.org/abs/2207.14246) | Compara frameworks de frotas sob demanda e descreve módulos, entradas e saídas | Molde de modularidade e formato de cenário (M0.4) |
| Ruch, Hörl e Frazzoli (2018). *AMoDeus, a simulation-based testbed for autonomous mobility-on-demand systems*. ITSC. [doi](https://doi.org/10.1109/ITSC.2018.8569961) | Banco de testes sobre o MATSim para algoritmos de controle de frota | Referência de benchmark de políticas |
| *OpenHail: an event-driven Gymnasium environment for electric ride-hailing fleet control* (2026). [arXiv 2609.30628](https://arxiv.org/abs/2609.30628) | Gymnasium **orientado a eventos** para atribuição, reposicionamento e recarga; a política pode decidir por evento, periodicamente ou pedir seu próximo instante de decisão; ~38–78 s por dia simulado com 2.000 veículos | Resolve a tensão eventos × passos melhor do que a época fixa proposta na arquitetura. Avaliar reuso antes de construir M6.1. Risco: preprint recente e repositório com pouca adoção |

### 2.7 RL para frota → M2.2, M6

| Referência | Ideia central | Uso no projeto |
| --- | --- | --- |
| Qin, Zhu e Ye (2022). *Reinforcement learning for ridesharing: an extended survey*. TR Part C 144. [arXiv](https://arxiv.org/abs/2105.01099) | Revisão de RL em matching, reposicionamento, pooling, roteamento e preço; desafios abertos em coordenação e otimização conjunta | Mapa do campo para M6 |
| Xu et al. (2018). *Large-scale order dispatch in on-demand ride-hailing platforms: a learning and planning approach*. KDD, 905–913 | Aprendizado estima o valor de estado; o despacho continua sendo um emparelhamento bipartido | Padrão industrial: **RL aprende valores, a otimização decide**. Encaixa no `batch` húngaro já existente |
| Gammelli et al. (2021). *Graph neural network reinforcement learning for autonomous mobility-on-demand systems*. [arXiv 2104.11434](https://arxiv.org/abs/2104.11434) | GNN sobre o grafo de zonas aprende a distribuição desejada; transfere entre cidades | Formulação de M6.2 em dois níveis: RL define o alvo, programa linear executa |
| Pilot e Siddig (2025). *Sequential decision-making for ride-hailing fleet control: a unifying perspective*. [arXiv 2512.21731](https://arxiv.org/abs/2512.21731) | Modelo unificado de decisão sequencial, **com frota de tamanho fixo**; pooling aumenta receita e reduz variabilidade | Confirma a lacuna: o controle é estudado com N dado, não com N como resposta |

### 2.8 Demanda sintética → M4.5

| Referência | Ideia central | Uso no projeto |
| --- | --- | --- |
| Hörl e Balac (2021). *Synthetic population and travel demand for Paris and Île-de-France based on open and publicly available data*. TR Part C 130:103291. [doi](https://doi.org/10.1016/j.trc.2021.103291) | Pipeline reprodutível só com dados abertos; alerta que **amostras da população** distorcem simulações | Método para M4.5 com censo e pesquisa origem-destino da cidade escolhida, se existir. O alerta sobre amostras afeta diretamente N\*: frota e demanda precisam ser escaladas juntas |

### 2.9 Metodologia de simulação → M0.1, M0.5, M5.3

| Referência | Ideia central | Uso no projeto |
| --- | --- | --- |
| Welch (1983), método gráfico de aquecimento; Law, *Simulation Modeling and Analysis* (livro). Resumo em [Rossetti](https://rossetti.github.io/RossettiArenaBook/statistical-analysis-techniques-for-warmup-detection.html) | Média móvel entre réplicas para ver onde o transiente acaba | M0.1, para inspeção visual |
| MSER-5 ([WSC 2004](https://www.informs-sim.org/wsc04papers/080.pdf) e outros) | Corte de aquecimento automatizável | M0.1 dentro da carteira de cenários, onde não há inspeção manual |
| Ankenman, Nelson e Staum (2010). *Stochastic kriging for simulation metamodeling*. Operations Research 58(2):371–382. [doi](https://doi.org/10.1287/opre.1090.0754) | Kriging que separa o ruído da simulação da incerteza da superfície | Escolha natural para M5.3: o ruído de N\* varia entre cenários |

### 2.10 Energia e declividade → M3.2, M4.2

| Referência | Ideia central | Uso no projeto |
| --- | --- | --- |
| Fiori, Ahn e Rakha (2016). Modelo de consumo de veículo elétrico baseado em potência. Applied Energy 168:257–268. [ideas](https://ideas.repec.org/a/eee/appene/v168y2016icp257-268.html) | Consumo a partir de velocidade, aceleração e declividade; erro médio de 5,9% | Modelo de `energy_kwh` por trecho |
| Wood et al. (2014), NREL. [pdf](https://www.nrel.gov/docs/fy14osti/61108.pdf) | Declividade responde por ~1–3% do consumo em veículos leves, na média | **Alerta:** a altitude pode pesar pouco na média da cidade. Medir a sensibilidade antes de investir em M4.2 |

## 3. Lacunas onde o projeto contribui

1. **Frota como resposta, condicionada à política.** O RL quase sempre fixa N; o dimensionamento analítico
   quase sempre fixa a política (geralmente simples). Ninguém aqui cruza os dois com uma carteira de cenários.
2. **Frota robusta entre cenários.** Os estudos reportam N para um cenário de referência, com análise de
   sensibilidade pontual. Escolher N pelo cumprimento da meta numa fração de cenários (M5.4) é pouco explorado.
3. **Contexto local.** Quase tudo usa NYC, Austin, Singapura ou Paris. Uma cidade pequena, com relevo e
   demanda sintética de dados abertos é terreno pouco coberto, mas exige validação cuidadosa (Spieser 2014).

## 4. O que a revisão muda na arquitetura (entrada para a crítica)

| # | Mudança proposta | Base | Efeito |
| --- | --- | --- | --- |
| R1 | Novo `AnalyticSizer`: faixa inicial de N\* por limites de filas fechadas e escala λ^(2/3) | Benjaafar 2022, Besbes 2022 | Bisseção começa numa faixa estreita; menos rodadas |
| R2 | Novo `OfflineBound`: frota mínima com demanda conhecida | Vazifeh 2018 | Referência inferior; mede o ganho possível de políticas melhores |
| R3 | M0.2 verifica dois casos: Erlang C sem espaço **e** a escala espacial λ^(2/3) | Besbes 2022 | Verificação que de fato exercita o tempo de busca |
| R4 | Rebalanceamento padrão por programa linear (modelo fluido) | Pavone 2012 | Baseline forte para M2.2 e M6 |
| R5 | Momento da decisão como parte do contrato da política: por evento, periódico ou autoagendado | OpenHail 2026 | Substitui a época fixa da seção 5 da arquitetura; mesmo motor para heurística e RL |
| R6 | RL em dois níveis: aprende valor ou alvo, e a otimização executa | Xu 2018, Gammelli 2021 | Reusa o `batch` húngaro; RL mais estável |
| R7 | Metamodelo por kriging estocástico | Ankenman 2010 | Trata o ruído heterogêneo entre cenários |
| R8 | Aquecimento automatizado (MSER-5) na carteira | MSER-5 | Remove inspeção manual em M5 |
| R9 | Escalar frota e demanda juntas ao usar amostras da população | Hörl e Balac 2021 | Evita N\* distorcido por amostragem |
| R10 | Se a frota for elétrica, M3.2 entra no caminho crítico; altitude (M4.2) só após teste de sensibilidade | Chen 2016, NREL 2014 | Reordena prioridades de M3 e M4 |

## 5. Para ler a seguir (não verificado em detalhe)

- Pesquisas origem-destino e dados censitários da cidade-alvo, para M4.5.
- Trabalhos recentes de frota elétrica com recarga, que citam Besbes 2022 e mostram escala de carregadores
  em λ^(2/3).
- [RideGym](https://arxiv.org/abs/2607.10173) e a [revisão de RL para mobilidade sob demanda](https://arxiv.org/abs/2501.02569),
  surgidos nas buscas, ainda não avaliados.
