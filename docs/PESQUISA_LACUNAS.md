# Pesquisa no GitHub: o que existe para fechar as lacunas

> Feita em 25/11/2026 pela API de busca do GitHub, com os READMEs dos candidatos lidos. Parte das lacunas de
> [ALINHAMENTO.md](ALINHAMENTO.md): ML treinado (tema 2), validação com dados reais (tema 4), RL (tema 5) e
> condições urbanas (tema 1). Estrelas e datas são as do dia da busca.

## 1. Mapa

```mermaid
flowchart LR
    subgraph F1["F1 · Validação com dado real"]
        T["toddwschneider/nyc-taxi-data<br/>esquema das viagens Uber/Lyft da TLC"]
        O["L-Strobel/omosim<br/>demanda sintética a partir do OSM"]
    end
    subgraph F2["F2 · Dados sintéticos e ML"]
        L["LibCity<br/>previsão de demanda sob demanda"]
        S["SMTorg/smt<br/>metamodelo (kriging)"]
    end
    subgraph F3["F3 · RL e multiagente"]
        G["gnn-rl-for-amod<br/>RL em dois níveis"]
        H["openhail<br/>Gymnasium por eventos, PPO"]
        K["TaxiSimulatorOnGraph<br/>MARL + GNN em rede OSMnx"]
        R["sumo-rl<br/>Gymnasium + PettingZoo"]
    end
    subgraph F4["F4 · Condições urbanas"]
        U["UXsim<br/>congestionamento mesoscópico"]
    end
    T --> US["UrbanSimulation"]
    O -.-> US
    L --> US
    S --> US
    G --> US
    H -.-> US
    K -.-> US
    R -.-> US
    U --> US
```

Linha cheia: **usar** (biblioteca, dado ou esquema). Tracejada: **inspirar** (copiar a ideia, não o código).

## 2. Por lacuna

### F1 · Validação com dados reais (tema 4)

| Repositório | O que oferece (lido no README e no código) | Como serve ao projeto | Licença · manutenção | Uso |
| --- | --- | --- | --- | --- |
| [toddwschneider/nyc-taxi-data](https://github.com/toddwschneider/nyc-taxi-data) ★2.084 | Scripts para carregar 3 bilhões de viagens de táxi e de Uber/Lyft da TLC. O esquema das viagens FHVHV tem **`request_datetime`, `on_scene_datetime`, `pickup_datetime`**, `trip_time`, `trip_miles` e a zona de origem e destino (conferido em `clickhouse/setup_files/load_fhvhv_trips.sql`) | **On_scene − request = a espera real** por zona e hora, a mesma grandeza do nosso p90. `trip_miles / trip_time` dá a velocidade real por hora, que calibra o `speed_factor` (A4). A demanda por zona e hora sai das contagens | MIT · atualizado em 09/2026 | **Usar o esquema; ler o Parquet público direto** (pandas/pyarrow), sem montar o ClickHouse |
| [L-Strobel/omosim](https://github.com/L-Strobel/omosim) ★26 | Gera demanda sintética (diários de atividade) para qualquer lugar a partir do OSM | Uma demanda plausível para cidades **sem dado** (Cachoeirinha) no lugar do gaussiano | MIT · ativo (11/2026) · Kotlin; calibrado na Alemanha | **Inspirar**; usar só se a F1 mostrar que o gaussiano erra muito |

Sinal de que Manhattan é a escolha certa: o OSPO (NeurIPS 2026, abaixo) e o gnn-rl-for-amod usam Manhattan com dado da
TLC como banco de testes. Validar ali deixa o resultado comparável com a literatura.

### F2 · Dados sintéticos e ML (tema 2)

| Repositório | O que oferece | Como serve ao projeto | Licença · manutenção | Uso |
| --- | --- | --- | --- | --- |
| [LibCity/Bigscity-LibCity](https://github.com/LibCity/Bigscity-LibCity) ★1.175 | Biblioteca PyTorch de previsão em tráfego, com a tarefa **"On-Demand Service Prediction"**, dezenas de modelos e um formato de arquivo padrão | Exportar o EventLog no formato do LibCity e treinar os modelos prontos (STGCN, GRU...) sobre o dado sintético, conferindo no dado real da F1. Dá linhas de base reconhecidas sem escrever modelos | Apache-2.0 · último push 12/2024 (parado há um ano) | **Usar como banco de modelos**, depois de uma linha de base leve (gradient boosting) |
| [XDZhelheim/STAEformer](https://github.com/XDZhelheim/STAEformer) ★249 | Transformer espaço-temporal no estado da arte em benchmarks de tráfego (CIKM 2023) | Candidato a modelo forte de previsão | **sem licença** | **Inspirar** (sem licença, não dá para copiar o código) |
| [SMTorg/smt](https://github.com/SMTorg/smt) ★928 | Toolbox de metamodelos: kriging, processos gaussianos, amostragem (hipercubo latino) | O **metamodelo de N\*** (M5.3): N\* = f(demanda, área, velocidade, comportamento) sem simular. O hipercubo latino monta a carteira (M5.1) | BSD-3 · ativo (11/2026) | **Usar.** Conferir se o tratamento de ruído atende ao kriging estocástico (Ankenman 2010) |

### F3 · Reinforcement learning e multiagente (tema 5)

| Repositório | O que oferece | Como serve ao projeto | Licença · manutenção | Uso |
| --- | --- | --- | --- | --- |
| [DanieleGammelli/gnn-rl-for-amod](https://github.com/DanieleGammelli/gnn-rl-for-amod) ★84 | A2C com rede neural de grafo: **o RL dá a distribuição desejada por zona e um programa linear executa o rebalanceamento**; experimentos em NYC | É exatamente o desenho em dois níveis da M6.2, e o nosso problema de transporte (plataforma v2) já é o segundo nível. Troca o CPLEX pelo scipy | MIT · parado desde 2021 | **Usar a formulação** (reescrever sobre a mediadora) |
| [tommaso-schettini/openhail](https://github.com/tommaso-schettini/openhail) ★1 | Ambiente Gymnasium **por eventos** para atribuição, reposicionamento e recarga de frota elétrica; PPO treinado; épocas de decisão configuráveis | O modelo de interface mais parecido com o nosso motor (eventos, não passos fixos). Também é referência de bateria e fila de recarga para a F4 | MIT · 09/2026 · preprint recente, pouca adoção (já citado na LITERATURA) | **Inspirar** a interface de decisão e a recarga |
| [juhyeonkim95/TaxiSimulatorOnGraph](https://github.com/juhyeonkim95/TaxiSimulatorOnGraph) ★39 | RL multiagente com rede neural de grafo **sobre a rede viária do OSMnx** (ITSC 2021); grade 10 × 10 e cidade real | Mostra RL direto na rede real, como as nossas versões de Cachoeirinha e Westminster | MIT · parado desde 2022 (Python 3.7, DGL antigo) | **Inspirar** (dependências velhas demais para reusar) |
| [LucasAlegre/sumo-rl](https://github.com/LucasAlegre/sumo-rl) ★1.103 | O mesmo ambiente como `gymnasium.Env` (um agente) ou PettingZoo (vários agentes), compatível com stable-baselines3 e RLlib | **O padrão de API a copiar**: a mediadora vira um ambiente Gymnasium para a plataforma e um PettingZoo para os motoristas (degraus D3 e D4 do multiagente) | MIT · ativo (03/2026) | **Inspirar a API** |
| [mingyxu/MAMR](https://github.com/mingyxu/MAMR) ★25 · [RS2002/OSPO](https://github.com/RS2002/OSPO) ★10 | RL multiagente que une despacho e reposicionamento (dados da DiDi); MARL de um passo para despacho (NeurIPS 2026, Manhattan + OSRM) | Referências para quando os motoristas aprenderem (D4) | **sem licença** | **Inspirar** |

### F4 · Condições urbanas (tema 1)

| Repositório | O que oferece | Como serve ao projeto | Licença · manutenção | Uso |
| --- | --- | --- | --- | --- |
| [toruseo/UXsim](https://github.com/toruseo/UXsim) ★262 | Simulador de tráfego macroscópico/mesoscópico em Python puro; 60 mil veículos numa cidade em 30 s | Gerar o **congestionamento por hora do dia** em cada rua das nossas versões do OSM, e virar uma tabela de velocidades por hora que o motor lê. Os carros da frota continuam no nosso motor | MIT · ativo (11/2026) | **Usar** (já previsto no extra `traffic`) |

## 3. O que muda no plano

1. **F1 fica mais barata do que parecia:** o dado da TLC já traz a espera real (pedido → carro no local), e o
   esquema está mapeado. Basta ler o Parquet público e agregar por zona e hora.
2. **F2 tem um caminho de duas velocidades:** primeiro gradient boosting (scikit-learn, já no extra `meta`) como
   linha de base; depois os modelos do LibCity sobre o mesmo dataset exportado. O metamodelo de N\* usa o SMT.
3. **F3 já tem a arquitetura escolhida pela literatura:** RL dá o alvo por zona, o problema de transporte executa
   (Gammelli 2021). A API segue o sumo-rl (Gymnasium para a plataforma, PettingZoo para os motoristas), e a
   interface por eventos segue o OpenHail.
4. **F4 usa o UXsim para gerar velocidades por hora**, em vez de escrever um modelo de tráfego.
5. **Sem licença = só ideia.** STAEformer, MAMR e OSPO não têm licença; nada do código deles entra no repositório.

## 4. O que não serviu

- Os simuladores de frota grandes (FleetPy, AMoDeus) já tinham sido avaliados ([PLANO.md](PLANO.md) §10.1): uma
  semente por cenário, sem IC; a vantagem do projeto continua sendo o protocolo de comparação.
- Muitos repositórios "ride-hailing RL" achados são projetos de curso com 0 a 2 estrelas e grade de brinquedo.
  Ficaram de fora.
- Para sumarização de demanda nos EUA, o [fivethirtyeight/uber-tlc-foil-response](https://github.com/fivethirtyeight/uber-tlc-foil-response)
  (★738) tem embarques de Uber de 2014–2015, mas sem hora do pedido nem do carro no local. O FHVHV atual é melhor.
