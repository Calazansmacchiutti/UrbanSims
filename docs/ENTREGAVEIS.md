# Entregáveis

> Arquitetura e fluxograma dos elementos lógicos: [ARQUITETURA.md](ARQUITETURA.md).
> Visualização (replay do log): [VISUALIZACAO.md](VISUALIZACAO.md).

## Macro entregáveis e portões

```mermaid
flowchart TD
    M0["M0 Fundação e verificação<br/>aquecimento, log, réplicas com IC,<br/>cenários em arquivo, verificação analítica,<br/>replay na grade"]
    M1["M1 Dimensionamento base<br/>varredura de N, N* por bisseção,<br/>meta de serviço, camada de custo"]
    M2["M2 Operação que reduz N<br/>rebalanceamento, lote, pooling,<br/>paciência estocástica"]
    M3["M3 Oferta realista<br/>turnos, energia, recarga, mix"]
    M4["M4 Cidade real<br/>OSMnx, altitude, pico, H3,<br/>demanda calibrada, replay no mapa"]
    M5["M5 Carteira de cenários e metamodelo<br/>hipercubo latino, paralelo,<br/>N* = f(cenário), frota robusta"]
    M6["M6 RL e multiagente (opcional)"]
    M7["M7 Relatório de dimensionamento"]

    M0 -->|"portão: suíte V1–V5 passa"| M1
    M1 -->|"portão: curva monótona, N* com IC"| M2 & M3 & M4
    M2 & M3 & M4 -->|"portão: cada eixo validado isoladamente"| M5
    M5 -->|"portão: metamodelo validado fora da amostra"| M7
    M2 -.-> M6
    M5 -.-> M6
    M6 -.-> M7
```

M2, M3 e M4 correm em paralelo. Por perfil (DECISOES.md): `transporte_sob_demanda` exige M2.4
(pooling) e `locadora` exige M3.2 (recarga) antes de reportar N\*; `ride_hailing` roda já depois do M1. M6 só começa quando existem heurísticas (M2) e uma carteira de
cenários (M5) contra as quais comparar.

## Micro entregáveis

Cada linha tem um critério de aceite verificável. A coluna "Apoio" aponta repositórios já levantados na
revisão; "—" indica trabalho próprio.

| ID | Micro entregável | Critério de aceite | Apoio |
| --- | --- | --- | --- |
| M0.1 | Aquecimento por MSER-5; tempo contado por trecho até o horizonte | KPIs não mudam ao alongar o aquecimento; V3 (Lei de Little) passa | salabim (monitores); Welch, MSER-5 |
| M0.2 | Suíte de verificação V1–V5 (ARQUITETURA §5) | Erlang C sem espaço; lei de busca (distância ∝ livres^−1/2, base da escala λ^(2/3)); Little; N_offline ≤ N\*; sementes comuns | Besbes 2022 |
| M0.6 | DecisionScheduler: evento, periódico, autoagendado | `nearest` e `batch` atuais rodam sobre ele sem mudar resultado | OpenHail (ideia, não dependência) |
| M0.3 | EventLog por pedido e veículo, com a rota de cada trecho | Todos os KPIs recalculáveis só pelo log; cada trecho traz a sequência de nós (VISUALIZACAO §2) | FleetPy (saídas) |
| M0.4 | Cenário em arquivo | Mesmo arquivo e semente geram resultado idêntico | FleetPy (cenários) |
| M0.5 | Réplicas adaptativas com IC | Para quando a meia-largura do IC fica abaixo da tolerância | — |
| M0.7 | Visualizador de replay na grade (HTML + Canvas) | Reproduz uma réplica ou o par N\*−1 contra N\* com a mesma semente; KPIs do painel iguais aos do log | — |
| M1.1 | Varredura de N e curva serviço × frota | Curva monótona em 3 cenários de demanda | ridepy, amod-abm |
| M1.2 | Bisseção de N\* com sementes comuns | N\* com IC; repetível | — |
| M1.3 | Perfis de serviço (`ServiceProfile`): `locadora`, `ride_hailing`, `transporte_sob_demanda` | Cada perfil roda pelo mesmo FleetSizer e reporta N\* na própria unidade; metas conforme DECISOES.md | Via, Alonso-Mora 2017 |
| M1.4 | Camada de custo | Custo total por N; mínimo visível na curva | George e Xia 2011 |
| M1.5 | AnalyticSizer: faixa inicial de N\* | Faixa contém N\* na maioria dos cenários; quando falha, o alargamento é registrado | Benjaafar 2022, Besbes 2022 |
| M1.6 | OfflineBound: frota mínima com futuro conhecido | Igual ao resultado de força bruta em instâncias pequenas; sempre ≤ N\* | Vazifeh 2018 |
| M2.1 | Paciência estocástica | Abandono varia suavemente com a espera | — |
| M2.2 | Rebalanceamento por programa linear (modelo fluido) | Reduz N\* e km vazio frente a "sem rebalanceamento" | Pavone 2012; AMoDeus, FleetPy, gnn-rl-for-amod |
| M2.5 | Motorista como agente numa zona mediadora: decide para onde ir quando livre (PLANO §6, MULTIAGENTE.md) | `parado` reproduz o log atual; V6 (equilíbrio em duas zonas); N\* de `segue_demanda`, `segue_oportunidade` e da plataforma (M2.2), com o preço da anarquia | amod-abm, FleetPy |
| M2.3 | Limite de busca e janela de lote ajustável | Curva N\* × janela de lote | Ride-Hailing-Batching-Simulation |
| M2.4 | Compartilhamento: primeiro estimar o potencial (grafo de compartilhamento), depois inserção gulosa | N\* menor com desvio máximo respeitado | Santi 2014, Alonso-Mora 2017; FleetPy, Leot6/AMoD, ridepy |
| M3.1 | Turnos e disponibilidade | Frota nominal e frota ativa reportadas separadamente | — |
| M3.2 | Energia, autonomia e recarga (caminho crítico se a frota for elétrica) | Bateria nunca negativa; fila nos carregadores medida; sensibilidade de N\* ao tempo de recarga | Chen 2016; FleetPy, graph-rl-for-eamod, FleetSim, EV-Simulation |
| M3.3 | Tipos de veículo e mix | Custo por mix que cumpre a meta | FleetPy |
| M4.1 | Rede real com a interface da grade | Motor intocado; tempos plausíveis numa amostra | osmnx |
| M4.2 | Altitude e declividade (condicional) | Só entra se, num teste de sensibilidade, mudar N\* além do IC | Fiori 2016, NREL 2014; osmnx (elevação) |
| M4.3 | Velocidade por hora do dia | Pico mais lento que fora do pico | UXsim, SUMO |
| M4.4 | Zonas hexagonais | Demanda e rebalanceamento agregados por zona | h3-py |
| M4.5 | Demanda calibrada, população inteira (sem amostra) | Volumes por zona e hora próximos da fonte | Hörl e Balac 2021; ActivitySim (método) |
| M4.6 | Visualizador de replay no mapa real | Trilhas sobre o mapa OSM com atribuição ODbL; carrega só a janela de tempo pedida | deck.gl (TripsLayer), MapLibre |
| M5.1 | Gerador de carteira | Hipercubo latino nos eixos relevantes | scipy.stats.qmc |
| M5.2 | Execução paralela | Carteira roda em tempo aceitável | Ray |
| M5.3 | Metamodelo de N\* por kriging estocástico | Erro fora da amostra abaixo da tolerância | Ankenman 2010 |
| M5.4 | Frota robusta | Cumpre a meta na fração definida dos cenários | — |
| M6.1 | Ambiente Gymnasium sobre o DecisionScheduler (semi-Markov) | Passa o verificador de ambientes do Gymnasium | sumo-rl, RL4AMOD; OpenHail como benchmark |
| M6.2 | RL de dois níveis: agente define alvo por zona, LP executa | Reduz N\* ou km vazio frente ao LP puro, com IC que não cruza zero | Gammelli 2021, Xu 2018; stable-baselines3, gnn-rl-for-amod |
| M6.3 | Versão multiagente | Um agente por zona ou veículo na API PettingZoo | PettingZoo, MAMR, on-policy |
| M7.1 | Relatório de dimensionamento | Por cenário: N\*, IC, custo, sensibilidade, premissas e o replay N\*−1 contra N\* | — |

## Estado atual (24/11/2026)

Execução detalhada, etapa por etapa, em [PLANO.md](PLANO.md#5-execução-24112026).

| Entregável | Situação |
| --- | --- |
| M0.1 Aquecimento por MSER-5; tempo por trecho até o horizonte | Feito (E2, E4). Bug de `busy_min` corrigido |
| M0.2 Suíte V1–V5 | Feito: V1, V3, V5 (E6); V2 reformulada como lei de busca e V4 (E9) |
| M0.3 EventLog com rota por trecho | Feito (E2) |
| M0.4 Cenário em arquivo (YAML + pydantic) | Feito (E1) |
| M0.5 Réplicas adaptativas com IC | Feito (E5) |
| M0.6 DecisionScheduler | Feito (E3); hash do log idêntico antes e depois |
| M0.7 Replay na grade | Feito (E7) |
| M1.1 Varredura de N | Feito (E8) |
| M1.2 N\* por bisseção com IC | Feito (E9). Precisão aprovada de ±3 veículos (P2); ±1 não era atingível (PLANO §5) |
| M1.3 Perfis de serviço | Feito (E8). `transporte_sob_demanda` e `locadora` são recusados até M2.4 e M3.2 |
| M1.4 Camada de custo | Não começado |
| M1.5 AnalyticSizer | Feito em versão simplificada (carga oferecida); falhou no cenário base e o alargamento foi registrado |
| M1.6 OfflineBound | Feito (E9); igual à força bruta em instâncias pequenas |
| M2.2 Rebalanceamento | Feito (E15–E23): plataforma v2 ganha 2 a 4 carros da E15 em 3 de 4 desenhos (IC pareado, efeito mínimo 1%); coordenação contra o motorista com a mesma previsão inconclusiva, IC de 0 a +2,7% (PLANO §11) |
| M2.5 Motorista como agente | Feito (E11–E15): zona mediadora, `segue_demanda`, `segue_oportunidade`, V6, replay com ficha do agente; D2 (recusa) feito na E25 |
| M4.1 Rede real | Feito (E28–E31): interface de rede, versões do OSM por município com hash do conteúdo (`urbansim network`), Cachoeirinha, RS (versão `f0612278a808`), replay na rede real (PLANO §14–15) |
| Paciência fixa de 10 min | Substituir em M2.1 |
