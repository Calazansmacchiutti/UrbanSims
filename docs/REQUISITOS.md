# Requisitos

> Levantamento feito em 23/11/2026, antes de iniciar o M0. Itens marcados como "verificado" foram
> checados na máquina; os demais são requisitos de projeto.
> Relacionados: [DECISOES.md](DECISOES.md) · [ARQUITETURA.md](ARQUITETURA.md) · [ENTREGAVEIS.md](ENTREGAVEIS.md)

## Resumo

O ambiente comporta o projeto inteiro, e todas as dependências das fases futuras resolvem no Python
3.12/Windows. Para começar o M0 faltam **6 pendências pequenas**, das quais só duas dependem de você
(primeiro commit e aprovação das tolerâncias numéricas). Nenhum dado externo é necessário até o M4.

```mermaid
flowchart LR
    subgraph PRONTO["Pronto (verificado)"]
        R1["Python 3.12 + uv"]
        R2["SimPy, NumPy, SciPy, pytest"]
        R3["ruff instalado"]
        R4["14 núcleos, 31,5 GB RAM,<br/>60 GB livres"]
        R5["Acesso a PyPI e Overpass"]
        R6["Protótipo: 5 testes passam,<br/>0,03 s por rodada"]
    end

    subgraph PEND["Pendências antes do M0"]
        P1["P1 Primeiro commit do git<br/>(você aprova)"]
        P2["P2 Tolerâncias numéricas<br/>(você aprova)"]
        P3["P3 Config do ruff e do pytest"]
        P4["P4 Extras por fase no pyproject"]
        P5["P5 Cenários em YAML<br/>validados por pydantic"]
        P6["P6 Unidades fixadas"]
    end

    M0["Início do M0"]

    PRONTO --> M0
    P1 & P2 & P3 & P4 & P5 & P6 --> M0

    subgraph DEPOIS["Necessário só mais tarde"]
        L1["M4: extrato OSM da cidade,<br/>modelo de terreno, censo/OD"]
        L2["M5: scikit-learn, Ray (opcional)"]
        L3["M6: gymnasium, SB3 + torch,<br/>PettingZoo"]
        L4["Validação: dados de um serviço real"]
    end
    M0 -.-> DEPOIS
```

## 1. Ambiente (verificado)

| Item | Estado | Observação |
| --- | --- | --- |
| Python | 3.12.10 | `requires-python >= 3.11` no pyproject |
| Gerenciador | uv 0.11.3 | `uv.lock` presente |
| Dependências atuais | simpy 4.1.2, numpy 2.5.5, scipy 1.18.1, pytest 9.2.0 | Instaladas na `.venv` |
| Lint | ruff 0.16.2 | Instalado, **sem configuração no projeto** |
| git | 2.50, repositório iniciado | **Nenhum commit ainda**; 21 arquivos preparados |
| GitHub CLI | Ausente | Só necessário se houver repositório remoto |
| SUMO | Ausente do sistema | Resolve via pip (`eclipse-sumo`, `traci`); não precisa de instalação de sistema |
| Docker | 28.3.2 | Opcional (ex.: OSRM para tempos de viagem em M4) |
| Hardware | 14 núcleos, 31,5 GB RAM, 60 GB livres (88% do disco usado) | Suficiente; extratos OSM e modelo de terreno de cidade pequena têm poucas centenas de MB |
| Rede | PyPI e Overpass acessíveis | Overpass serve para baixar a rede viária no M4 |
| Desempenho atual | 0,03 s por rodada (grade 10×10, 50 veículos, 240 min, ~500 pedidos) | Base para as metas da seção 5 |

## 2. Dependências por fase

Todas resolvidas com `uv pip compile` para Python 3.12/Windows, sem instalar nada. Devem entrar como
**extras opcionais** no pyproject, para o núcleo continuar leve.

| Extra | Pacotes | Fase | Resolve? | Observação |
| --- | --- | --- | --- | --- |
| núcleo | simpy, numpy, scipy, pyyaml, pydantic | M0–M3 | simpy, numpy e scipy instalados; pyyaml e pydantic a adicionar no M0 | Cenários em YAML (`safe_load`) validados por esquema pydantic (D6) |
| `geo` | osmnx, h3 (+ geopandas, shapely, pyproj, networkx, pandas) | M4 | Sim, 17 pacotes | Rodas binárias para Windows; nada para compilar |
| `traffic` | uxsim; eclipse-sumo, traci | M4.3 | Sim | Escolher um dos dois (decisão A4) |
| `meta` | scikit-learn | M5.3 | Sim | Kriging estocástico via `GaussianProcessRegressor` |
| `parallel` | ray | M5.2 | Sim | Opcional; `multiprocessing` pode bastar (decisão A6) |
| `rl` | gymnasium, stable-baselines3, pettingzoo (+ torch) | M6 | Sim | O torch é grande; só instalar quando o M6 começar |
| `dev` | pytest, ruff | Todas | Sim | Já presentes |

## 3. Dados por fase

| Dado | Fase | Fonte | Licença ou cuidado | Status |
| --- | --- | --- | --- | --- |
| Demanda sintética | M0–M3 | Gerador próprio | — | Existe |
| Rede viária | M4.1 | OpenStreetMap via OSMnx/Overpass | ODbL: exige atribuição "© OpenStreetMap contributors" | Acesso verificado; cidade ainda não definida (A2) |
| Altitude | M4.2 (condicional) | Modelo de terreno aberto (SRTM ou Copernicus) | Verificar termos da fonte escolhida | Não levantado |
| Velocidade por hora | M4.3 | Dados abertos da prefeitura, ou simulação UXsim/SUMO | Varia por cidade | Não levantado |
| População e viagens | M4.5 | Censo (IBGE) e pesquisa origem-destino da cidade | Pesquisa OD pode não existir para cidade pequena | Não levantado |
| Serviço real para validação | Validação | Teu Bus (Cachoeirinha), SPTrans, estudo de São José dos Campos | Disponibilidade pública incerta | Não levantado |
| Google Maps | — | Não usar | Termos proíbem guardar dados para outro sistema | Decidido |

## 4. Requisitos funcionais

Escritos como "o sistema deve". O ID liga cada requisito ao micro entregável.

### M0 Fundação e verificação

| ID | Requisito |
| --- | --- |
| RF-0.1 | O sistema deve descartar o período de aquecimento de cada réplica, com corte por MSER-5 ou por janela fixa configurável. |
| RF-0.2 | O sistema deve contabilizar o tempo de cada veículo por estado (ocioso, buscando, ocupado, reposicionando, recarregando) **por trecho**, cortando no fim do horizonte. |
| RF-0.3 | O sistema deve gravar um EventLog com os campos da ARQUITETURA §7, e todo KPI deve ser calculável só a partir dele. |
| RF-0.4 | O sistema deve ler cenários de arquivo YAML com `yaml.safe_load` e validá-los por um esquema pydantic que rejeite campos desconhecidos e tipos errados (ex.: um horário `7:30` convertido em número pelo YAML 1.1); o mesmo arquivo com a mesma semente deve gerar um EventLog idêntico. |
| RF-0.5 | O sistema deve repetir réplicas até a meia-largura do IC de 95% do KPI-meta ficar abaixo da tolerância, ou até um máximo de réplicas configurável. |
| RF-0.6 | O DecisionScheduler deve acionar políticas por evento, periodicamente ou no instante que a própria política pedir. |
| RF-0.7 | As políticas `nearest` e `batch` devem rodar sobre o DecisionScheduler com o mesmo resultado de hoje, na mesma semente. |
| RF-0.8 | A suíte de verificação V1–V5 (ARQUITETURA §5) deve rodar com um único comando e falhar com mensagem clara. |

### M1 Dimensionamento base

| ID | Requisito |
| --- | --- |
| RF-1.1 | O sistema deve varrer N num intervalo e produzir a curva KPI × N com IC. |
| RF-1.2 | O FleetSizer deve encontrar o menor N que cumpre a meta do perfil, usando as mesmas sementes em todo N. |
| RF-1.3 | Quando a faixa inicial não contiver N\*, o FleetSizer deve alargá-la e registrar o erro do AnalyticSizer. |
| RF-1.4 | O sistema deve calcular o OfflineBound e falhar a rodada se N_offline > N\*. |
| RF-1.5 | Cada `ServiceProfile` deve definir meta, veículo, oferta, custo e a unidade em que N\* é reportado. |
| RF-1.6 | O CostModel deve calcular o custo total em N\* com a estrutura de custo do perfil. |

### M2 a M7 (resumo; detalhar ao iniciar cada fase)

| ID | Requisito |
| --- | --- |
| RF-2 | Rebalanceamento por programa linear; paciência estocástica; janela de lote ajustável; pooling com desvio máximo. |
| RF-3 | Turnos, energia, autonomia, carregadores com fila, mix de tipos de veículo. |
| RF-4 | Rede de qualquer cidade pelo OSM com a mesma interface da grade; zonas H3; demanda calibrada sem amostragem da população. |
| RF-5 | Carteira de cenários por hipercubo latino, execução paralela, kriging estocástico, frota robusta. |
| RF-6 | Ambiente Gymnasium semi-Markov sobre o DecisionScheduler; RL de dois níveis. |
| RF-7 | Relatório por cenário e perfil: N\*, IC, N_offline, custo, sensibilidade e premissas; comparação de cenários lado a lado. |

## 5. Requisitos não funcionais

| ID | Requisito | Valor proposto |
| --- | --- | --- |
| RNF-1 Unidades | Tempo em minutos, distância em km, energia em kWh, custo em R$ | Fixo |
| RNF-2 Reprodutibilidade | Toda aleatoriedade vem de `SeedSequence` derivada da semente do cenário; demanda e frota inicial não dependem da política | Fixo (já existe) |
| RNF-3 Desempenho por rodada | Uma réplica de dia inteiro de cidade pequena (~10 mil pedidos, ~300 veículos) | ≤ 30 s (*proposta*) |
| RNF-4 Desempenho do dimensionamento | N\* de um cenário e perfil, com réplicas, nos 14 núcleos | ≤ 10 min (*proposta*) |
| RNF-5 Desempenho da carteira | 200 cenários | ≤ 8 h, uma noite (*proposta*) |
| RNF-6 Qualidade | `ruff check` e `ruff format` sem erros; testes passam; tipagem nas interfaces públicas | Antes de cada commit |
| RNF-7 Testes | Cada requisito funcional tem pelo menos um teste; a suíte V1–V5 roda separada (`pytest -m verification`) | Fixo |
| RNF-8 Plataforma | Roda em Windows (ambiente atual) e Linux | Fixo |
| RNF-9 Documentação | Estruturas e fluxos explicados com Mermaid em `docs/`; `diagramas.html` regenerado a cada mudança | Fixo |
| RNF-10 Licenças | Atribuição do OSM no relatório; nada de dados do Google Maps | Fixo |
| RNF-11 Privacidade | Só dados sintéticos ou agregados; nenhum dado pessoal | Fixo |

## 6. Tolerâncias numéricas a aprovar (P2)

Sem estes números, os critérios de aceite do M0 e do M1 não podem ser verificados. Todos são **propostas**.

| Parâmetro | Proposta | Usado em |
| --- | --- | --- |
| Nível de confiança | 95% | Todos os IC |
| Meia-largura máxima do IC da espera p90 | 5% da média ou 0,5 min, o que for maior | RF-0.5 |
| Réplicas mínimas e máximas | 10 e 200 | RF-0.5 |
| Precisão de N\* | IC de N\* com meia-largura ≤ 3 veículos (**aprovada em 24/11/2026**; ±1 não é atingível, PLANO §5) | RF-1.2 |
| V1 (Erlang C) | Espera média de Erlang C dentro do IC de 95% da simulação, em 3 cargas (ρ = 0,5; 0,8; 0,9) | RF-0.8 |
| V2 (escala espacial) | Inclinação de log(N\* − carga) × log(λ) em 4+ níveis com IC que exclua 0,5 e inclua valores perto de 0,67 | RF-0.8 |
| V3 (Lei de Little) | Diferença relativa ≤ 2% entre L e λ·W | RF-0.8 |
| Aquecimento padrão | MSER-5; na janela de pico, 60 min de aquecimento fixo antes dela | RF-0.1 |

## 7. Pendências antes do M0

- [x] **P1 Primeiro commit** do estado atual (protótipo + docs), aprovado e feito em 23/11/2026.
- [ ] **P2 Aprovar ou ajustar** as tolerâncias da seção 6. A precisão de N\* foi aprovada (±3); as demais seguem provisórias.
- [x] **P3** Configurar ruff (lint + formatação) e marcadores do pytest (`verification`) no `pyproject.toml`.
- [x] **P4** Declarar os extras `geo`, `traffic`, `meta`, `parallel`, `rl` no `pyproject.toml`, sem instalar.
- [x] **P5** Cenários em YAML lidos com `safe_load` e validados por esquema pydantic (D6); adicionar `pyyaml` e `pydantic` ao núcleo.
- [x] **P6** Registrar as unidades (RNF-1) nos docstrings de `config.py` e das interfaces.

P3 a P6 foram feitas na E0 e na E1 (24/11/2026). A P2 continua aberta: o código usa os valores propostos como provisórios, todos em `src/urbansim/tolerances.py`.
