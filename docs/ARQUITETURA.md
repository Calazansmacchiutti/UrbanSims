# Arquitetura (v2, revisada pela literatura)

> v1 → v2: incorpora as mudanças R1–R10 de [LITERATURA.md](LITERATURA.md), seção 4.
> Entregáveis e critérios de aceite: [ENTREGAVEIS.md](ENTREGAVEIS.md).
> Nada daqui está implementado além do protótipo descrito em "Estado atual" no ENTREGAVEIS.

## 1. Pergunta que a arquitetura serve

Para um cenário de demanda, qual é a **menor frota** (tamanho, composição, turnos e recarga) que cumpre a
meta de serviço ao menor custo, e quanto essa resposta muda quando o cenário muda?

Princípios que a literatura reforçou:

- **N\* é uma resposta condicionada à política.** O RL costuma fixar N e o dimensionamento analítico costuma
  fixar a política; aqui as duas coisas variam juntas.
- **Simular é a etapa cara; a teoria barata vem antes e depois.** Limites analíticos definem a faixa de busca,
  e um limite offline mede quanto ainda dá para ganhar.
- **Toda estimativa tem um invariante que a verifica.** Se ele falhar, a rodada é descartada.

## 1b. Perfis de serviço: uma plataforma, três tipos de cliente

Decisão D1 ([DECISOES.md](DECISOES.md)): a plataforma atende locadoras, plataformas de ride-hailing e
transporte sob demanda. Cada um é um `ServiceProfile` (configuração), e todos passam pelo mesmo motor e pelo
mesmo FleetSizer. O perfil define a meta, o veículo, a oferta, o custo e em que unidade N\* é reportado.

```mermaid
flowchart LR
    subgraph CLI["Clientes"]
        K1["Locadora de frota"]
        K2["Plataforma de ride-hailing"]
        K3["Prefeitura ou operadora<br/>de transporte sob demanda"]
    end

    subgraph PERF["ServiceProfile (configuração)"]
        F1["locadora<br/>meta ride-hailing + utilização<br/>carro · elétrico no caminho crítico"]
        F2["ride_hailing<br/>p90 ≤ 7 min · abandono ≤ 5%<br/>carro · turnos voluntários"]
        F3["transporte_sob_demanda<br/>p90 ≤ 15 min · abandono ≤ 10%<br/>van · pooling obrigatório"]
    end

    subgraph MOD["Módulos que cada perfil exige"]
        M1["SupplyModel + recarga [M3.2]"]
        M2["Turnos [M3.1]"]
        M3["Rebalanceamento LP [M2.2]"]
        M4["Pooling e pontos virtuais [M2.4]"]
        M5["CostModel por perfil [M1.4]"]
    end

    CORE["Mesmo motor + mesmo FleetSizer<br/>pico como regime próprio (D4)"]

    subgraph OUT["N* na unidade do cliente"]
        O1["Carros a comprar<br/>e carregadores"]
        O2["Motoristas ativos por hora<br/>e posicionamento"]
        O3["Veículos-hora contratados<br/>por zona e horário"]
    end

    K1 --> F1
    K2 --> F2
    K3 --> F3
    F1 --> M1 & M5
    F2 --> M2 & M3 & M5
    F3 --> M2 & M4 & M5
    M1 & M2 & M3 & M4 & M5 --> CORE
    CORE --> O1 & O2 & O3
```

O quarto tipo de cliente (fornecedores de software de planejamento) é o papel da própria plataforma, e não um
perfil. Ele traz três requisitos: qualquer cidade pelo OSM, comparação de cenários lado a lado e relatório
pronto para quem planeja.

## 2. Visão geral

```mermaid
flowchart LR
    subgraph DADOS["1 · Dados e premissas"]
        D1["OpenStreetMap<br/>rede viária"]
        D3["Censo e pesquisa OD<br/>demanda"]
        D4["Frota e custos"]
        D5["Meta de serviço"]
    end

    subgraph MUNDO["2 · Geradores do mundo"]
        G1["Network<br/>grade ou rede real versionada (OSM)"]
        G2["DemandModel<br/>cidade inteira, sem amostra (R9)"]
        G3["SupplyModel<br/>tipos, turnos, recarga"]
        G6["EnergyModel<br/>plano → declividade, só se pesar (R10)"]
        G4["CostModel"]
    end

    subgraph MOTOR["3 · Motor SimPy"]
        S0["DecisionScheduler<br/>evento, periódico, autoagendado (R5)"]
        S1["Pedidos"]
        S3["Veículos"]
        S4["Carregadores"]
        S5["EventLog"]
    end

    subgraph POL["4 · PolicyBundle"]
        P1["Despacho<br/>mais próximo, húngaro"]
        P2["Rebalanceamento<br/>programa linear (R4)"]
        P3["Recarga"]
        P4["RL de dois níveis<br/>aprende alvo, LP executa (R6)"]
    end

    subgraph SIZ["5 · Dimensionamento"]
        Z1["AnalyticSizer<br/>faixa inicial de N (R1)"]
        Z2["FleetSizer<br/>bisseção com sementes comuns"]
        Z3["OfflineBound<br/>frota mínima com futuro conhecido (R2)"]
        Z4["Runner<br/>MSER-5, réplicas, IC (R8)"]
    end

    subgraph CART["6 · Carteira"]
        C1["Portfolio<br/>hipercubo latino"]
        C2["Kriging estocástico<br/>N* = f(cenário) (R7)"]
        C3["Frota robusta"]
    end

    VER["Suíte de verificação<br/>V1–V5 (R3)"]
    REL["Relatório de dimensionamento"]

    D1 --> G1
    D3 --> G2
    D4 --> G3 & G4
    D5 --> Z2
    G1 --> G6
    G1 & G2 & G3 & G6 --> MOTOR
    S0 --> P1 & P2 & P3 & P4
    P1 & P2 & P3 --> S3
    P4 -. define alvo .-> P2
    S1 & S3 & S4 --> S5
    S5 --> Z4
    G4 --> Z4
    Z1 --> Z2
    Z4 --> Z2
    Z3 -. compara .-> Z2
    Z2 --> C1 --> C2 --> C3 --> REL
    VER -. portão .-> Z4
    VER -. invariantes .-> Z2
```

## 3. Núcleo: o pipeline de dimensionamento

Esta é a parte que a literatura mais mudou. Na v1 havia só uma bisseção às cegas em N.

```mermaid
flowchart TD
    A["Scenario + PolicyBundle + meta de serviço"] --> B["AnalyticSizer<br/>limites de filas fechadas (Benjaafar 2022)<br/>+ escala λ^2/3 (Besbes 2022)"]
    B --> C["Faixa inicial [N_lo, N_hi]"]
    C --> D["Simular N_lo e N_hi<br/>mesmas sementes"]
    D --> E{"Meta falha em N_lo<br/>e passa em N_hi?"}
    E -- não --> F["Alargar a faixa<br/>(registrar: limite analítico errou)"]
    F --> D
    E -- sim --> G["Bisseção<br/>réplicas até o IC fechar"]
    G --> H["N* da política, com IC"]
    A --> I["OfflineBound<br/>cobertura mínima de caminhos<br/>(Vazifeh 2018)"]
    I --> J["N_offline"]
    H & J --> K{"N_offline ≤ N*?"}
    K -- não --> L["Erro: rodada inválida<br/>(bug no motor ou no limite)"]
    K -- sim --> M["Saída: N*, IC, N_offline,<br/>lacuna = N* − N_offline,<br/>custo em N*"]
```

### Como cada peça funciona

| Peça | Implementação proposta | Cuidado crítico |
| --- | --- | --- |
| **AnalyticSizer** | Duas estimativas: (a) limites em forma fechada de Benjaafar et al. para redes de filas fechadas; (b) carga oferecida + c·λ^(2/3), com c ajustado nas primeiras rodadas | O modelo de Benjaafar é de compartilhamento **por estações** (o cliente vai até o carro), não de ride-hailing com busca. Serve só como chute de faixa, nunca como resposta. Por isso existe o passo "alargar a faixa" |
| **FleetSizer** | Bisseção em N inteiro; mesmas sementes em todo N; réplicas adaptativas até a meia-largura do IC do KPI-meta ficar abaixo da tolerância | O ruído pode quebrar a monotonicidade perto de N\*: checar N\*−1 e N\*+1 com mais réplicas |
| **OfflineBound** | Grafo com viagens como nós e aresta i→j quando o mesmo carro consegue fazer j depois de i dentro da tolerância de espera. Frota mínima = nº de viagens − emparelhamento máximo (`scipy.sparse.csgraph.maximum_bipartite_matching`) | Ignora recarga e turnos; é um piso de despacho, não de operação completa. Em cidade pequena o grafo cabe na memória; em escala grande, aplicar janela de tempo nas arestas |
| **Runner** | Aquecimento cortado por MSER-5 em cada réplica; KPIs medidos só depois do corte; IC t-Student entre réplicas | MSER-5 assume série estacionária. Com perfil de pico, medir a janela do pico como "regime" separado em vez de procurar estado estacionário |

## 4. Momento da decisão (R5) e RL de dois níveis (R6)

Na v1, a ponte para o RL era uma época fixa de dt minutos. A literatura (OpenHail 2026) mostra uma forma
melhor: o próprio contrato da política declara **quando** ela quer decidir.

```mermaid
flowchart LR
    subgraph SCHED["DecisionScheduler (no motor)"]
        E1["Evento<br/>pedido chega, carro fica livre"]
        E2["Periódico<br/>a cada dt"]
        E3["Autoagendado<br/>a política devolve o próximo instante"]
    end
    E1 --> DISP["Despacho<br/>mais próximo: por evento<br/>húngaro: periódico"]
    E2 --> REB["Rebalanceamento LP"]
    E3 --> RL["Agente RL"]
    RL -- "distribuição-alvo por zona" --> REB
    REB -- "movimentos" --> V["Veículos"]
    DISP -- "pares carro-pedido" --> V
    V --> LOG["EventLog → recompensa<br/>da janela desde a última decisão"]
    LOG --> RL
```

- O **ambiente Gymnasium** é só um adaptador sobre o DecisionScheduler: `step()` devolve o controle quando
  chega o próximo instante de decisão do agente. Como o intervalo varia, a recompensa é descontada pelo tempo
  decorrido (formulação semi-Markov).
- **Dois níveis:** o agente não move carros um a um. Ele define a distribuição desejada por zona (Gammelli
  2021) e o programa linear de rebalanceamento executa (Pavone 2012). No despacho, a versão futura é o
  agente estimar o valor de cada zona e o húngaro já existente usar esse valor no custo (Xu 2018).
- **Decisão sobre o OpenHail:** adotar a ideia de agendamento, mas **não depender do pacote**. É um preprint
  recente com pouca adoção, e a nossa necessidade central (variar N) não é o foco dele. Ele fica como
  benchmark de comparação em M6.

## 5. Verificação (R3): a suíte que forma o portão do M0

| # | Caso | Esperado | Pega qual erro |
| --- | --- | --- | --- |
| V1 | Sem espaço: busca instantânea, viagens exponenciais | Espera = Erlang C (M/M/c) dentro do IC | Fila e processos do motor |
| V2 | Com espaço, atribuições feitas na chegada do pedido | Distância de busca ∝ (veículos livres)^−1/2: inclinação log-log em [−0,65; −0,35] (medida: −0,43) | Tempo de busca e geometria da rede |
| V3 | Qualquer rodada | Lei de Little no EventLog: L = λ·W em cada estado | Contabilidade de tempo (o bug atual do `busy_min`) |
| V4 | Qualquer dimensionamento | Reencadear as viagens realizadas (instantes reais de embarque) usa ≤ N veículos | Contabilidade do motor e o cálculo do limite offline |
| V5 | Política trocada, mesma semente | Demanda e frota inicial idênticas | Quebra dos números aleatórios comuns |
| V6 | Motoristas agentes em duas zonas com λ 3:1 (E13) | Mercado estático: 30:10 com 40 motoristas que veem a oferta; simulação: carros livres na razão 3 ± 35% | Erro na zona mediadora, na observação ou na escolha logit |

V2 foi reformulada na E9. A versão original (inclinação de log(N\* − carga) × log(λ) perto de 2/3) vale
quando a frota é escolhida pelo **custo**, que troca tempo de busca por veículos (Besbes 2022). Com uma meta
**fixa** de espera, a busca fica presa no limite da meta e, pela análise (não medida ainda), o excesso tende a crescer quase linearmente com λ; o
teste poderia falhar sem haver erro no motor. A V2 atual testa a lei geométrica que gera o 2/3: a distância até o
livre mais próximo cai com a raiz do número de livres.

V4 também mudou de forma: o piso de Vazifeh com atraso igual à meta p90 não é um limite garantido para N\*
(a meta tolera desistências e 10% de esperas acima dela), então ele é **reportado**. A V4 reencadeia as
viagens que o simulador fez nos instantes reais; a solução do próprio simulador é viável nesse grafo, então
o resultado nunca pode passar da frota.

## 6. Pacote-alvo

`*` = ainda não existe. `(R#)` = mudança vinda da literatura.

```
src/urbansim/
├── core/
│   ├── engine.py            processos SimPy                              (hoje: simulation.py)
│   ├── scheduler.py*        DecisionScheduler: evento, periódico, autoagendado (R5)
│   ├── entities.py          Request, Vehicle, Charger*
│   └── eventlog.py*         fonte única dos KPIs
├── world/
│   ├── network/             grid.py, road.py (rede real, E30), store.py (versões do OSM, E29)
│   ├── demand.py            sem amostragem da população (R9)
│   ├── supply.py*           tipos, turnos, disponibilidade
│   └── energy.py*           FlatEnergy; GradeEnergy (Fiori 2016) só após teste (R10)
├── policies/
│   ├── base.py*             PolicyBundle + DecisionTiming
│   ├── dispatch/            nearest, batch                               (hoje: dispatch/)
│   ├── rebalancing/*        none, lp (R4)
│   └── charging/*           threshold
├── sizing/*
│   ├── analytic.py          AnalyticSizer (R1)
│   ├── offline_bound.py     OfflineBound (R2)
│   └── bisection.py         FleetSizer
├── experiments/
│   ├── scenario.py*         Scenario em YAML, validado por pydantic (D6)
│   ├── runner.py*           MSER-5, réplicas adaptativas, IC (R8)      (hoje: experiments.py)
│   ├── portfolio.py*        hipercubo latino, execução paralela
│   └── metamodel.py*        kriging estocástico (R7)
├── verification/*           V1–V6 (R3)
├── economics/cost.py*
├── rl/*                     gym_env.py sobre o scheduler, two_level.py (R6)
└── analysis/report.py*
```

## 7. Contratos principais

Contratos de desenho, ainda não implementados.

```python
class DecisionTiming(Enum):
    ON_EVENT = "on_event"          # pedido chega, veículo fica livre
    PERIODIC = "periodic"          # a cada interval minutos
    SELF_SCHEDULED = "self"        # a política devolve o próximo instante

class Policy(Protocol):
    timing: DecisionTiming
    interval: float | None
    def decide(self, now: float, state: SystemState) -> tuple[list[Action], float | None]:
        """Ações e, se SELF_SCHEDULED, o próximo instante de decisão."""

@dataclass
class PolicyBundle:                # N* é sempre reportado junto com o bundle
    dispatch: Policy
    rebalancing: Policy
    charging: Policy | None

class EnergyModel(Protocol):
    def energy_kwh(self, a: Node, b: Node, vehicle_type: str) -> float: ...

class AnalyticSizer:
    def bracket(self, scenario: Scenario, sla: SLA) -> tuple[int, int]: ...

class OfflineBound:
    def min_fleet(self, requests: list[Request], network: Network, max_wait: float) -> int: ...

class FleetSizer:
    def min_fleet(self, scenario: Scenario, bundle: PolicyBundle, sla: SLA) -> SizingResult:
        """N*, IC, N_offline, lacuna, custo; levanta erro se N_offline > N*."""

class Metamodel:                   # GP com ruído por ponto = variância de N* (kriging estocástico)
    def fit(self, X: Scenarios, n_star: Array, var: Array) -> None: ...
    def predict(self, X) -> tuple[Array, Array]: ...
```

Para o kriging estocástico não é preciso uma biblioteca nova: `GaussianProcessRegressor` do scikit-learn com
`alpha` = variância de N\* em cada ponto reproduz a ideia central de Ankenman et al. (2010), que é separar o
ruído da simulação da incerteza do metamodelo.

### EventLog: fonte única dos KPIs

| Campo | Exemplo |
| --- | --- |
| `t` | 63.4 (min) |
| `event` | `request_created`, `assigned`, `pickup`, `dropoff`, `abandoned`, `reposition_start`, `charge_start`, `decision` |
| `request_id`, `vehicle_id` | 812, 17 |
| `node`, `zone` | nó da rede, célula H3 |
| `soc` | estado de carga |
| `scenario_id`, `replica`, `policy_bundle`, `n_vehicles` | chaves para agregar experimentos |

## 8. O que a revisão **não** adota, e por quê

| Ideia | Decisão | Motivo |
| --- | --- | --- |
| Usar MATSim ou AMoDeus como motor | Não | Java e infraestrutura pesada; o projeto precisa rodar milhares de variações de N em Python |
| Depender do OpenHail | Não; só como benchmark | Preprint recente, pouca adoção; foco em controle com N fixo |
| Pooling com atribuição completa (Alonso-Mora 2017) logo de início | Adiar | Caro; começar por inserção gulosa e usar o grafo de compartilhamento de Santi 2014 para estimar se vale a pena |
| Altitude e declividade em M4 por padrão | Condicional | NREL estima 1–3% do consumo na média; só entra se mudar N\* além do IC num teste de sensibilidade |
| Amostrar a população (10%, 25%) para acelerar | Não, em cidade pequena | Frota não escala linearmente com a demanda (economia de escala da regra 2/3); amostrar distorce N\* |

## 9. Decisões

Tomadas e em aberto: [DECISOES.md](DECISOES.md). Resumo: A1 (meta), A3 (elétrico) e A5 (pico) estão
resolvidas por D1–D5; A2 (cidade de validação), A4 (tempo de viagem na rede real) e A6 (paralelismo) seguem
abertas.
