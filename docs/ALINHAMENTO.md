# Alinhamento com os temas do projeto

> Propósito declarado em 25/11/2026: o projeto existe para cobrir cinco temas. Este documento mede o que já está
> coberto, com evidência no repositório, e propõe a ordem das próximas fases para fechar as lacunas.
> Plano de execução: [PLANO.md](PLANO.md) · Entregáveis: [ENTREGAVEIS.md](ENTREGAVEIS.md) · Repositórios para cada lacuna: [PESQUISA_LACUNAS.md](PESQUISA_LACUNAS.md)

## 1. Cobertura hoje

| Tema | Cobertura | O que já existe (evidência) | O que falta |
| --- | --- | --- | --- |
| **1. Simulation Development**: veículos, demanda, frota, condições urbanas, em Python | **Forte** | Motor SimPy de eventos discretos com EventLog; demanda Poisson não homogênea com centro móvel; despacho mais próximo e em lote; motoristas como agentes; **redes reais do OSM versionadas** (Cachoeirinha, Londres/Westminster); replay no navegador | Condições urbanas: velocidade por hora do dia (congestionamento), clima, recarga de elétricos (M3.2) |
| **2. Machine Learning & AI**: modelos de ML, dados sintéticos, otimização e decisão inteligente | **Fraca** | Otimização: húngaro, problema de transporte, bisseção de N\* com bootstrap, limite offline por cobertura de caminhos; decisão: plataforma v2, logit dos motoristas | **Nenhum modelo de ML treinado.** Nenhum dataset sintético exportado. Previsão de demanda é regra fixa (`historico`, `recente`), não aprendida |
| **3. Scenario Modeling**: cidades, configurações de frota, estratégias | **Forte** | 4 desenhos sintéticos + 2 cidades reais; N\* por estratégia (parado, segue_demanda, segue_oportunidade, plataforma v1/v2); perfis de serviço | Mix de frota e turnos (M3.1, M3.3); carteira automática de cenários (M5) |
| **4. Experimentation & Validation**: comparar com dados reais e devolver aos modelos de IA | **Média** | Método forte: IC pareado, efeito mínimo, controles embaralhados, critério registrado antes de rodar, verificações V1–V6 (Erlang C, Little, limite offline) | **Nenhuma comparação com dados reais.** A demanda e a velocidade das cidades reais são palpites |
| **5. Research & Innovation**: RL, multiagente, mobilidade inteligente | **Média** | Multiagente: zona mediadora, equilíbrio de Wardrop (V6), preço da anarquia, D2 (recusa); revisão de literatura ([LITERATURA.md](LITERATURA.md)) | **Nenhum agente de RL.** O ambiente Gymnasium e o RL de dois níveis (M6) estão só no plano |

```mermaid
flowchart LR
    S["1 · Simulação<br/>forte"]:::ok
    C["3 · Cenários<br/>forte"]:::ok
    V["4 · Validação<br/>método forte,<br/>sem dado real"]:::mid
    R["5 · Pesquisa<br/>multiagente sim,<br/>RL não"]:::mid
    M["2 · ML e IA<br/>sem modelo treinado"]:::gap
    S --> C --> V
    S --> M
    V -.->|"dado real calibra<br/>e treina"| M
    M -.->|"modelo vira política<br/>testada no A/B"| R
    classDef ok fill:#d8f0dd,stroke:#2f9e57
    classDef mid fill:#fdf0d5,stroke:#c9871f
    classDef gap fill:#f8d7d7,stroke:#d23c3c
```

## 2. Próximas fases propostas

A ordem segue a dependência: **dado real** primeiro, porque ele serve ao mesmo tempo à validação (tema 4) e ao
treino do ML (tema 2); depois **ML** dentro do simulador; depois **RL**, testado com o mesmo protocolo A/B que
já existe.

```mermaid
flowchart TD
    F1["F1 · Validação com dados reais<br/>NYC: rede de Manhattan + viagens de<br/>Uber/Lyft da TLC (públicas)"] --> F2
    F1 --> F4
    F2["F2 · Dados sintéticos e ML<br/>EventLog → datasets; previsão de demanda<br/>aprendida vira demand_view; metamodelo de N*"] --> F3
    F3["F3 · Reinforcement learning<br/>ambiente Gymnasium sobre a mediadora;<br/>PPO para reposicionar; A/B contra a plataforma v2"]
    F4["F4 · Condições urbanas<br/>velocidade por hora do dia calibrada,<br/>recarga de elétricos"]
    F3 --> G["Portfólio: cada tema com<br/>resultado medido e reprodutível"]
    F4 --> G
```

| Fase | Temas | O que entrega | Por que nessa ordem |
| --- | --- | --- | --- |
| **F1** Validação com dados reais | 4, 1, 3 | Rede de Manhattan versionada; demanda por zona e hora tirada das viagens da TLC (os registros de Uber e Lyft trazem a hora do pedido, da chegada do carro e do embarque); **espera simulada × espera observada** por zona e hora; `speed_factor` calibrado pelos tempos de viagem observados | É a única lacuna que nenhum trabalho interno fecha, e o mesmo dado alimenta F2 |
| **F2** Dados sintéticos e ML | 2, 4 | Exportador do EventLog para tabelas (estado por zona e minuto → pedidos e espera futuros); modelo de previsão (gradient boosting) treinado em dado sintético e checado no real; `demand_view: aprendido` testado nos gates da §10; metamodelo de N\* sobre a carteira de cenários (M5) | Fecha o tema mais fraco e usa a régua A/B que já existe para provar ganho |
| **F3** Reinforcement learning | 5, 2 | Ambiente Gymnasium (observação = mapa da mediadora, ação = alvo por zona); PPO (stable-baselines3) em dois níveis, como Gammelli 2021: o RL dá o alvo, o problema de transporte executa; gate A/B contra a plataforma v2 nos quatro desenhos | Só faz sentido com baselines fortes e um protocolo de comparação, que já existem |
| **F4** Condições urbanas | 1, 3 | Velocidade por hora do dia (perfil calibrado em F1); energia e recarga (M3.2); mix de frota | Aumenta o realismo depois que há dado para calibrar |

## 3. Atualização (25/11/2026): F1, primeira rodada

A validação em Manhattan rodou e **não passou** (PLANO §17): a frota calibrada caiu na beira da saturação, e os
testes não calibrados (padrão espacial, forma da espera, tempo de viagem) falharam. Os diagnósticos apontam três
peças que faltam ao motor: tempo de viagem com custo fixo, atraso de casamento e aceite antes da busca, e
fronteira aberta (carros que entram e saem da ilha). O tema 4 agora tem **dado real e um resultado negativo
medido**, com a próxima rodada proposta.
