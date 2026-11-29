# Plano de execução até os primeiros resultados

> Ordem do código a escrever, a meta visível de cada etapa e os testes que a comprovam.
> Entregáveis: [ENTREGAVEIS.md](ENTREGAVEIS.md) · Requisitos: [REQUISITOS.md](REQUISITOS.md) · Visualização: [VISUALIZACAO.md](VISUALIZACAO.md)

**Primeiro resultado do projeto:** para o perfil `ride_hailing` na grade sintética, o comando
`urbansim size` devolve **N\* com IC de 95%**, a curva atendimento × frota e o replay N\*−1 contra N\*
no navegador, com a suíte de verificação passando.

## 1. Sequência

```mermaid
flowchart TD
    E0["E0 Configuração e pacote-alvo"] --> E1["E1 Cenário em YAML"]
    E1 --> E2["E2 EventLog e correção do tempo ocupado"]
    E2 --> E3["E3 DecisionScheduler"]
    E3 --> E4["E4 Aquecimento e janela de pico"]
    E4 --> E5["E5 Réplicas com IC"]
    E5 --> E6["E6 Verificação V1, V3, V5"]
    E2 --> E7["E7 Replay na grade"]
    E6 --> G0{{"Portão M0"}}
    E7 --> G0
    G0 --> E8["E8 Perfis de serviço e varredura de N"]
    E8 --> E9["E9 N* por bisseção, piso offline,<br/>faixa analítica, V2 e V4"]
    E9 --> E10["E10 Primeiro resultado"]
    E10 --> G1{{"Portão M1"}}
```

E7 (replay) depende só do log (E2) e pode ser feito em paralelo com E3–E6.

## 2. Etapas

Cada etapa tem uma **meta visível** (algo que você roda e vê) e **testes unitários** que viram parte da
suíte. Nenhuma etapa termina com teste falhando.

| Etapa | Entregável | O que eu escrevo | Meta visível | Testes unitários |
| --- | --- | --- | --- | --- |
| **E0** | P3–P6 | Configuração do ruff e do pytest (marcador `verification`); extras no `pyproject`; `pyyaml` e `pydantic`; mover os módulos atuais para o pacote-alvo (ARQUITETURA §6) sem mudar comportamento | `uv run ruff check` limpo; `uv run pytest` com os 5 testes atuais passando | Os 5 testes existentes, intocados |
| **E1** | M0.4 | `experiments/scenario.py` (modelo pydantic), `scenarios/base.yaml`, `urbansim run <cenario.yaml>` | `uv run urbansim run scenarios/base.yaml` imprime os KPIs | Arquivo válido carrega; campo desconhecido é rejeitado; `7:30` é rejeitado; mesmo arquivo e semente dão resultado idêntico |
| **E2** | M0.3, parte do M0.1 | `core/eventlog.py` com trechos (estado, início, fim, rota) e pedidos; KPIs calculados a partir do log; tempo ocupado contado por trecho até o horizonte (corrige o bug de `busy_min`) | `urbansim run` salva o log em `outputs/` | KPIs pelo log iguais aos KPIs diretos; trechos de cada veículo contíguos e sem sobreposição; todo pedido termina num estado final; utilização inclui viagens em andamento no horizonte |
| **E3** | M0.6 | `core/scheduler.py` com decisão por evento, periódica e autoagendada; `nearest` e `batch` migram para ele | Mesmos KPIs de antes | Teste de referência: o log de E2 (hash) não muda depois da migração, para as duas políticas |
| **E4** | M0.1 | `analysis/warmup.py` (MSER-5); janela de medição separada do pico (D4) | `urbansim run` informa o aquecimento detectado | MSER-5 acha o corte numa série sintética com transiente conhecido; KPIs estáveis ao alongar o aquecimento |
| **E5** | M0.5 | `experiments/replications.py`: réplicas adaptativas até a meia-largura do IC ficar abaixo da tolerância | `urbansim run --ci` imprime KPI ± meia-largura e quantas réplicas foram usadas | Para ao atingir a tolerância; respeita o mínimo de 10 e o máximo de 200; cobertura do IC próxima de 95% numa distribuição conhecida |
| **E6** | M0.2 (parte) | `verification/` com V1 (Erlang C: tempo de viagem zero, serviço exponencial, sem desistência), V3 (Lei de Little), V5 (sementes comuns) | `uv run pytest -m verification` passa | V1 em ρ = 0,5, 0,8 e 0,9; V3 com erro ≤ 2%; V5: mesmos pedidos para qualquer N |
| **E7** | M0.7 | Exportador do log para JSON e `viewer/replay.html` (Canvas) | Abrir o HTML e ver os carros andando na grade, com o par N\*−1 contra N\* lado a lado | O JSON segue o esquema; a interpolação de posição em Python (referência do visualizador) bate nos instantes de início e fim do trecho |
| **E8** | M1.3, M1.1 | `sizing/profiles.py` com os três perfis (DECISOES.md); `urbansim sweep` varre N | Tabela e gráfico atendimento × N para três níveis de demanda | Cada perfil valida a própria meta; curva monótona dentro do IC nos três cenários |
| **E9** | M1.2, M1.5, M1.6, V2, V4 | `sizing/fleet_sizer.py` (bisseção com sementes comuns), `sizing/offline_bound.py` (Vazifeh), `sizing/analytic.py` (faixa inicial) | `urbansim size --profile ride_hailing` imprime N\* com IC, o piso offline e a faixa analítica | Bisseção acha o N exato num oráculo sintético monótono; piso offline igual à força bruta em instâncias pequenas; N_offline ≤ N\*; faixa contém N\* ou registra o alargamento; V2: inclinação perto de 2/3 |
| **E10** | Primeiro resultado | Relatório simples em `outputs/` (Markdown e gráfico) e o replay N\*−1 contra N\* | O primeiro resultado descrito no topo | Teste de ponta a ponta com cenário pequeno e rápido |

## 3. Como cada etapa anda

```mermaid
flowchart LR
    A["Meta visível<br/>da etapa"] --> B["Escrevo o código"]
    B --> C["Escrevo os testes"]
    C --> D{"pytest e ruff<br/>passam?"}
    D -->|"não"| B
    D -->|"sim"| E["Rodo a meta visível<br/>e registro a saída"]
    E --> F["Um commit por etapa"]
    F --> G["Resumo curto para você"]
```

- **Um commit por etapa**, com a saída da meta visível no resumo.
- **Paradas para sua revisão:** no portão M0 (depois de E6 e E7) e no portão M1 (depois de E10). Entre os
  portões eu sigo de etapa em etapa, a menos que você peça para parar antes.
- Se um teste revelar um erro de modelagem (não de código), eu paro e explico antes de mudar o modelo.

## 4. Premissas e ajustes ao plano anterior

- **Tolerâncias (P2):** uso os valores propostos em REQUISITOS §6 como **provisórios**. Eles ficam num só
  lugar do código, para que a sua decisão final mude um único arquivo.
- **Portão M0:** o ENTREGAVEIS.md pede V1–V5 antes do M1, mas V2 (escala com a demanda) precisa de N\* e
  V4 precisa do piso offline. Proposta: V1, V3 e V5 no portão M0; V2 e V4 entram em E9.
- **V1 exige um modo de teste** do motor: tempo de viagem zero e duração de serviço exponencial. É uma
  opção do cenário, não um motor separado.
- **Fora deste plano:** camada de custo (M1.4) e tudo do M2 em diante. Entram depois do primeiro resultado.

## 5. Execução (24/11/2026)

Feita de forma autônoma durante a noite, uma etapa por commit. Todas as metas visíveis foram rodadas.

| Etapa | Commit | Resultado |
| --- | --- | --- |
| E0 | `6a90d94` | Pacote-alvo, ruff, marcador `verification`, extras declarados |
| E1 | `701b6b4` | `urbansim run scenarios/base.yaml`; cenário inválido é rejeitado com mensagem |
| E2 | `a1911f9` | EventLog com rota por trecho; KPIs só pelo log; bug de `busy_min` corrigido |
| E3 | `b85c4c7` | DecisionScheduler; hash do log idêntico ao da E2 nas duas políticas |
| E4 | `d42dbb5` | MSER-5 corta 15–35 min no cenário estacionário |
| E5 | `db3a49f` | `urbansim run --ci`: IC de 95% com réplicas adaptativas |
| E6 | `b6bda9f` | `urbansim verify`: V1 passa em ρ = 0,5, 0,8 e 0,9; V3 e V5 passam |
| E7 | `28a3961` | `urbansim replay`; o JS do visualizador é testado no Node contra o log |
| E8 | `ee0a55a` | `urbansim sweep`: curva monótona; meta cumprida a partir de ~115–120 veículos |
| E9 | `4e9be58` | `urbansim size`: N\* com IC, piso de Vazifeh, faixa analítica, V2 e V4 |
| E10 | este commit | Relatório completo em [resultados/base_ride_hailing/](resultados/base_ride_hailing/relatorio.md) |

### Primeiro resultado

Perfil `ride_hailing` no cenário base (cidade sintética de 10 × 10 km, pico de 168 pedidos/h, despacho
guloso sem rebalanceamento):

```mermaid
flowchart LR
    C["Carga oferecida<br/>44 veículos"] --> P["Piso com futuro conhecido<br/>55 veículos"]
    P --> N["N* = 113<br/>IC 95% [111, 116]"]
    P -. "lacuna de 58 veículos:<br/>o que o M2 pode disputar" .-> N
```

### O que a execução revelou (para discutir)

1. **A precisão de ±1 veículo (P2) não é atingível neste cenário com 200 réplicas.** A curva de espera p90 é
   plana perto da meta (cai cerca de 0,06 min por veículo), então o IC de N\* ficou em ±2,5. Opções: aceitar
   ±3 veículos (≈ 2,5% de N\*), subir o máximo de réplicas ou mudar o critério. Decisão sua na P2.
2. **A faixa analítica errou feio: (41, 84) contra N\* = 113.** O guloso sem rebalanceamento deixa muitos
   carros livres na periferia (origens no centro, destinos uniformes); a utilização em N\* é de só 44%. O
   alargamento funcionou e foi registrado. Isso também diz que o rebalanceamento (M2.2) deve ser o primeiro
   eixo do M2.
3. **V2 foi reformulada.** A escala λ^(2/3) de Besbes vale para frota escolhida por custo; com meta fixa de
   espera ela não precisa aparecer. A V2 agora testa a lei de busca que gera o 2/3 (inclinação medida −0,43;
   teoria −0,5). Ver ARQUITETURA §5.
4. **O piso de Vazifeh é reportado, não exigido.** Com atraso igual à meta p90, ele não é um limite garantido
   (a meta tolera desistências e 10% de atrasos). A V4 usa uma versão garantida: reencadear as viagens
   realizadas (79 ≤ 113).
5. **A grade de 1 km quantizava a espera** em degraus de 2,4 min, e a meta de 7 min caía no meio de um degrau.
   O cenário base passou a quadras de 500 m.
6. **N\*−1 contra N\* quase não se distingue numa réplica.** Por isso o relatório traz também o replay de
   contraste (frota claramente pequena contra N\*), que mostra filas e desistências.
7. **Custo computacional:** 11.000 simulações em cerca de 6 minutos com 12 processos. Dentro da proposta de
   ≤ 10 min por N\* (RNF).

### Pendências deixadas para você

- **P2:** aprovar as tolerâncias, em especial a precisão de N\* (item 1).
- Olhar os dois replays e dizer se o visual ajuda a ler o resultado.
- Escolher o próximo eixo do M2. A recomendação é o rebalanceamento (M2.2), pelo item 2.

## 6. Próxima fase: o motorista como agente (E11–E15)

> Aprovada em 24/11/2026, com a zona mediadora desde o início ([MULTIAGENTE.md](MULTIAGENTE.md)) e a
> precisão de N\* de ±3 veículos (P2).

Hoje o veículo é uma **entidade passiva**: quando fica livre, para onde deixou o passageiro e espera ser
chamado. O único que decide é o despachante. Esta fase dá ao motorista **uma** decisão própria, a mais
importante para o N\*: **para onde ir quando está livre.** É a causa provável da utilização de 44% (item 2 da
§5): os carros livres se acumulam na periferia e ninguém volta para o centro, onde nascem os pedidos.

**Fora desta fase, de propósito:** aceitar ou recusar corrida, turnos (M3.1), passageiros que escolhem,
várias plataformas. Esses são os degraus D2 a D4 do [MULTIAGENTE.md](MULTIAGENTE.md).

### 6.1 O ciclo de decisão do motorista

```mermaid
flowchart TD
    D["Deixa o passageiro"] --> L["Fica livre"]
    L --> Z["Zona mediadora<br/>(rodada a cada 30 s)"]
    Z --> O["Observação do motorista:<br/>pedidos recentes por zona<br/>e, conforme o comportamento,<br/>carros livres por zona"]
    O --> B{"Comportamento decide"}
    B -->|"ficar"| W["Espera parado"]
    B -->|"ir para a zona Z"| R["Reposicionando<br/>(novo estado no log)"]
    W -->|"5 min sem corrida"| Z
    R -->|"chegou sem corrida"| Z
    W -->|"despachante chama"| P["Indo buscar"]
    R -->|"despachante chama:<br/>termina a quadra e vai"| P
    P --> C["Ocupado"] --> D
    B -.-> LOG[("EventLog: decisão,<br/>motivo, o que observou")]
```

Regras de projeto que valem agora e permitem escalar depois:

1. **O comportamento recebe uma observação, não o estado inteiro.** O motorista não sabe o futuro nem onde
   está cada carro; no máximo vê totais por zona.
2. **A zona resolve conflitos.** Na mesma rodada, as decisões são tomadas em ordem sorteada, e cada uma já
   enxerga as intenções anteriores: quem vê a oferta não corre para uma zona que acabou de encher.
3. **Toda decisão vai para o log**, com o motivo e o que foi observado. O replay mostra o porquê.
4. **Aleatoriedade própria:** cada motorista e a zona mediadora têm correntes de números aleatórios
   separadas da demanda e da frota. Com o comportamento `parado`, nada muda no motor (mesmo hash da E2).

### 6.2 Etapas

| Etapa | O que eu escrevo | Meta visível | Testes unitários |
| --- | --- | --- | --- |
| **E11** Interface de agente e zona | `agents/`: `DriverBehavior.on_idle(obs, rng)` devolvendo ficar ou ir para uma zona; `ZoneGrid` (zonas de 1,5 km, 7 × 7 no cenário base); `ZoneMediator` com rodadas; estado de trecho `repositioning` (o carro termina a quadra antes de atender); registro `Decision` no EventLog; seção `drivers:` no YAML | Com `parado`, tudo igual a hoje | **Hash do log idêntico ao da E2** com `parado`; carro chamado no meio do reposicionamento parte do nó onde está; trechos contíguos; km de reposicionamento contam como km vazio; V1–V5 passam |
| **E12** Replay das decisões | Replay v2: estado `reposicionando`, linhas de intenção, mapa de calor do que o motorista vê, ficha do agente ao clicar, livres no centro × periferia (VISUALIZACAO §6) | Abrir o HTML e clicar num carro | O JSON v2 segue o esquema; os contadores do JS batem com o log; um log sem decisões ainda abre |
| **E13** V6: equilíbrio em duas zonas | Mercado estático de zonas (sem SimPy) e um cenário de brinquedo com duas zonas de demanda | `urbansim verify` mostra a V6 | Com oferta visível, os livres se dividem na razão λ₁/λ₂ (equilíbrio de Wardrop); sem oferta visível, todos vão para a zona mais quente (manada) |
| **E14** Dois motoristas | `segue_demanda` (vê só pedidos) e `segue_oportunidade` (vê pedidos e carros livres), escolha logit com temperatura | Replay lado a lado: manada × equilíbrio, mesmo N, mesma semente | Num brinquedo com toda a demanda num canto, os livres convergem para lá; mesma semente dá o mesmo log |
| **E15** N\* e preço da anarquia | `plataforma`: rebalanceamento central por problema de transporte (M2.2); `urbansim compare` roda o N\* de cada comportamento | Tabela com o N\* de `parado`, dos dois motoristas e da plataforma; preço da anarquia | O rebalanceamento conserva veículos; V4 continua valendo; teste de ponta a ponta pequeno |

### 6.3 O que espero ver (hipóteses, não promessas)

- **N\* cai** em relação a 113, e a utilização sobe acima de 44%. Quanto cai é justamente a pergunta.
- **Manada** com `segue_demanda`: todos correm para o centro e deixam buracos na periferia.
- **Mais km vazio:** reposicionar custa quilômetros. O relatório mostra a troca entre frota menor e km rodado.
- A plataforma deve ganhar do motorista autônomo, porque coordena. A razão entre os dois N\* é o **preço da
  anarquia**.

### 6.4 Riscos

- **Desempenho:** as decisões só acontecem nas rodadas da zona, para carros livres. Precisa ser medido contra
  os 6 min por N\* de hoje.
- **Calibração:** memória de 15 min, zonas de 1,5 km, rodada de 30 s, reconsideração a cada 5 min e temperatura
  do logit são escolhas minhas. Ficam no YAML, não fixas no código.
- **Interrupção no meio da rota:** é o ponto delicado do motor (E11). Por isso o hash da E2 é o primeiro teste.

### 6.5 Depois: vários agentes atuando entre si (não agora)

A escada D1–D4 (zona mediadora, mais tipos de agente, várias plataformas, aprendizado) está em
[MULTIAGENTE.md](MULTIAGENTE.md). As etapas E11 a E15 são o degrau D1.

## 7. Execução da fase de agentes (24/11/2026)

| Etapa | Commit | Resultado |
| --- | --- | --- |
| Docs | `ca2b600` | Plano revisado, [MULTIAGENTE.md](MULTIAGENTE.md), precisão de N\* de ±3 (P2) |
| E11 | `b5f2ebe` | Zona mediadora, estado `repositioning`, decisões no log; com `parado`, hash idêntico ao da E2 |
| E12 | `ed842b7` | Replay v2: intenções, mapa de calor, ficha do motorista, livres centro × periferia |
| E13 | `367b823` | V6 passa: mercado estático 30:10 (esperado 30:10); simulação 2,71 e 2,65 (meta 3 ± 35%) |
| E14 | `02f1085` | `segue_demanda` e `segue_oportunidade`; replay lado a lado por comportamento |
| E15 | este commit | `plataforma` (problema de transporte) e `urbansim compare` |

### Resultado: N\* por comportamento

O `parado` deu 111 aqui e 113 na §5: a diferença está dentro dos ICs (agora a parada é em ±3, não ±1).
Cenário base, perfil `ride_hailing`, mesmas sementes. Relatório em
[resultados/base_ride_hailing_agentes/](resultados/base_ride_hailing_agentes/relatorio.md).

| Comportamento | N\* | IC 95% | Utilização em N\* | Km reposicionando | Réplicas por N |
| --- | --- | --- | --- | --- | --- |
| `parado` | **111** | [108, 114] | 45% | 0% | 160 |
| `segue_demanda` | **102** | [99, 106] | 49% | 36% | 200 |
| `segue_oportunidade` | **79** | [76, 81] | 65% | 27% | 10 |
| `plataforma` | **80** | [78, 83] | 63% | 34% | 10 |

```mermaid
flowchart LR
    P["parado<br/>N* = 111"] -->|"−9: o motorista<br/>vê só os pedidos"| D["segue_demanda<br/>N* = 102"]
    D -->|"−23: ele vê também<br/>os carros livres"| O["segue_oportunidade<br/>N* = 79"]
    O -.->|"empate (ICs se sobrepõem)"| PL["plataforma<br/>N* = 80"]
```

### O que a execução revelou (para discutir)

1. **Reposicionar corta cerca de 29% da frota** (111 → 79), e quase todo o ganho vem de o motorista enxergar
   os outros carros livres. Ver só a demanda dá −9; ver a oferta dá −32. Confirma a leitura do item 2 da §5.
2. **Preço da anarquia ≈ 1 (79 / 80 = 0,99), contra a minha hipótese.** A plataforma desta fase é uma regra
   simples: divide os livres na proporção da demanda. Os motoristas que veem a oferta chegam sozinhos a esse
   mesmo equilíbrio (é o que a V6 mede), então empatam. Uma plataforma que antecipe a demanda ou pese o tempo
   de busca pode ganhar; isso ainda não foi testado. Conclusão honesta: com esta régua, coordenar não custou
   nem rendeu carros.
3. **A manada é real, mas depende da escala.** Em `segue_demanda` a curva centro × periferia oscila no
   replay, e o N\* só cai 9. Na V6b, a manada apareceu com demanda baixa (razão 4,99) e sumiu com demanda alta
   (1,82): ela só acontece quando a fila que o motorista não vê pesa mais que o deslocamento. A hipótese
   inicial da E13 ("todos vão para a zona quente") virou informação reportada, não critério.
4. **Mais km vazio:** a fatia de km sem passageiro sobe de 20% para 40–48%. A frota menor roda mais vazia;
   entra na camada de custo (M1.4) quando ela existir.
5. **Custo:** 29.850 simulações em 108 min. `segue_demanda` levou ~70 min sozinho (200 réplicas, 20 mil
   simulações), acima da proposta de ≤ 10 min por N\*. `segue_oportunidade` e `plataforma` atingiram ±3 com
   10 réplicas, em cerca de 1 min cada. Uma réplica com agentes custa ~0,3 s, contra 0,05 s parada.
6. **Ressalva de precisão:** os N\* de `segue_oportunidade` e `plataforma` vêm de 10 réplicas (a curva é
   íngreme perto da meta e o IC fecha cedo). Estão dentro da tolerância aprovada, mas são os resultados com
   menos réplicas da tabela.

### Pendências deixadas para você

- Olhar os replays de `docs/resultados/agentes/` e `docs/resultados/base_ride_hailing_agentes/` (clique nos
  carros para abrir a ficha).
- Decidir se a plataforma deve ficar mais esperta (antecipar demanda, pesar tempo de busca) antes de concluir
  sobre o preço da anarquia, ou se seguimos para o degrau D2 (aceitar e recusar corridas).
- As demais tolerâncias da P2 seguem provisórias.

## 8. Próxima fase: uma plataforma mais esperta (E16–E19)

> Aprovada em 25/11/2026 (opção 1 da §7). Pergunta: o preço da anarquia de 0,99 é real ou é a régua fraca?

A plataforma da E15 tem quatro limitações. Cada uma vira um **componente que se liga no YAML**, para medir
quanto cada um rende de carros (escada de ablação), em vez de trocar tudo de uma vez e não saber o que
funcionou.

| # | Limitação da E15 | Componente | Parâmetro (`drivers.platform`) |
| --- | --- | --- | --- |
| A | Olha para trás: demanda dos últimos 15 min, ruidosa (≈ 30 pedidos em 49 zonas) e atrasada na subida do pico | **Previsão da demanda** nos próximos `horizon_min` | `forecast: memoria \| historico \| modelo` |
| B | Só conta os carros livres; ignora os ocupados que vão desembarcar logo | **Oferta que vai chegar**: carros que ficam livres em até `horizon_min`, na zona do destino | `count_incoming: true` |
| C | Alvo proporcional à demanda (s ∝ λ) | **Alvo pela espera**: minimiza Σ λ·√(área/s), o que dá s ∝ λ^(2/3) | `target_exponent: 0.667` |
| D | Manda o carro preencher qualquer déficit, mesmo a 20 min de distância | **Corte de deslocamento**: vaga mais longe que o corte não é oferecida | `max_travel_min: 10` |

A **previsão** tem três níveis, do realista ao otimista:

- `memoria`: o de hoje (contagem dos últimos 15 min);
- `historico`: a divisão espacial vem de **todos** os pedidos vistos desde o início (aprende o padrão da
  cidade); o total vem da memória recente. Nada que uma plataforma real não tenha;
- `modelo`: a plataforma conhece a **intensidade** da demanda (perfil horário e pesos do centro), mas não os
  pedidos. É uma previsão perfeita da média, não do futuro: o limite do que previsão pode render.

### 8.1 Informação ou coordenação?

Se a plataforma ganhar só porque prevê melhor, o ganho é de **informação**, não de coordenação. Por isso a
previsão é uma opção do mediador (`drivers.demand_view`), que vale também para os motoristas: o
`segue_oportunidade` pode enxergar o mesmo mapa previsto. A comparação justa é com a **mesma informação**.

```mermaid
flowchart LR
    subgraph INFO["Informação (vale para todos)"]
        A["A · previsão<br/>memoria → historico → modelo"]
    end
    subgraph COORD["Coordenação (só a plataforma)"]
        B["B · conta quem vai chegar"]
        C["C · alvo pela espera"]
        D["D · corte de deslocamento"]
    end
    A --> M["segue_oportunidade<br/>com a mesma previsão"]
    A --> P["plataforma v2"]
    B --> P
    C --> P
    D --> P
    M --> R["Preço da anarquia justo =<br/>N* motorista / N* plataforma,<br/>mesma informação"]
    P --> R
```

### 8.2 Etapas

| Etapa | O que eu escrevo | Testes unitários |
| --- | --- | --- |
| **E16** Previsão no mediador | `demand_view` (`memoria`, `historico`, `modelo`) e `horizon_min` em `drivers:`; `demand_per_min()` passa a vir da previsão escolhida | Com `memoria`, hash idêntico ao da E15; `modelo` soma a taxa do perfil e reparte pelos pesos do centro; `historico` converge para os pesos do modelo com muitos pedidos |
| **E17** Plataforma v2 | Componentes B, C e D em `drivers.platform`; os padrões reproduzem a E15 | Com os padrões, log idêntico ao da E15; quem chega conta na zona do destino; expoente 1 = v1; nenhuma vaga além do corte; conserva veículos; V4 |
| **E18** Escada de ablação | `urbansim compare --variants scenarios/variantes_plataforma.yaml`: cada variante é um nome e o que ela muda em `drivers:` | Variante sem mudanças = comportamento base; relatório lista as variantes |
| **E19** Resultado | N\* de cada degrau (mín. 40 réplicas, para separar diferenças de poucos carros), preço da anarquia com a mesma informação, replay v1 × v2, docs | — |

A escada da E18, todas no cenário base, perfil `ride_hailing`, mesmas sementes:

1. `plataforma` (E15, régua);
2. \+ A previsão `historico`; 3. \+ A previsão `modelo`;
4. \+ B quem vai chegar; 5. \+ C alvo pela espera; 6. \+ D corte de deslocamento (= plataforma v2);
7. controles: `segue_oportunidade` com `historico` e com `modelo`.

### 8.3 O que espero ver (hipóteses, não promessas)

- **A previsão é o componente que mais rende**: a memória de 15 min é ruidosa demais para 49 zonas.
- **B evita mandar carros para onde outros já vão desembarcar**, menos km vazio.
- **C e D rendem pouco em N\***, mas cortam km reposicionando.
- Se o motorista com a mesma previsão empatar de novo com a plataforma v2, a conclusão fica mais forte:
  neste cenário, **coordenar não rende carros; informação rende**.

### 8.4 Riscos

- **Diferenças menores que o IC** (±3): por isso o mínimo de 40 réplicas por degrau. Se ainda empatar, eu
  reporto empate, não ganho.
- **`modelo` é otimista** (conhece a intensidade verdadeira). Fica marcado como limite, não como resultado
  operacional; o número operacional é o `historico`.

## 9. Execução da plataforma mais esperta (25/11/2026)

| Etapa | Commit | Resultado |
| --- | --- | --- |
| Plano | `f22c158` | §8 |
| E16–E17 | `57aeb71` | `demand_view` e componentes B, C e D; com os padrões, os logs da E15 se repetem idênticos |
| E18 | `110af56` | `urbansim compare --variants` e [variantes_plataforma.yaml](../scenarios/variantes_plataforma.yaml) |
| E19 | este commit | 10 variantes, 40 réplicas cada, 6.400 simulações em 9 min |

Relatório: [resultados/base_ride_hailing_variantes_plataforma/](resultados/base_ride_hailing_variantes_plataforma/relatorio.md).
Os parâmetros da v2 foram escolhidos num piloto com as sementes 100–129; o N\* usa as sementes 0–39.

### Resultado: a escada

| Variante | N\* | IC 95% | Km vazio | Km reposicionando |
| --- | --- | --- | --- | --- |
| `plataforma` (E15) | **77** | [76, 80] | 45% | 33% |
| \+ A previsão `historico` | 76 | [75, 78] | 43% | 30% |
| \+ A previsão `modelo` | 76 | [75, 78] | 43% | 30% |
| \+ B quem vai chegar | 76 | [74, 77] | 41% | 28% |
| \+ C alvo pela espera | 75 | [74, 76] | 41% | 28% |
| \+ D corte de 15 min = **v2** | **75** | [73, 76] | **38%** | **24%** |
| v2 com `historico` | 75 | [73, 76] | 38% | 24% |
| `segue_oportunidade` | 77 | [75, 78] | 41% | 27% |
| `segue_oportunidade` + `historico` | **75** | [74, 77] | **36%** | **22%** |
| `segue_oportunidade` + `modelo` | 75 | [73, 77] | 36% | 21% |

```mermaid
flowchart LR
    P1["plataforma E15<br/>N* = 77"] -->|"−2: previsão + B + C + D"| P2["plataforma v2<br/>N* = 75"]
    M1["segue_oportunidade<br/>N* = 77"] -->|"−2: só a previsão historico"| M2["segue_oportunidade<br/>+ historico · N* = 75"]
    P2 -.->|"preço da anarquia 75/75 = 1,00<br/>(pontual; IC pareado na §11)"| M2
```

### O que a execução revelou (para discutir)

1. **O preço da anarquia continua em 1,00, agora com a régua forte.** A plataforma v2 ganha 2 carros da v1,
   mas o motorista sozinho ganha os mesmos 2 carros só por receber a mesma previsão. Neste cenário,
   **coordenar não rende carros; informação rende** (a última hipótese da §8.3, confirmada).

   > **Corrigido na §11 (teste A/B pareado):** 1,00 é só a estimativa pontual. O IC pareado da coordenação vai
   > de 0 a +2,7% (até 2 carros): o resultado é **inconclusivo**, não "coordenar não rende". E "informação rende"
   > só passa no critério para a plataforma; para o motorista o IC toca o zero.
2. **A informação que vale é o padrão espacial, não o oráculo.** `historico` (aprender com todos os pedidos
   vistos) dá o mesmo N\* que `modelo` (a intensidade verdadeira). A memória de 15 min é que era ruidosa demais
   para 49 zonas. Não é preciso supor uma previsão perfeita.
3. **Os componentes de coordenação rendem km, não carros.** B, C e D juntos tiram 1 carro (dentro do IC), mas
   cortam o km reposicionando de 33% para 24% e o km vazio de 45% para 38%. Isso entra na camada de custo (M1.4).
   Ainda assim, o motorista com `historico` roda menos vazio que a plataforma v2 (36% contra 38%).
4. **Com 40 réplicas, a régua da E15 deu 77, não 80.** Os 80 da §7 vinham de 10 réplicas; a diferença está
   dentro dos ICs. Os degraus da escada são de 1 carro, abaixo da precisão de ±3: só as pontas (77 → 75) são
   lidas como ganho, e mesmo elas com ICs que se tocam.
5. **Por que a coordenação não rende aqui (hipótese, não testada):** com despacho pelo mais próximo e a
   demanda concentrada no centro, o gargalo é a distância até o carro livre, e o equilíbrio de Wardrop dos
   motoristas que veem a oferta já reparte os livres quase como a plataforma faria (V6). A coordenação deve
   pesar mais com demanda que muda rápido no espaço (eventos, chuva) ou com motoristas que recusam corridas (D2).

### Pendências deixadas para você

- Testar a visualização: os replays `replay_plataforma_x_plataforma_v2.html` e
  `replay_segue_oportunidade_modelo_x_plataforma_v2.html`.
- Decidir o próximo degrau: um cenário em que a coordenação deveria render (demanda que se desloca), D2
  (aceitar e recusar), ou a camada de custo (M1.4), onde B, C e D aparecem.

## 10. Teste A/B com controle embaralhado, em quatro desenhos (E20–E23)

> **Aprovado em 25/11/2026:** efeito mínimo de 1%; quatro desenhos (o principal, `centro_movel`, `demanda_baixa`
> e `despacho_lote`). Pedido em 25/11/2026: IC pareado (1), controle embaralhado (3) e mais de um desenho.
> Inspiração: `logistic-data-assesment` (bootstrap pareado da diferença relativa, efeito mínimo, controle
> embaralhado, desenho principal e de sensibilidade, critério escrito antes de rodar).

### 10.1 O que os projetos de referência fazem

| Projeto | Réplicas e IC | Controle negativo | Mais de um desenho | Como expõe |
| --- | --- | --- | --- | --- |
| FleetPy | uma semente por cenário, sem IC | não | cenários são linhas de parâmetros; liga e desliga `op_repo_method` | `standard_eval.csv` por cenário; replay em pyplot |
| AMoDeus | não documentado no repositório | não | cenários do MATSim | não documentado no repositório (o README aponta para o `amod`) |
| amod-abm | uma rodada, médias | não | um cenário (Boston) | `print_results`, animação mp4 |
| gnn-rl-for-amod | uma semente, sem IC | não | um cenário (NYC 4 × 4) | logs |
| ridepy | não documenta sementes | não | `SimulationSet` com produto de parâmetros | parquet por rodada |
| **logistic-data-assesment** | **bootstrap pareado nos cenários, diferença relativa** | **grafo embaralhado, como diagnóstico ou veto** | **desenho principal + dois de sensibilidade** | **linha de gate "passa / não passa" e tabela-resumo por desenho** |

Leitura: os simuladores de frota mostram a política, mas não testam se a diferença é real. O padrão a copiar é o
do `logistic-data-assesment`. A lição dele que mais pesa aqui: **com números aleatórios comuns, o IC pareado
fica tão estreito que um efeito irrelevante passa**. Por isso o critério tem um efeito mínimo.

### 10.2 IC pareado de ΔN\* (item 1)

Hoje comparo dois N\* vendo se os ICs se sobrepõem. Com as mesmas sementes, o certo é sortear **as mesmas
sementes para os dois braços** em cada linha do bootstrap e calcular N\*ₐ e N\*_b com elas:

```mermaid
flowchart LR
    S["Sementes 0…R−1<br/>(as mesmas nos dois braços)"] --> B["Bootstrap: sorteia R sementes<br/>com reposição, 2.000 vezes"]
    B --> A["N*ₐ com essas sementes<br/>(vizinhança de N*ₐ)"]
    B --> C["N*_b com as mesmas sementes<br/>(vizinhança de N*_b)"]
    A --> D["Δ relativa = (N*_b − N*ₐ) / N*ₐ"]
    C --> D
    D --> I["IC 95% da Δ"]
```

### 10.3 Controles embaralhados (item 3)

O achado da §9 é "informação rende": o ganho vem do padrão espacial que o `historico` aprende. Dois controles
testam isso, como o par "sem grafo / grafo embaralhado" do outro projeto:

| Controle | O que a previsão vê | Se der o mesmo N\* que o `historico`, o ganho vinha de… |
| --- | --- | --- |
| `uniforme` | o total recente, dividido igualmente entre as zonas (nenhum padrão) | suavizar a memória ruidosa, não do padrão |
| `embaralhado` | o padrão do `historico`, com as zonas permutadas (uma permutação fixa por réplica) | qualquer padrão estável, mesmo no lugar errado |

### 10.4 Quatro desenhos (item 4)

| Desenho | O que muda | Por que |
| --- | --- | --- |
| **principal** | cenário base | é o da §9; decide |
| `centro_movel` | o centro da demanda anda de um canto para o outro ao longo do dia | padrão espacial que muda: o `historico` aprende o lugar errado; é onde coordenar e prever devem render |
| `demanda_baixa` | 60 pedidos por hora em vez de 120 | onde a manada apareceu na V6b; poucos carros livres, a oferta pesa mais |
| `despacho_lote` | despacho em lote (húngaro a cada 1 min) em vez do mais próximo | testa se o despachante esconde o efeito da coordenação |

Variantes em cada desenho: `plataforma` (E15), `plataforma_v2` com `historico` e com `modelo`,
`segue_oportunidade` com `memoria`, `historico` e `modelo`, e os dois controles nos dois comportamentos.
Estimativa: 12 variantes × 4 desenhos, cerca de 1 h.

### 10.5 Critério (registrado antes de rodar)

Efeito mínimo de **1%** do N\* (cerca de 1 carro em 75), como no outro projeto. Todos com IC 95% pareado:

| Pergunta | Passa se | Leitura se não passar |
| --- | --- | --- |
| **Q1.** A v2 ganha da plataforma E15? | (N\*_v2 − N\*_v1) / N\*_v1 com IC inteiro abaixo de −1% | o ganho de 2 carros da §9 era ruído |
| **Q2.** A informação rende? | `historico` contra `memoria` com IC abaixo de −1%, nos dois comportamentos | — |
| **Q2-veto.** O ganho é do padrão espacial? | `historico` também vence `uniforme` **e** `embaralhado` com IC abaixo de −1% | se não vencer, o ganho é de suavizar, não do padrão; a frase "informação rende" da §9 muda |
| **Q3.** A coordenação rende? | (N\*_motorista − N\*_plataforma) / N\*_plataforma com IC inteiro acima de +1%, com a mesma informação | IC inteiro dentro de [−1%, +1%] = **empate demonstrado**; IC que cruza ±1% = inconclusivo |

Decide o desenho principal. Os outros três são relatados ao lado e dizem se a conclusão generaliza; uma
conclusão que muda de sinal entre desenhos vira achado, não é escondida.

### 10.6 Etapas

| Etapa | O que eu escrevo | Testes unitários (com controle negativo) |
| --- | --- | --- |
| **E20** IC pareado | `paired_delta(a, b)`: bootstrap com as mesmas linhas de sementes nos dois braços; o `compare` guarda os KPIs por semente na vizinhança de cada N\* | Δ de uma variante contra ela mesma é exatamente 0; com braços **despareados** (sementes trocadas) o IC fica mais largo que o pareado |
| **E21** Controles | `demand_view: uniforme` e `embaralhado` | `uniforme` dá a mesma demanda em todas as zonas; `embaralhado` preserva o conjunto de frações e muda o lugar; a mesma semente dá a mesma permutação |
| **E22** Desenhos | `demand.center_path` (centro interpolado entre as horas) e os cenários `centro_movel.yaml`, `demanda_baixa.yaml` e `despacho_lote.yaml`; `compare` com vários desenhos e um resumo | sem `center_path`, a demanda é idêntica à de hoje (hash); o centro da hora h é a média das origens daquela hora |
| **E23** Resultado | linha de gate por pergunta e por desenho; gráfico de floresta das Δ com IC; tabela-resumo; PLANO §11; README com o resultado negativo e o caminho até ele | — |

## 11. Resultado do teste A/B (25/11/2026, quatro desenhos)

A rodada foi interrompida pelo Claude Code por falta de memória da máquina durante o quarto desenho
(`despacho_lote`). Os três primeiros terminaram e estão completos; o resumo com o gráfico de floresta só sai com
os quatro. Relatórios: [base](resultados/base_ride_hailing_ab_plataforma/relatorio.md),
[centro_movel](resultados/centro_movel_ride_hailing_ab_plataforma/relatorio.md),
[demanda_baixa](resultados/demanda_baixa_ride_hailing_ab_plataforma/relatorio.md).

Δ relativa de N\* com IC 95% pareado; critério da §10.5 (efeito mínimo de 1%).

| Gate | Pergunta | **base (decide)** | centro_movel | demanda_baixa |
| --- | --- | --- | --- | --- |
| Q1 | A v2 ganha da E15? | **passa** −2,6% [−5,1; −2,6] | não passa +4,7% [+4,7; +8,2] | **passa** −8,0% [−11,8; −6,1] |
| Q2m | A previsão rende para o motorista? | não passa −2,6% [−2,6; 0,0] | não passa +17,1% (piora) | não passa −4,1% [−7,8; 0,0] |
| Q2m-u | … vence o controle sem padrão? | passa | não passa | não passa (empata com o uniforme) |
| Q2m-e | … vence o embaralhado? | passa | não passa | não passa |
| Q2p | A previsão rende para a plataforma? | **passa** −1,3% [−3,8; −1,3], **confirmado** pelos dois controles | não passa +6,0% (piora) | não passa −2,1% [−6,4; 0,0] |
| Q3 | A coordenação rende (`historico`)? | não passa +0,0% [0,0; +2,7] | **passa** +7,9% [+4,5; +9,1] | não passa +2,2% [0,0; +6,8] |
| Q3o | A coordenação rende (`modelo`)? | não passa +0,0% [0,0; +2,7] | não passa −3,7% [−5,0; −2,4] (o motorista ganha) | não passa +2,2% [0,0; +4,4] |

### O que muda em relação à §9

1. **"Coordenar não rende" estava forte demais.** No desenho principal, Q3 não passa, mas também não é empate:
   o IC vai de 0 a +2,7%, ou seja, a coordenação pode valer até 2 carros. O preço da anarquia de 1,00 da §9 é
   a estimativa pontual; o IC pareado não exclui um ganho pequeno da plataforma. Fica **inconclusivo**, não
   "empate demonstrado".
2. **"Informação rende" vale para a plataforma, não para o motorista, e só com o padrão estável.** No principal,
   Q2p passa e os dois controles confirmam que o ganho vem do padrão espacial. Para o motorista, Q2m fica na
   borda (IC até 0,0%) e não passa.
3. **Com a demanda que se move, aprender o padrão atrapalha.** Em `centro_movel`, o `historico` aprende onde a
   demanda *estava*: o motorista com `historico` precisa de 96 carros, contra 82 com a memória de 15 min e 78
   com a previsão `modelo`. O controle embaralhado empata com o `historico` (o padrão aprendido vale tanto
   quanto um padrão no lugar errado). Ali, a plataforma passa no Q3 (+7,9%) porque **limita o estrago** da
   previsão errada; com a previsão certa (`modelo`), o motorista sozinho ganha da plataforma v2 (Q3o, −3,7%).
4. **Com demanda baixa, a v2 rende de verdade** (Q1, −8%, 4 carros em 50), mas não pela previsão: para o
   motorista, o `uniforme` empata com o `historico`, ou seja, o ganho é de suavizar a memória, não do padrão.
5. **Leitura de conjunto:** a plataforma v2 é a melhor escolha onde a demanda tem padrão estável; nenhum
   resultado mostra a coordenação rendendo com a previsão certa. A previsão é o fator que mais muda o N\* entre
   desenhos, para o bem (padrão estável) e para o mal (padrão que anda).

### 11.1 Quarto desenho: despacho em lote

Rodado depois, sozinho, com 8 processos (7.000 simulações em 10 min); o resumo dos quatro foi montado com
`urbansim ab-summary` a partir dos relatórios gravados: [resumo](resultados/ab_plataforma_ride_hailing_resumo/resumo.md),
com o gráfico de floresta.

| Gate | despacho_lote |
| --- | --- |
| Q1 A v2 ganha da E15? | **passa** −3,8% [−6,2; −3,8] |
| Q2m A previsão rende para o motorista? | não passa −2,6% [−2,6; 0,0] (os dois controles passam) |
| Q2p A previsão rende para a plataforma? | não passa −2,6% [−3,8; 0,0] |
| Q3 A coordenação rende (`historico`)? | não passa +0,0% [0,0; +2,6] |
| Q3o A coordenação rende (`modelo`)? | não passa +1,3% [0,0; +2,7] |

**O despachante não esconde a coordenação:** com o húngaro em lote, o quadro é o do desenho principal. Q1 passa,
a previsão fica na borda e a coordenação segue inconclusiva, com IC de 0 a cerca de +2,7%.

### 11.2 Conclusão da fase (quatro desenhos)

```mermaid
flowchart TD
    Q1["Q1 · v2 ganha da E15?"] -->|"passa em 3 de 4<br/>(base, demanda_baixa, despacho_lote)"| A["a v2 é a plataforma a usar<br/>quando a demanda tem padrão estável"]
    Q1 -->|"falha no centro_movel"| B["com a demanda andando,<br/>o historico aprende o lugar errado"]
    Q2["Q2 · a previsão rende?"] -->|"passa só para a plataforma no base,<br/>com os dois controles"| C["informação rende pouco<br/>e depende do padrão ser estável"]
    Q3["Q3 · a coordenação rende?"] -->|"inconclusivo em 3 de 4,<br/>IC de 0 a +2,7%"| D["coordenar vale no máximo<br/>uns 2 carros, se valer"]
    Q3 -->|"centro_movel: passa com historico,<br/>perde com modelo"| E["a plataforma limita o estrago<br/>da previsão errada"]
```

1. **A plataforma v2 economiza de 2 a 4 carros sobre a E15 em três desenhos** (−2,6% a −8%). Isso passa no
   critério. A exceção é a demanda que anda, onde ela precisa de 4 carros a mais.
2. **Coordenar continua sem ganho demonstrado.** Em nenhum desenho com padrão estável o IC fica acima de +1%;
   em todos ele começa no zero. O ganho máximo compatível com os dados é de cerca de 2 carros em 75.
3. **A previsão é a alavanca, e pode ser para o mal.** É ela que mais muda o N\*. Com padrão estável, ajuda pouco
   (1 a 2 carros, na borda do critério); com padrão que anda, aprender o histórico custa até 18 carros.
   Com a previsão certa (`modelo`), o motorista sozinho chega a 78, o melhor resultado do `centro_movel`.
4. **Nota de leitura:** o N\* que aparece na linha do gate é o recalculado com as sementes comuns (o menor R
   dos dois braços); por isso pode diferir em 1 ou 2 carros do N\* da tabela de variantes, que usa todas as
   réplicas da variante.

### Pendências deixadas para você

- Decidir o próximo passo. Candidatos: uma previsão que esquece o passado (média móvel exponencial no lugar do
  `historico`), que deveria ganhar no `centro_movel` sem perder no base; o degrau D2 (aceitar e recusar
  corridas); ou a camada de custo (M1.4), onde os km a menos da v2 aparecem.

## 12. Próxima fase: previsão que esquece e motorista que recusa (E24–E27)

> Pedido em 25/11/2026: "teste os dois próximos passos" (os dois primeiros candidatos da §11.2). Mesmo
> protocolo aprovado na §10: IC 95% pareado da diferença relativa, efeito mínimo de 1%, quatro desenhos, o
> `base` decide. Critério registrado aqui antes de rodar.

### 12.1 Previsão que esquece: `demand_view: recente`

O `historico` pesa igual um pedido de 3 horas atrás e um de agora; no `centro_movel` isso custou até 18 carros.
O `recente` mantém a divisão espacial como **média móvel exponencial**: cada pedido entra com peso 1, que
decai como exp(−Δt / τ). O total continua vindo da memória de 15 min, como no `historico`.

| τ | Comportamento |
| --- | --- |
| τ → 0 | vira a memória (só o que acabou de acontecer, ruidoso) |
| τ → ∞ | vira o `historico` (tudo igual, atrasado quando a demanda anda) |

**Escolha de τ** (antes de rodar o N\*): piloto com as sementes 100–129, τ ∈ {15, 30, 60, 120} min, no `base` (N = 75)
e no `centro_movel` (N = 85); fica o τ com a menor soma das esperas p90 dos dois. As sementes do N\* (0–39)
não entram.

### 12.2 Motorista que recusa (degrau D2)

Hoje todo motorista aceita a corrida que o despachante manda. No D2, **cada motorista tem um limite próprio de
busca**: recusa a corrida se o tempo até o passageiro passar do limite dele. Os limites são sorteados uma vez por
motorista, uniformes entre `reject_pickup_min` = [4, 12] min, com uma corrente aleatória própria (os mesmos
limites em todas as variantes, como pede o pareamento).

```mermaid
flowchart LR
    D["Despachante escolhe<br/>(mais próximo ou lote)"] --> A{"busca ≤ limite<br/>do motorista?"}
    A -->|"sim"| P["Vai buscar"]
    A -->|"não"| R["Recusa (evento no log)<br/>o par fica proibido"]
    R --> D
```

O despachante tenta de novo na mesma decisão, sem os pares já recusados; um motorista não é chamado de novo
para um pedido que recusou. Assim um carro mais longe, mas com mais paciência, pode aceitar.

**Por que importa (§9, item 5):** a hipótese era que a coordenação pesa mais quando o motorista recusa, porque
a plataforma pode manter os carros perto da demanda e as buscas curtas.

### 12.3 Critério (registrado antes de rodar)

| Gate | Pergunta | a → b | Passa se |
| --- | --- | --- | --- |
| E1 | O `recente` corrige o `centro_movel`? (motorista) | `historico` → `recente` | Δ < −1% no `centro_movel` |
| E1p | … e para a plataforma? | idem, plataforma v2 | Δ < −1% no `centro_movel` |
| E2 | O `recente` não piora o `base`? (motorista) | `historico` → `recente` | **não inferioridade**: IC inteiro abaixo de +1% |
| E2p | … e para a plataforma? | idem, plataforma v2 | não inferioridade |
| E3 | O `recente` ganha da memória crua? | `memoria` → `recente`, motorista | Δ < −1% |
| Q3r | A coordenação rende com o `recente`? | plataforma v2 → motorista | Δ > +1% |
| D2a | A recusa custa carros? | motorista aceita → motorista recusa | Δ > +1% |
| D2p | … e com a plataforma? | plataforma aceita → plataforma recusa | Δ > +1% |
| Q3d | A coordenação rende quando o motorista recusa? | plataforma v2 recusa → motorista recusa | Δ > +1% |

Todos os gates rodam nos quatro desenhos; E1 decide no `centro_movel` (é a pergunta dele) e os demais no `base`.
O gate de não inferioridade é novo: `sentido: nao_pior`, passa se o IC ficar inteiro abaixo de +1%.

### 12.4 Etapas

| Etapa | O que eu escrevo | Testes unitários (com controle negativo) |
| --- | --- | --- |
| **E24** `recente` | `demand_view: recente`, `recency_tau_min`; piloto de τ | τ enorme reproduz o `historico`; τ minúsculo segue a última zona; o decaimento não depende da frequência das rodadas |
| **E25** D2 | `drivers.reject_pickup_min: [lo, hi]`; `SystemState.forbidden`; os dois despachantes respeitam os pares proibidos; evento `rejected` no log | sem o campo, logs idênticos; limite infinito = ninguém recusa (hash igual); um pedido recusado por todos espera e desiste; nunca o mesmo par duas vezes; o mais próximo recusa e o seguinte aceita |
| **E26** Gate `nao_pior` e variantes | `sentido: nao_pior`; `scenarios/ab_recente_recusa.yaml` | não inferioridade com IC [−3%, +0,5%] passa; com [−3%, +2%] não passa |
| **E27** Rodada e resultado | quatro desenhos com 8 processos (para não faltar memória); resumo; PLANO §13 | — |

**Piloto de τ (E24, sementes 100–129):** soma das esperas p90 (motorista e plataforma v2, `base` N = 75 e
`centro_movel` N = 85): τ = 15 → 27,12; 30 → 27,29; 60 → 28,73; 120 → 30,06. **Fica τ = 15 min.** Com τ
grande o `centro_movel` piora (8,65 min para o motorista com τ = 120), o mesmo defeito do `historico`.

## 13. Resultado: previsão que esquece e motorista que recusa (25/11/2026)

| Etapa | Commit | Resultado |
| --- | --- | --- |
| Plano | `5dec5ff` | §12, critério registrado antes de rodar |
| E24 | `532b243` | `demand_view: recente`; piloto escolheu τ = 15 min |
| E25–E26 | `c4fb6db` | D2 (`reject_pickup_min`), pares proibidos nos despachantes, gate `nao_pior` |
| E27 | este commit | 7 variantes × 4 desenhos, 19.320 simulações em 29 min (8 processos, sem faltar memória) |

Resumo: [resultados/ab_recente_recusa_ride_hailing_resumo/](resultados/ab_recente_recusa_ride_hailing_resumo/resumo.md),
com o gráfico de floresta e os relatórios de cada desenho.

| Gate | Pergunta | base | **centro_movel** | demanda_baixa | despacho_lote |
| --- | --- | --- | --- | --- | --- |
| E1 | O `recente` corrige o `centro_movel`? (motorista) | — | **passa** −14,6% [−15,8; −11,8] | — | — |
| E1p | … para a plataforma? | — | **passa** −6,7% [−8,0; −5,6] | — | — |
| E2 | O `recente` não piora? (motorista) | **não passa** +1,3% [0,0; +2,7] | passa | não passa | não passa |
| E2p | … para a plataforma? | **não passa** +1,3% [0,0; +2,7] | passa | não passa | não passa |
| E3 | O `recente` ganha da memória crua? | não passa −1,3% [−1,3; +1,3] | não passa 0,0% | não passa −4,1% [−6,0; 0,0] | não passa |
| Q3r | A coordenação rende com o `recente`? | não passa 0,0% [0,0; +2,7] | não passa −1,2% | não passa | não passa |
| D2a | A recusa custa carros? (motorista) | **não passa** −1,3% [−2,7; 0,0] | não passa −2,1% | não passa | não passa |
| D2p | … com a plataforma? | **não passa** −2,7% [−2,7; 0,0] | não passa **−2,2% [−3,4; −1,1]** | não passa | não passa |
| Q3d | A coordenação rende com a recusa? | não passa +1,4% [−1,3; +2,7] | **passa** +8,0% [+5,6; +10,3] | não passa | não passa |

(E1 só decide no `centro_movel`, a pergunta dele; nos outros desenhos a mesma comparação é a do E2.)

### O que a execução revelou (para discutir)

1. **O `recente` corrige o `centro_movel`, mas não sai de graça.** Ele devolve 14 carros ao motorista
   (96 → 82) e 6 à plataforma (89 → 83). No desenho principal, porém, a não inferioridade **não passa**: o IC vai
   de 0 a +2,7%, então esquecer pode custar até 2 carros onde o padrão é estável.
2. **Com τ = 15 min, o `recente` virou a memória.** Ele não ganha da memória crua em nenhum desenho (E3), e no
   `centro_movel` os dois dão o mesmo N\* (82). O piloto escolheu τ curto porque misturou um desenho que pede
   memória longa com um que pede memória curta. **Nenhuma previsão vence nos dois:** o `historico` é a melhor com
   padrão estável, a memória (ou o `recente`) com padrão que anda. O próximo passo natural é uma previsão que
   detecte a mudança e escolha, em vez de uma média fixa.
3. **A recusa não custa carros; o sinal é o contrário da hipótese.** Nenhum D2 passa no sentido registrado (custo
   acima de +1%). As estimativas são todas ≤ 0, e no `centro_movel` a plataforma com recusa precisa de **menos**
   carros, com IC inteiro abaixo de −1% (−2,2% [−3,4; −1,1]). Leitura: recusar buscas longas evita que um carro
   passe 10 min indo buscar alguém que outro carro, logo ali, pegaria antes. É o mesmo efeito do limite de busca
   do despacho em lote. Como o sentido não foi o registrado, isso fica como **achado a confirmar**, não como gate.
4. **A coordenação continua sem ganho demonstrado com padrão estável**, agora também com recusa (Q3d, IC de
   −1,3% a +2,7% no principal). O único lugar onde ela passa é o `centro_movel` com `historico` (+8%), o mesmo da
   §11: a plataforma limita o estrago da previsão errada. A hipótese da §9 (coordenar rende mais quando o
   motorista recusa) **não se confirma** no desenho principal.

### Pendências deixadas para você

- Decidir se vale uma **previsão que detecta mudança** (por exemplo, compara `historico` e memória e usa a que
  errou menos na última meia hora). É a única ideia que poderia passar no E2 e no E1 ao mesmo tempo.
- Decidir se o achado 3 (recusar buscas longas reduz a frota) vira um teste registrado: gate com sentido `menor`
  e uma grade de limites (por exemplo [2, 6], [4, 12], [8, 20] min).
- A camada de custo (M1.4) continua pendente.

## 14. Próxima fase: rede real versionada por município (E28–E32, M4.1)

> Pedido em 25/11/2026: "versionamento de estruturas de ruas conforme delimitarmos a região". Escolhas do
> usuário: **só a rede real versionada** (sem redes sintéticas), região **pelo nome do município**, primeira
> cidade **Cachoeirinha, RS** (candidata do A2, por ter o Teu Bus).

### 14.1 Etapa 0 (feita antes do plano)

| Item | Cachoeirinha, RS | Grade de hoje |
| --- | --- | --- |
| Área | 43,8 km² | 100 km² |
| Rede de carro do OSM (maior componente forte) | 2.916 cruzamentos, 7.673 trechos | 441 nós, 1.680 trechos |
| Juntando cruzamentos a menos de 15 m | 2.065 cruzamentos, 6.136 trechos | — |
| Extensão | 747 km | 420 km |
| Quarteirão mediano | 74 m | 500 m |
| Velocidade mediana (osmnx, a partir do `maxspeed` ou do tipo de via) | 38 km/h | 25 km/h |
| Tipos de via | 70% residencial, 12% terciária, 12% secundária, 3% primária | — |
| Download | 113 s (uma vez) | — |
| Um Dijkstra (networkx) | 11 ms | — |

Leitura: a rede cabe numa tabela de tempos pré-calculada (2.065² ≈ 4,3 milhões de pares, cerca de 17 MB em
float32), o que mantém o despacho tão rápido quanto na grade. A velocidade do OSM é de fluxo livre e mais alta que
a da grade; a questão A4 (tempo de viagem na rede real) começa aqui.

### 14.2 O que é uma versão

```mermaid
flowchart LR
    Q["Nome do município<br/>Cachoeirinha, RS"] --> F["urbansim network fetch<br/>(osmnx, OSM)"]
    F --> C["Limpeza registrada<br/>maior componente forte,<br/>cruzamentos a menos de 15 m juntos,<br/>velocidades e tempos por trecho"]
    C --> H["Conteúdo → sha256<br/>id da versão = 12 primeiros dígitos"]
    H --> S[("networks/cachoeirinha-rs/&lt;id&gt;/<br/>rede.npz + manifesto.json")]
    S --> Y["cenário YAML<br/>network: {kind: osm,<br/>place: cachoeirinha-rs,<br/>version: &lt;id&gt;}"]
    Y --> L["Carregar confere o hash:<br/>se a rede mudou, recusa"]
```

- **Conteúdo** (`rede.npz`): coordenadas projetadas dos nós (km), trechos (origem, destino, comprimento,
  velocidade, tempo) e o tipo de via. Sem dependência do osmnx para carregar.
- **Manifesto** (`manifesto.json`): nome pesquisado, nome devolvido pelo OSM, data dos dados do OSM, versões do
  osmnx e do networkx, parâmetros da limpeza, contagens, hash e a atribuição ODbL
  ("© colaboradores do OpenStreetMap").
- **Versão nova** quando o OSM muda ou quando a limpeza muda; o hash do conteúdo decide, não a data. Baixar de
  novo sem mudança dá o mesmo id.
- **Índice** `networks/index.json`: versões por município, com data e contagens. `urbansim network list` e
  `urbansim network show <id>`.
- Os arquivos vão para o git (algumas centenas de KB por versão); o cache bruto do osmnx não vai.

### 14.3 O que muda no motor

Hoje o motor supõe a grade em vários lugares: cada passo de rota leva o mesmo tempo, as zonas são blocos de nós,
a demanda sorteia por coordenadas inteiras. A E28 isola isso numa **interface de rede**, que a grade e a rede
real implementam:

| Parte | Grade (hoje) | Rede real |
| --- | --- | --- |
| Tempo e distância entre nós | Manhattan | tabela pré-calculada (Dijkstra de todos os nós, scipy) |
| Rota | anda em x e depois em y | caminho mínimo reconstruído pelos predecessores |
| Tempo de cada passo da rota | constante | o do trecho (o reposicionamento anda trecho a trecho) |
| Zonas da mediadora | blocos de k × k nós | quadrados de `zone_km` sobre as coordenadas projetadas |
| Demanda | gaussiano em volta do centro da grade | gaussiano em volta do centro da cidade (o nó mais próximo do centroide, ou um ponto dado no YAML), σ em km |
| Replay | coordenadas da grade | coordenadas em km (o mapa de fundo fica para o M4.6) |

### 14.4 Etapas

| Etapa | O que eu escrevo | Testes unitários (com controle negativo) |
| --- | --- | --- |
| **E28** Interface de rede | `Network` (protocolo); a grade passa a implementá-lo; motor, mediadora, zonas, demanda e replay usam só a interface; tempo por trecho no reposicionamento | **Todos os hashes de referência iguais** (grade, E15, agentes); V1–V6 passam |
| **E29** Versões | `world/network/store.py`: salvar, carregar, conferir o hash; `urbansim network fetch/list/show`; manifesto e índice | Salvar e carregar dá o mesmo hash; mudar um byte faz o carregamento recusar; mesma rede baixada duas vezes = mesmo id; testes sem internet (grafo pequeno de mentira) |
| **E30** Rede real | `RoadNetwork`: tabela de tempos e predecessores, rotas, sorteio de nós, pesos da demanda em km | Rota contígua e com o tempo da tabela; desigualdade triangular nos tempos; numa rede de mentira em forma de grade, os tempos batem com a `GridNetwork` |
| **E31** Cachoeirinha | primeira versão baixada e commitada; `scenarios/cachoeirinha.yaml` (demanda escalada pela área); `urbansim run`, `sweep` e um N\* com `ride_hailing` | V3 (Little) e V4 passam na rede real; tempo por réplica medido (A4) |
| **E32** Docs | ARQUITETURA, ENTREGAVEIS (M4.1), DECISOES (A4), PLANO §15 com o primeiro N\* numa cidade real | — |

### 14.5 Escolhas que ficam no YAML (padrões propostos)

- **Velocidade:** a do OSM (fluxo livre), com um fator `speed_factor` (padrão 1,0) para calibrar depois; a
  alternativa é uma velocidade fixa igual à da grade.
- **Demanda:** o mesmo gerador de hoje (taxa por hora e gaussiano), centrado no centroide da cidade, σ = um terço
  do raio equivalente da área. Calibrar com dados do Teu Bus fica para o M4 (demanda calibrada).
- **Limpeza:** maior componente forte, cruzamentos a menos de 15 m juntos.

## 15. Resultado: a primeira cidade real (25/11/2026)

| Etapa | Commit | Resultado |
| --- | --- | --- |
| Plano | `641ddc2` | §14 e etapa 0 |
| E28 | `ab116c3` | Interface de rede; todos os hashes de referência iguais |
| E29–E30 | `873b1ea` | Versões com hash do conteúdo, `RoadNetwork`, `urbansim network` |
| E31 | `c769a27` | Cachoeirinha `f0612278a808`, cenário, replay na rede real |
| E32 | este commit | N\* em Cachoeirinha, docs |

### O versionamento pegou um defeito na primeira tentativa

Baixar Cachoeirinha duas vezes deu dois ids diferentes. As coordenadas e os trechos eram idênticos; só a
velocidade e o tipo de via mudavam. O osmnx guarda os atributos de trechos juntados como lista montada de um
conjunto, e a ordem de um conjunto de textos muda a cada execução do Python. A velocidade era imputada pelo
primeiro tipo da lista. Corrigido ordenando as listas antes de imputar; com três sementes de hash diferentes, o
id agora é sempre `f0612278a808`. É exatamente o que o hash do conteúdo existe para pegar.

### N\* em Cachoeirinha (`ride_hailing`, 53 pedidos/h, velocidade do OSM)

Relatórios: [comportamentos](resultados/cachoeirinha_ride_hailing_agentes/relatorio.md) (com replays na rede real),
[teste A/B](resultados/cachoeirinha_ride_hailing_ab_plataforma/relatorio.md).

| Variante | N\* | IC 95% | Réplicas |
| --- | --- | --- | --- |
| `parado` | **17** | [16, 18] | 10 |
| `segue_demanda` | 15 | [14, 16] | 10 |
| `segue_oportunidade` | 14 a 15 | [14, 15] | 10 e 40 |
| `plataforma` (E15) | 14 a 15 | [14, 15] | 10 e 40 |
| `plataforma_v2_historico` | 15 | [14, 15] | 40 |
| `plataforma_v2_modelo`, `segue_oportunidade_modelo` | 14 | [14, 15] | 40 |
| controles `uniforme` e `embaralhado` | 16 | [15, 17] | 40 |

Piso de referência (futuro conhecido): 8,4 carros.

### O que a execução revelou (para discutir)

1. **Reposicionar rende aqui também, na mesma proporção:** de 17 para 14 ou 15 carros (−12% a −18%), contra −29%
   na grade do base. A ordem dos comportamentos se mantém (parado > segue_demanda > segue_oportunidade ≈ plataforma).
2. **Com frota de 15 carros, o efeito mínimo de 1% não discrimina nada.** Um carro já é 6,7%. Os ICs pareados
   saem todos com largura de um carro, e nenhum gate de pergunta passa, nem o Q1 (v2 × E15). Os controles
   `uniforme` passam (−6,2%), porque perder o padrão espacial custa um carro inteiro. **Para cidades pequenas, o
   critério precisa ser em carros, não em porcentagem**, ou a demanda precisa ser maior. Fica para você decidir.
3. **A cidade real é mais barata de simular que a grade:** 0,03 a 0,15 s por réplica, e a tabela de tempos de
   todos os pares em 0,45 s. As 7.200 simulações das duas rodadas levaram 6 min com 8 processos.
4. **A velocidade do OSM é otimista** (fluxo livre, mediana de 38 km/h). Com congestionamento, o N\* sobe. O
   `speed_factor` está pronto para a calibração (A4).

### Pendências deixadas para você

- Decidir o critério para frotas pequenas (efeito mínimo em carros, por exemplo 1 carro, ou demanda maior).
- Calibrar a demanda (Teu Bus) e a velocidade (`speed_factor`) de Cachoeirinha.
- Baixar outras cidades: `urbansim network fetch --query "<município>, <estado>, Brasil" --place <nome>`.

## 16. Próxima fase: validação com dados reais em Manhattan (F1, E33–E38)

> Pedido em 25/11/2026 ("vamos seguir" com a F1 de [ALINHAMENTO.md](ALINHAMENTO.md)). Fontes:
> [PESQUISA_LACUNAS.md](PESQUISA_LACUNAS.md). Tema 4: comparar o simulado com o real e devolver o que aprender.

### 16.1 Etapa 0 (feita antes do plano): viagens de Uber e Lyft da TLC, setembro de 2026

| Item | Valor |
| --- | --- |
| Arquivo | `fhvhv_tripdata_2026-09.parquet`, 510 MB, 20,99 milhões de viagens (o último mês publicado) |
| Embarques em Manhattan (69 zonas da TLC) | 7,58 milhões (36%); 67% deles terminam em Manhattan |
| Operadoras | Uber 77%, Lyft 23%; compartilhadas 1,1% |
| **Espera pedido → carro no local** | **mediana 3,3 min, p90 8,7 min**, média 4,3 (`on_scene` preenchido em 100%) |
| Espera pedido → embarque | mediana 4,3 min, p90 9,7 min |
| Pedidos por hora, dia útil médio | mínimo 2.051 (3h), pico **14.186 (21h)**; 18h: 13.624 |
| p90 da espera por hora | de 6,0 min (10h) a 10,1 min (17h) |
| **Velocidade real das viagens** (dentro de Manhattan, mediana) | **11,5 km/h às 15h**, 21,1 km/h às 5h. O OSM supõe cerca de 32 km/h |
| Concentração | as 5 zonas maiores fazem 16% dos embarques; as 20 maiores, 50% |
| O que o dado não tem | desistências (só viagens feitas) e o número de motoristas ativos por hora |

Três consequências para o plano:

1. **Escala:** cerca de 9 mil pedidos por hora dentro de Manhattan pedem milhares de carros. O despacho de hoje
   compara carro por carro em Python e não aguenta; uma etapa de desempenho (vetorizar com a tabela de tempos)
   vem antes de qualquer validação.
2. **A frota real não é observada.** Não dá para validar o N\* diretamente. A frota ativa vira **o único parâmetro
   calibrado** (numa hora, por um número só, a espera média), e a validação olha o que **não** foi calibrado.
3. **A velocidade do OSM está 2,5 vezes acima da real.** O `speed_factor` por hora sai do dado (cerca de 0,4 de
   tarde).

### 16.2 Desenho da validação

```mermaid
flowchart TD
    D[("TLC set/2026<br/>viagens com pedido,<br/>carro no local, embarque")] --> S["Separar dias<br/>ímpares = calibrar<br/>pares = validar"]
    S --> V["Velocidade por hora:<br/>speed_factor que faz o tempo<br/>da rede bater com trip_time"]
    S --> T["Pedidos reais de um dia útil<br/>(traço: hora, zona de origem<br/>e de destino de cada pedido)"]
    V --> SIM["Simulação em Manhattan<br/>rede OSM versionada"]
    T --> SIM
    SIM --> C["Calibrar UM número:<br/>a frota ativa às 18h que iguala<br/>a espera média observada"]
    C --> VAL{"Validar o que não foi calibrado"}
    VAL --> A["A · padrão espacial:<br/>espera média por zona,<br/>simulada × real"]
    VAL --> B["B · forma da distribuição:<br/>p90 / mediana"]
    VAL --> E["C · tempo de viagem nos dias<br/>de validação"]
    VAL --> L["D · frota ocupada pela<br/>Lei de Little no dado × simulada"]
```

- **Recorte:** viagens com embarque e desembarque em Manhattan (67%); quem sai da ilha fica fora, e isso é
  limitação declarada. Janela de 16h a 20h de um dia útil de validação, medição das 18h às 19h.
- **Demanda por traço:** os pedidos reais do dia (hora do pedido, zona de origem, zona de destino), cada um
  colocado num cruzamento sorteado dentro do polígono da zona. Sem desistência (o dado não tem).
- **Rede:** Manhattan do OSM versionada (`urbansim network fetch`), com as zonas da TLC mapeadas para os cruzamentos.

### 16.3 Critério (APROVADO em 25/11/2026, versão mais rigorosa, registrado antes de rodar)

| Teste | O que compara | Passa se |
| --- | --- | --- |
| **A** Padrão espacial | espera média por zona (zonas com ≥ 200 pedidos na janela), simulada × real | correlação de Spearman ≥ 0,7 |
| **B** Forma | p90 / mediana da espera, simulada × real (real: 8,7 / 3,3 = 2,6 no mês) | dentro de ±10% |
| **C** Tempo de viagem | tempo de viagem simulado (rede + `speed_factor` da hora) contra `trip_time` dos dias de validação | erro relativo mediano ≤ 10% |
| **D** Coerência | frota ocupada pela Lei de Little no dado (pedidos por minuto × duração média) contra a simulada | dentro de ±10% |
| Controle negativo | os mesmos testes com as zonas de origem embaralhadas entre os pedidos | A precisa cair abaixo de 0,3 (senão o teste A não mede nada) |

Se A ou B falharem, isso vira achado: o que o motor não captura (por exemplo, motoristas que se posicionam por
conta própria, ou carros vindos de fora da ilha), e orienta a próxima rodada.

### 16.4 Etapas

| Etapa | O que eu escrevo | Testes unitários |
| --- | --- | --- |
| **E33** Manhattan | versão da rede; zonas da TLC (polígonos) → cruzamentos | toda zona com embarques tem ao menos um cruzamento; o mapeamento é determinístico |
| **E34** Dados | `world/tlc.py`: leitura do Parquet (só as colunas usadas), recorte, espera, velocidade por hora, traço de um dia; demanda `kind: trace` no YAML | contagens batem com o pandas direto; traço preserva a hora de cada pedido; um arquivo pequeno de mentira nos testes |
| **E35** Desempenho | despacho mais próximo e mediadora vetorizados sobre a tabela de tempos | **mesmos logs** que hoje nos cenários atuais (hashes); uma réplica de Manhattan na janela em menos de 1 min |
| **E36** Velocidade | `speed_factor` por hora ajustado nos dias ímpares | aplicar o fator recupera o tempo mediano dos dias ímpares |
| **E37** Validação | calibração da frota às 18h; testes A–D e o controle | — |
| **E38** Docs | PLANO §17, DECISOES (A2, A4), ALINHAMENTO (tema 4) | — |

### 16.5 Escolhas operacionais (registradas antes de rodar, 25/11/2026)

O critério da §16.3 deixava detalhes em aberto. Ficam fixados aqui, antes de qualquer simulação de Manhattan:

| Item | Escolha | Por quê |
| --- | --- | --- |
| Dia de calibração | **quarta, 09/09/2026** (dia ímpar) | dia útil típico, sem feriado (o Labor Day foi 07/09) |
| Dia de validação | **quarta, 16/09/2026** (dia par) | mesmo dia da semana, fora da amostra |
| Janela | pedidos de 16h a 20h; medição de 18h a 19h (2 h de aquecimento) | o pico da tarde |
| Recorte | embarque e desembarque em Manhattan | os outros 33% saem da ilha; a frota calibrada é a "frota efetiva das viagens internas" |
| Pedido no simulador | o traço do dia: hora real do pedido, cruzamento sorteado dentro da zona de origem e da de destino (semente fixa por réplica) | o dado só traz a zona |
| Espera simulada | pedido → chegada do carro na origem | é o `on_scene − request` do dado |
| Motoristas | `segue_oportunidade` com o mapa de calor de 15 min (`memoria`), zonas de 1 km; despacho pelo mais próximo; sem desistência | o app mostra o mapa de calor; o dado não tem desistência |
| Velocidade | **um** `speed_factor` para a janela, ajustado nos dias ímpares (16h–20h): a mediana de (tempo de fluxo livre da rede / `trip_time`) | as medianas por hora variam só de 11,6 a 12,9 km/h entre 16h e 20h |
| **Calibração (o único número)** | frota N tal que a espera média simulada às 18h–19h (média de 10 réplicas) iguala a do dia 09/09; busca por bisseção | — |
| **Teste A** | zonas com ≥ 200 pedidos às 18h–19h no dia 16/09; Spearman entre a espera média por zona simulada (10 réplicas juntas) e a real | — |
| **Teste B** | p90 / mediana da espera às 18h–19h: simulado (10 réplicas juntas) × real do dia 16/09 | — |
| **Teste C** | nos dias pares, para cada par de zonas com ≥ 30 viagens das 16h às 20h: erro relativo entre a mediana do tempo da rede (com o fator) e a mediana do `trip_time`; passa se a **mediana desses erros** ≤ 10% | erro por viagem mistura o sorteio do cruzamento; o teste é da calibração da velocidade |
| **Teste D** | Lei de Little às 18h–19h no dia 16/09: pedidos por minuto × média de (`on_scene − request` + `trip_time`), contra a média de carros indo buscar ou ocupados na simulação | — |
| Controle | o traço do dia 16/09 com as zonas de origem permutadas entre os pedidos (destinos e horários iguais); o teste A precisa cair abaixo de 0,3 | — |
| Também relatado (não decide) | espera média simulada × real no dia 16/09 com a frota calibrada no dia 09/09 | é a previsão fora da amostra do número calibrado |

## 17. Resultado da validação em Manhattan (25/11/2026): não passou

| Etapa | Commit | Resultado |
| --- | --- | --- |
| Plano, critério e escolhas | `d46270a`, `eaaf1c9`, `077b938` | §16, registrados antes de rodar |
| E33–E35 | `0d39541` e este commit | Manhattan `f7eb4337a746`; despacho vetorizado; `world/tlc.py`; `validation/nyc.py` |
| E36–E37 | este commit | 40,8 min com 4 processos; [resultados/nyc_validacao/](resultados/nyc_validacao/resultado.json) |

| Teste | Simulado | Real | Critério | Resultado |
| --- | --- | --- | --- | --- |
| Velocidade (ajuste) | fator 0,283 | — | — | — |
| **C** tempo de viagem | erro mediano 16,2% (2.508 pares) | — | ≤ 10% | **não passa** |
| Calibração | N = 4.531 → espera média 4,14 min | 4,14 min (09/09) | — | — |
| **A** padrão espacial | Spearman −0,36 (25 zonas) | — | ≥ 0,7 | **não passa** |
| Controle do A | Spearman −0,40 | — | < 0,3 | passa, mas sem valor: A também falhou |
| **B** forma (p90 / mediana) | 1,42 | 2,33 | ±10% | **não passa** (−39%) |
| **D** Lei de Little | 4.531 ocupados | 4.457 | ±10% | passa, mas trivial (abaixo) |
| Fora da amostra (16/09), espera média | **47,7 min** | 4,0 min | relatado | — |

### O que a execução revelou (para discutir)

1. **A calibração caiu na beira da saturação.** Entre N = 4.500 (espera de 7,5 min) e N = 4.531 (4,1 min) o
   sistema passa de fila a folga. Na frota calibrada, **todos os carros estão ocupados** (4.531 de 4.531): a espera
   simulada de 4 min é fila, não busca. Por isso o D passa trivialmente (ocupados = frota) e, no dia seguinte, com
   237 pedidos a mais na janela, a fila explode para 48 min.
2. **Sem fila, o simulador espera pouco demais.** Com N = 5.000 a espera média simulada é 1,4 min, contra 4,1 min
   no real. A espera real tem partes que o motor não tem: o tempo de casar pedido e motorista, o motorista
   aceitar e o carro se aproximar devagar. O único jeito de o modelo chegar a 4 min é formar fila, e a fila
   distorce a forma (B) e apaga o padrão espacial (A, que sai negativo, igual ao controle).
3. **Diagnóstico exploratório (depois do resultado, não decide nada):**
   - o fator único de velocidade acerta a mediana (razão 0,99), mas deixa as viagens curtas 42% rápidas demais
     e as longas 13% lentas demais: o tempo real tem um **custo fixo** (semáforos, meio-fio, embarque) que um
     fator multiplicativo não captura;
   - **Manhattan não é fechada:** entre 18h e 19h do dia 09/09, 3.082 carros chegam de fora e ficam livres na
     ilha, e 4.601 saem. O recorte das viagens internas tira os dois fluxos.

### Proposta para a próxima rodada (precisa de aprovação, com critério novo antes de rodar)

| Mudança | Por quê |
| --- | --- |
| Tempo de viagem afim: t = a + b × fluxo livre, ajustado nos dias ímpares | corrige as viagens curtas e longas (achado 3) |
| Atraso de atendimento: um tempo de casamento e aceite antes da busca, medido no dado (a parte da espera que não é deslocamento) | sem ele o modelo só chega à espera real formando fila (achado 2) |
| Fronteira aberta: carros que chegam de fora entram livres na zona de desembarque; os que saem da ilha deixam a frota | a ilha não é fechada (achado 3) |
| Calibrar no regime com folga: a fração de carros livres, não só a espera média | evita a beira da saturação (achado 1) |

Leitura honesta: **o motor ainda não reproduz Manhattan.** O protocolo funcionou: o critério registrado antes
de rodar impediu que a calibração por um número escondesse a falha, e os testes não calibrados (A, B, C)
apontaram onde ela está.

## 18. Processo de Cox no gerador de demanda (E39)

> Pedido em 25/11/2026, depois do teste de dispersão ([resultados/tlc_dispersao.md](resultados/tlc_dispersao.md)):
> por zona a demanda real é quase Poisson (VMR 1,07), mas na cidade sobra variância (VMR 2,01 por minuto e 3,32 por
> 5 minutos, dentro da hora).

**Modelo.** A taxa do Poisson não homogêneo ganha um multiplicador aleatório M(t), de média 1, que muda a cada
`step_min` minutos:

```
λ_efetiva(t) = λ(t) · M(t)
M = exp(σ·X − σ²/2),  X um processo AR(1) gaussiano estacionário,  corr(X_k, X_{k+j}) = exp(−j·step/τ)
CV de M = √(e^{σ²} − 1)
```

É um processo de Cox log-gaussiano. O multiplicador é o mesmo para a cidade inteira (um choque comum: chuva,
fim de evento). A média dos pedidos não muda; só a variância cresce.

**Por que correlacionado.** Com blocos independentes, o VMR seria o mesmo em janelas de 1 e de 5 min. No dado ele
cresce de 2,01 para 3,32: as oscilações duram alguns minutos. Dois parâmetros (CV e τ) encaixam os dois números.

**Calibração.** Para janelas de m passos com média μ₁ por passo:
VMR_m = 1 + μ₁ · (1/m) · Σᵢⱼ [exp(σ²·ρ^|i−j|) − 1], com ρ = exp(−step/τ). Resolvemos σ e τ com os dois VMR do dado.

**Desligado por padrão** (`cv: 0`): a demanda e todos os logs de referência ficam idênticos.

| Teste | Critério |
| --- | --- |
| `cv = 0` | pedidos idênticos aos de hoje (hash) |
| média preservada | contagem média de pedidos igual à do Poisson, dentro do erro de amostragem |
| VMR gerado | o VMR das contagens geradas bate com a fórmula (1 e 5 min) |
| calibração | a função de calibração recupera σ e τ de VMRs gerados pela própria fórmula |
| determinismo | mesma semente, mesmo multiplicador; corrente aleatória própria |

**Feito (E39).** `demand.cox: {cv, tau_min, step_min}` no YAML; desligado por padrão, com os logs de referência
idênticos. Calibrado no dado da TLC (Manhattan, dentro da hora): **CV = 7,42%, τ = 1,53 min**, que reproduzem
exatamente os VMR de 2,01 (1 min) e 3,32 (5 min). Os testes conferem a média preservada, o VMR gerado contra a
fórmula, a memória (correlação entre passos = e^(−passo/τ)) e o controle negativo: sem memória (τ = 0) o VMR não
cresce com a janela. O teste da calibração pegou um erro na primeira versão da função (uma exponencial a mais).
Ainda não medido: quanto o N* muda com rajadas.

## 19. Painel do projeto em inglês, no estilo do portfólio (E41)

> Pedido de 26/11/2026: a interface estava em português, simples (só o replay e duas curvas) e sem as validações.
> O usuário quer um UX em inglês, em várias abas, que mostre tudo, e um template de projeto padronizado no estilo
> do seu GitHub.io (tema "Dimension": fundo grafite, Source Sans Pro, rótulos em caixa alta espaçada, bordas finas
> brancas, acento turquesa #4ecdc4). Daqui em diante, o projeto publicado é a pasta `UrbanSims/`.

```mermaid
flowchart LR
    subgraph Dados["Resultados já gravados (docs/resultados)"]
        R1["resultado.json<br/>N*, IC, curvas"]
        R2["pareado.json<br/>gates do A/B"]
        R3["verificacao/resultado.json<br/>V1–V6 (novo: verify --json)"]
        R4["nyc_validacao + tlc_dispersao<br/>dado real"]
        R5["replay_*.html<br/>EventLogs"]
        R6["networks/<br/>ruas versionadas"]
    end
    Dados --> B["urbansim site<br/>(monta e traduz)"]
    T["Template do projeto<br/>theme.css + charts.js"] --> B
    B --> S["site/index.html<br/>8 abas"]
    B --> RP["site/replays/<br/>replays no novo tema"]
    S --> GH["GitHub Pages"]
```

**Abas:** Overview · Live simulation · Fleet sizing · Driver behavior · A/B experiments · Theory checks ·
Real-data validation · Cities. Mais uma de Methods & roadmap, com o radar (otimização quântica, sem trabalho previsto).

**Template:** `src/urbansim/site/theme.css` (tokens claro e escuro, navegação, abas, cartões, KPIs, tabelas,
selos de status) e `charts.js` (linha com faixa de IC, floresta, barras com IC, dispersão log-log). Nenhuma
dependência externa além da fonte. O replay passa a usar o mesmo tema.

**Idioma:** a interface sai em inglês. Os nomes internos (comportamentos, previsões, gates) são traduzidos num
lugar só (`site/terms.py`). Os documentos em `docs/` continuam em português.

**Aceite:** o painel abre offline como arquivo, as abas funcionam pelo teclado e com link direto (#aba), funciona
em tela de celular e nos temas claro e escuro, e cada número do painel sai de um JSON de resultado (nada digitado
à mão, exceto a tabela da dispersão da TLC, que vira JSON).

## 20. Manhattan, segunda rodada: aprender o atrito da cidade no grafo e transferir (E42–E48)

> Pedido de 26/11/2026: seguir pela segunda rodada de Manhattan, entendendo de onde vem o tempo que o motor não
> tem (semáforos, parar, estacionar, embarcar, sair da ilha). Estruturar Manhattan como um grafo com essas
> condições de contorno, aprender o comportamento com machine learning sobre ele e depois transferir o que foi
> aprendido para outra cidade, a partir dos mesmos tipos de ponto (fronteira, semáforos, lugares para parar), para
> que a simulação siga essa tendência. **Proposta: precisa de aprovação antes de qualquer código.**
>
> Revisão no mesmo dia (aprovada): Chicago entra como cidade de teste, e a metodologia **não mistura os dados**. O
> grafo de qualquer cidade é construído só com dados que se consegue coletar em qualquer lugar (semáforos,
> estacionamentos, pontos que geram tráfego: comércio, escolas, estações de trem e metrô...). O aprendizado liga
> esses dados ao comportamento usando cidades com dado de viagem. A simulação da cidade de teste usa só o grafo e o
> modelo aprendido, e só no fim se compara com o dado oficial dela. Começar por E42 e E43.

### Metodologia: três camadas de dados que não se misturam

O objetivo final é simular uma cidade que **não tem** dado de viagem. Por isso, cada dado tem um papel fixo, e um
dado nunca troca de papel:

| Camada | O que é | Onde pode ser usado | Exemplos |
| --- | --- | --- | --- |
| **1. Entrada** (coletável em qualquer cidade) | o grafo e o que está sobre ele | construir o grafo de **qualquer** cidade, inclusive a de teste | ruas, semáforos, placas de pare, faixas de pedestre, estacionamentos, estações de trem e metrô, pontos de ônibus, comércio, escolas, hospitais, escritórios, fronteira do município |
| **2. Rótulo** (só nas cidades de treino) | o comportamento observado | ajustar o modelo que liga a camada 1 ao comportamento | viagens da TLC em Nova York: tempos de pedido, chegada, embarque e desembarque |
| **3. Verdade** (só na cidade de teste, lacrada) | o dado oficial da cidade de teste | **uma vez**, no fim, para comparar com a simulação | corridas de Chicago (Transportation Network Providers) |

Regras:

- O modelo só pode ter como entrada variáveis da camada 1. Se uma variável não existe para uma cidade nova, ela não entra.
- O dado de Chicago fica lacrado até o teste final. Antes disso, só se lê o **esquema** (nomes e unidades das
  colunas), para definir o que comparar. Os critérios são registrados aqui antes de abrir o dado. Se o teste
  falhar, não se volta a ajustar o modelo olhando para Chicago: a próxima rodada precisa de outra cidade de teste.
- A camada 1 é baixada do mesmo jeito em todas as cidades (o mesmo código e as mesmas tags), e o relatório de
  cobertura diz quanto de cada tag existe em cada cidade.

```mermaid
flowchart LR
    subgraph C1["Camada 1: entrada, em qualquer cidade"]
        O["OSM: ruas, semáforos, pare,<br/>estacionamento, estações,<br/>comércio, escolas, fronteira"]
    end
    subgraph Tr["Treino: Nova York"]
        G1["grafo + feições"]
        L["Camada 2: TLC<br/>(rótulos)"]
        M["Modelo aprendido<br/>feições → comportamento"]
    end
    subgraph Te["Teste: Chicago"]
        G2["grafo + feições<br/>(só camada 1)"]
        S["Simulação"]
        P["Medidas simuladas"]
        V["Camada 3: dado oficial<br/>(lacrado até aqui)"]
        R{"Comparação<br/>critérios registrados"}
    end
    O --> G1
    O --> G2
    G1 --> M
    L --> M
    M --> S
    G2 --> S
    S --> P --> R
    V --> R
```

**Dois tipos de parâmetro.** Os **parâmetros aprendidos** são os que o modelo tira do treino e leva para a
cidade nova: segundos por semáforo, por pare e por conversão; velocidade por tipo de via; tempo de parada por tipo
de local; atraso de aceite; e, no E48, a sensibilidade ao custo β e o peso de cada tipo de ponto gerador de
viagem. As **medidas de comparação** são o que a simulação produz e o dado oficial de Chicago também tem:

| Medida | Por que serve |
| --- | --- |
| Duração mediana e p90 da viagem por faixa de distância (0–2, 2–5, 5–10, > 10 km) | testa o atrito; as viagens curtas são onde o fator único errava |
| Viés nas viagens curtas | o erro que motivou a rodada |
| Velocidade média por área (community area) | testa se o atrito varia no espaço como no real |
| Parcela das viagens que começam em cada área (só com o E48) | testa os pontos geradores de tráfego |
| Perfil das viagens ao longo do dia (só com o E48) | idem |

O dado de Chicago não tem o horário em que o carro chega ao passageiro, então a **espera não se compara lá**: ela
só se valida em Nova York (camada 2, separada por área). Os horários vêm arredondados a 15 minutos, mas a duração
vem em segundos, e é ela que se usa.

**Quais dados coletar numa cidade nova.** Cada grupo da camada 1 (semáforos, estacionamento, transporte sobre
trilhos, comércio e serviços...) é retirado do modelo, um de cada vez, e mede-se quanto o erro piora no teste
dentro de Nova York (ablação por camada). O resultado é uma lista do que vale a pena coletar, em ordem de ganho,
junto com o custo de coletar. Semáforos são fáceis de coletar; o estacionamento no meio-fio é raro no OSM.

### A ideia em uma frase

O tempo real de uma viagem é o tempo de andar mais o **atrito** da cidade: cada semáforo, parada, conversão e
embarque custa alguns segundos. Se esse atrito for aprendido como função de **características do grafo que
existem em qualquer cidade** (as tags do OpenStreetMap), o mesmo modelo vale para uma cidade sem dado de viagem.

```mermaid
flowchart LR
    subgraph G["Grafo de Manhattan (OSM, versionado)"]
        E["arestas: km, tipo de via,<br/>faixas, mão única, maxspeed"]
        N["nós: semáforo, pare, faixa de<br/>pedestre, grau, conversões"]
        B["fronteira: pontes e túneis<br/>(portões da ilha)"]
        P["meio-fio: estacionamento,<br/>proibido parar, densidade de POI"]
    end
    subgraph T["TLC (viagens reais)"]
        T1["pedido → carro chega<br/>(aceite + aproximação)"]
        T2["carro chega → embarque<br/>(parar e embarcar)"]
        T3["embarque → desembarque<br/>(trip_time, trip_miles)"]
        T4["viagens que cruzam a fronteira"]
    end
    G --> M["Aprendizado<br/>1 tempo de via<br/>2 tempo de parada<br/>3 atraso de aceite<br/>4 fluxo nos portões"]
    T --> M
    M --> V1["Validação em NY<br/>(Manhattan → Brooklyn/Queens)"]
    V1 --> V2["Validação em outra cidade<br/>(Chicago, dado público de TNP)"]
    V2 --> S["Motor: pesos do grafo,<br/>atrasos e portões aprendidos"]
    S --> C["Manhattan 2ª rodada (A–D)<br/>e transferência: Westminster, Cachoeirinha"]
```

### O que o dado permite aprender (e o que não)

A TLC dá quatro tempos por viagem: pedido, chegada do carro, embarque e desembarque, além das zonas (263, sem
GPS), da distância e do tempo da viagem. Isso decompõe a espera que o motor não tinha:

| Componente | Como se mede | Hoje no motor |
| --- | --- | --- |
| Parar e embarcar | `pickup − on_scene`: medido direto, por viagem | não existe |
| Aceite e casamento | parte de `on_scene − request` que não é deslocamento: estimada pelo piso da espera quando há muito carro livre (quantis baixos por zona e hora) | não existe |
| Atrito na via | `trip_time` contra o caminho no grafo: o que sobra depois do tempo de fluxo livre | um fator único (0,283) |
| Fronteira | viagens com origem ou destino fora da ilha, por portão e hora | ilha fechada |

**Limite principal:** sem GPS, não se aprende a velocidade de cada rua, só o **efeito médio de cada tipo de
atrito** (quanto custa um semáforo, uma conversão à esquerda, um km de avenida). É isso que transfere, e é isso
que se quer.

### O método, por partes

**1. Tempo de via: regressão sobre a soma do caminho.** Dado o caminho de uma viagem no grafo, o tempo é uma soma:

  t = Σ km por tipo de via / v(tipo) + n_semáforos × s + n_pare × p + n_conversões_esquerda × c + a

Com o caminho fixo, a fórmula é **linear nos parâmetros** (1/v, s, p, c, a). Ajusta-se por mínimos quadrados com
parâmetros não negativos. Como os novos pesos mudam o caminho mais curto, recalcula-se o caminho e ajusta-se de
novo, até parar de mudar (ponto fixo, em geral 3 a 5 voltas). Exemplo de leitura: "cada semáforo custa 14 s e
cada conversão à esquerda, 9 s". Depois, um **gradient boosting sobre o resíduo** (hora do dia, densidade da zona)
captura o que a fórmula não pega, mas só fica se reduzir o erro na validação, e o termo linear continua sendo a
parte que se transfere.
*Limite:* semáforos se concentram nas áreas densas, onde também há congestionamento, então os efeitos se
confundem. Por isso: regularização e checagem de sinal e ordem de grandeza (um semáforo não pode custar 3 min).

**2. Tempo de parada: modelo condicional.** A distribuição de `pickup − on_scene` por características do local:
tipo de via, se há estacionamento ou proibição de parar, densidade de pontos de interesse e hora. Usa-se uma
regressão quantílica (mediana e p90), porque o que importa para o motor é a distribuição, não a média.

**3. Atraso de aceite: distribuição empírica** do piso da espera, por hora.

**4. Fronteira: portões.** Os portões são as arestas onde o grafo cruza o limite da cidade (pontes e túneis). O
fluxo de carros que entram livres e saem por portão e hora vem das viagens que cruzam a fronteira.

**Semáforo faltando no OSM.** A cobertura das tags varia muito: boa em Manhattan, fraca em Cachoeirinha. Onde a
tag existe, treina-se um **classificador "aqui tem semáforo?"** a partir do grau do nó, do tipo das vias que se
cruzam e da densidade. Ele completa o mapa da cidade nova. É outro aprendizado que se transfere, e o painel
mostra a cobertura real das tags de cada cidade.

### Transferência e a "direção entrópica"

Na cidade nova, o grafo e as tags existem, mas não há viagens. Duas coisas se transferem:

- **Os parâmetros de atrito** (itens 1 a 3): aplicados direto às tags do grafo da cidade nova.
- **O que não tem dado:** de onde saem e para onde vão as viagens, e o fluxo nos portões. Aqui entra a entropia,
  no sentido preciso do **modelo de máxima entropia de Wilson (1967)**. Entre todas as distribuições de viagens
  compatíveis com o que se sabe (quanta gente sai de cada zona, quanto destino há em cada zona, o custo médio de
  viajar), escolhe-se a de maior entropia, a que não supõe nada além disso. O resultado é o modelo gravitacional:

  T_ij = A_i · O_i · B_j · D_j · exp(−β · custo_ij)

  O β (quanto o custo de viagem desencoraja a viagem) **é aprendido em Nova York e levado para a outra cidade**.
  Os custos vêm do grafo com o atrito aprendido. Assim, a simulação da cidade nova segue a tendência mais provável
  dada a estrutura dela, sem inventar padrão.

### Critérios (registrados antes de rodar)

Toda validação é **espacial**: o modelo nunca vê a área em que é testado.

| Teste | Treino → teste | Critério | Controle (tem de ser batido) |
| --- | --- | --- | --- |
| T1 tempo de viagem | dias ímpares → pares, Manhattan | erro mediano ≤ 10% **e** viés nas viagens curtas (< 2 km) dentro de ±10% | fator único (o de hoje) e afim sem tags |
| T2 transferência em NY | Manhattan → Brooklyn e Queens | erro mediano ≤ 15% | os mesmos controles, recalibrados no destino |
| T3 teste lacrado | modelo de Nova York + grafo de Chicago (só camada 1) → simulação → dado oficial de Chicago, uma vez | duração mediana por faixa de distância com erro ≤ 20% em todas as faixas, e viés nas curtas dentro de ±15% | idem, com o fator único e o afim calibrados em Nova York (não em Chicago) |
| T4 tempo de parada | Manhattan → Brooklyn | p90 dentro de ±15% | a mediana global sem condicionar |
| T5 classificador de semáforo | bairros de Manhattan → Brooklyn | precisão e revocação ≥ 0,8 | regra "grau ≥ 4 e via principal" |
| Manhattan A–D | modelo novo, calibrado no regime com folga (fração de carros livres) | os critérios do §16 sem mudar | — |

Se o modelo com tags não bater o afim sem tags em T1 e T2, **as tags não entram**: o ganho não está na
estrutura do grafo, e isso também é um resultado.

### Fases

| Fase | Entrega |
| --- | --- |
| E42 | Camada 1: feições do OSM em cada cruzamento (semáforo, pare, faixa, estacionamento, estações, pontos geradores, distância à fronteira), versionadas à parte da rede (a rede e seu id não mudam). Mesmo código para Manhattan, Westminster, Cachoeirinha e Chicago (a rede de Chicago também é baixada aqui). Relatório de cobertura por cidade. |
| E43 | Decomposição descritiva da TLC: parada, piso da espera, fluxo nos portões. Só relatório, nada decide. |
| E44 | Modelo de tempo de via (ponto fixo + resíduo), tempo de parada e classificador de semáforo. Testes T1, T2, T4 e T5. |
| E45 | Motor: pesos do grafo aprendidos, atraso de aceite, parada no embarque e desembarque, portões abertos. Os testes de teoria (V1–V6) continuam passando com tudo desligado. |
| E46 | Manhattan, segunda rodada (A–D), com calibração no regime com folga. |
| E47 | Teste lacrado T3 (Chicago, uma vez) e aplicação a Westminster e Cachoeirinha. Westminster é conferida contra as velocidades médias oficiais do DfT (CGN05). |
| E48 | Máxima entropia: β aprendido em NY e demanda gravitacional nas cidades sem dado (aprovação separada). |

**Dados novos:** tags do OSM (já vêm com o download da rede). Os tempos da TLC que ainda não são lidos
(`dropoff_datetime`, viagens que cruzam a fronteira). O dado público de corridas de Chicago (Transportation
Network Providers). Opcional: velocidades de trânsito do NYC DOT como checagem independente das velocidades
aprendidas.

**Decisões do usuário (26/11/2026):** Chicago entra como cidade de teste lacrada; a metodologia de três camadas
acima vale para todo o §20; começar por E42 e E43. A leitura de "direção entrópica" como máxima entropia de
Wilson fica para confirmar no E48.

## 21. E44 em detalhe: os três modelos aprendidos em Nova York (APROVADO e rodado em 27/11/2026; resultados em `docs/resultados/e44/relatorio.md`)

O E42 e o E43 terminaram (27/11/2026). A cobertura das feições está em
[`resultados/feicoes/cobertura.md`](resultados/feicoes/cobertura.md) e a decomposição da TLC em
[`resultados/tlc_decomposicao.json`](resultados/tlc_decomposicao.json). Esta seção detalha o E44 antes de qualquer
código. Os critérios T1, T2, T4 e T5 do §20 **não mudam**. Esta seção só acrescenta limites de plausibilidade,
registrados antes de rodar, e a ordem da ablação.

### 21.1 O que a cobertura mudou no plano

**1. O semáforo do OSM é confiável onde há dado; a placa de pare, não.** Em Chicago, 13% dos cruzamentos de 3
ou mais vias têm semáforo no OSM, uns 2.900 cruzamentos. A prefeitura informa cerca de 3.035 cruzamentos
semaforizados ([CDOT](https://www.chicago.gov/city/en/depts/cdot/provdrs/traffic_signals_andstreetlights/svcs/traffic_signals.html)),
e uma auditoria de 2019 conta 2.834. A contagem bate, então os 13% são reais: Chicago é quase toda controlada por
placa. Mas o OSM tem só 5.945 placas de pare para 22 mil cruzamentos, e a maioria dos cruzamentos sem semáforo
de Chicago tem pare. Em Cachoeirinha quase nada está marcado (14 semáforos). Isso confere com a literatura: a
**geometria** das vias do OSM é mais de 80% completa no mundo, e melhor nas cidades densas
([Barrington-Leigh e Millard-Ball, 2017](https://doi.org/10.1371/journal.pone.0180698)). Já os **dispositivos de
controle** "não estão mapeados na maioria dos mapas"
([AGILE 2022](https://agile-giss.copernicus.org/articles/3/22/2022/agile-giss-3-22-2022.pdf)). Usar o pare ou o
preferencial como termo do modelo faria o mesmo modelo valer coisas diferentes em cidades diferentes.
Conferir a contagem de semáforos contra o número oficial é usar um dado de infraestrutura, não de viagem, então
não quebra o lacre da camada 3.

**2. O cruzamento sem semáforo entra pela geometria, não pela tag.** Para resolver o item 1, o termo
`n_pare × p` do §20 vira `n_cruz_sem_semáforo × p`: quantos cruzamentos de 3 ou mais vias o caminho atravessa
sem semáforo. Isso existe em qualquer cidade, porque só depende do grafo. O termo se divide em dois: cruzar uma
via **de hierarquia igual ou maior** (em geral há pare ou preferencial) e seguir pela via principal passando por
uma transversal menor (em geral não para). Isso cobre o pare de Chicago e o *give way* de Westminster sem
depender de nenhuma das duas tags.

**3. A faixa de pedestre sai do modelo.** A cobertura vai de 4% (Cachoeirinha) a 96% (Chicago, com cara de
importação em massa), e a faixa sem semáforo quase não atrasa o carro. Ela mede o esforço dos mapeadores, não a
rua. Fica só no relatório de cobertura.

**4. A conversão que custa é a que cruza o fluxo contrário.** Nos EUA e no Brasil é à esquerda. No Reino Unido
(Westminster), que dirige pela esquerda, é à direita. O termo passa a se chamar `n_conv_cruzando` e o lado vem de
uma tabela por país, não da cidade.

### 21.2 Dados do E44

- **Treino (camadas 1 e 2):** grafo e feições de Manhattan, mais as viagens FHVHV de set/2026 internas a
  Manhattan, em dias úteis sem 07/09.
- **Validação dentro de NY (T2, T4, T5):** as redes de Brooklyn e de Queens ainda não existem. É preciso baixar
  a rede e as feições das duas pelo mesmo código do E42, mais as viagens internas a cada uma (camada 2, NY). Pelo
  tempo que Manhattan e Chicago levaram, isso fica numa fila noturna como a do E42.
- **Chicago:** nada no E44. A rede e as feições já estão baixadas, e o dado de viagens continua lacrado até o E47.

### 21.3 Modelo 1: tempo de viagem pela soma do caminho

**De onde vem a ideia.** [Zhan, Hasan, Ukkusuri e Kamga (2013)](https://doi.org/10.1016/j.trc.2013.04.001)
estimaram tempos de via em Midtown Manhattan a partir de corridas de táxi que só registram origem, destino,
distância e duração. Eles inferem o caminho provável de cada viagem e escolhem os tempos de via que minimizam a
diferença entre o tempo previsto e o observado. O E44 faz a mesma coisa com duas diferenças:

1. em vez de um tempo por rua, que não se transfere, aprende **um custo por tipo de atrito**, que se transfere;
2. a TLC de hoje dá zonas, não coordenadas (a de 2013 dava). Por isso a unidade da regressão é o **par de zonas**.

**Formulação.** Para cada par de zonas (o, d) e período do dia h:

- sorteiam-se K = 20 pares de nós (um nó dentro de o, outro dentro de d);
- calcula-se o caminho mais curto de cada par com os pesos atuais;
- a média das características desses caminhos é o vetor x_odh:
  - km por classe de via;
  - número de semáforos;
  - número de cruzamentos sem semáforo, nos dois tipos do 21.1;
  - número de conversões que cruzam o fluxo contrário.

O alvo y_odh é a média aparada (5% em cada cauda) de `trip_time` das viagens do par no período. O modelo é:

  y_odh = Σ_c km_c / v_c,h + s_h · n_sem + p1_h · n_cruz_igual + p2_h · n_cruz_menor + c_h · n_conv + a_h

Como a média de uma soma linear é a soma das médias, agregar por par de zonas não distorce os parâmetros. Por
isso o alvo é a média aparada, e não a mediana. Os parâmetros saem de **mínimos quadrados com restrição de não
negatividade** ([Lawson e Hanson, 1974](https://doi.org/10.1137/1.9781611971217)), com cada par pesado pelo
número de viagens. Os novos pesos mudam os caminhos mais curtos, então o processo se repete (recalcular caminhos,
reajustar) até os parâmetros mudarem menos de 1% (ponto fixo, limite de 8 voltas).

**Períodos.** São cinco: madrugada (0–6h), manhã (6–10h), meio do dia (10–16h), tarde (16–20h) e noite
(20–24h). O semáforo custa mais quando há fila, e o T3 de Chicago também compara por hora.

**Exemplo de leitura.** "Às 18h, cada semáforo custa 19 s, cada cruzamento de vias iguais 6 s, cada conversão
cruzando o fluxo 8 s, e as avenidas andam a 21 km/h entre cruzamentos." São números de ilustração, não resultado.

**Limites de plausibilidade (registrados antes de rodar).** A teoria de filas do semáforo dá a ordem de grandeza.
O atraso uniforme de Webster, adotado pelo Highway Capacity Manual
([FHWA](https://ops.fhwa.dot.gov/publications/fhwahop08024/chapter3.htm)), é
d = 0,5·C·(1 − g/C)² / (1 − X·g/C).

- Com ciclo C = 90 s, verde g/C = 0,5 e saturação X = 0,8, dá d ≈ 19 s por veículo que chega ao semáforo.
- Em Manhattan, as avenidas têm onda verde, então nem todo semáforo do caminho para o carro, e o custo médio por
  semáforo atravessado deve ficar abaixo disso.

Os parâmetros fora destes intervalos são **sinal de confusão**, não descoberta:

| Parâmetro | Intervalo aceito |
| --- | --- |
| s (semáforo) | 3 a 40 s |
| p1 (cruzamento de vias iguais) | 2 a 20 s |
| p2 (transversal menor) | 0 a 8 s |
| c (conversão cruzando o fluxo) | 0 a 30 s |
| v (velocidade em movimento) | 8 a 60 km/h, com ordem plausível entre as classes |

Se um parâmetro sair do intervalo, ele não é cortado na mão: o grupo de termos que se confunde é fundido (por
exemplo, p1 e p2 num termo só) e isso fica registrado.

**Resíduo.** Um gradient boosting ([Friedman, 2001](https://doi.org/10.1214/aos/1013203451)) sobre o resíduo do
termo linear usa a densidade de pontos de interesse, a distância à fronteira e a hora. Ele só fica se reduzir o
erro do T1. O termo linear é sempre a parte que se transfere. O resíduo só se transfere se passar no T2, porque
uma árvore aprende interações específicas da cidade.

**Controles (têm de ser batidos):**

- o fator único de hoje (0,283);
- o afim sem tags: t = a + b·km, onde km é o comprimento do caminho no grafo;
- só como teto, sem transferência, o estimador por vizinhos de
  [Wang, Tang, Kuo, Kifer e Li (2018)](https://doi.org/10.1145/3293317): a média dos tempos de viagens
  históricas com origem e destino próximos, que nos dados da TLC bateu o Bing Maps em quase 30%. Ele mostra
  quanto do erro é ruído irredutível do dado por zona. Não pode ser usado em outra cidade, porque precisa das
  viagens dela.

**Ablação (diz qual dado vale coletar numa cidade nova).** O modelo é ajustado em seis níveis, cada um somando
uma camada ao anterior:

| Nível | O que entra | Precisa de |
| --- | --- | --- |
| 0 | km do caminho (afim) | grafo |
| 1 | km por classe de via | grafo |
| 2 | cruzamentos e conversões | grafo |
| 3 | semáforos da tag do OSM | tag de semáforo |
| 4 | semáforos da tag, completados pelo classificador (modelo 3) | grafo |
| 5 | resíduo com pontos de interesse | POI do OSM |

O ganho de cada nível no T1 e no T2 é o que ele vale. Os níveis 0 a 2 e o 4 rodam em Cachoeirinha. O nível 3 só
ajuda onde a tag existe.

### 21.4 Modelo 2: tempo de parar e embarcar

**De onde vem a ideia.** [Machado-León, MacKenzie e Goodchild (2024)](https://doi.org/10.1007/s11116-023-10380-6)
modelaram a duração de mais de 6.000 embarques e desembarques no meio-fio em Seattle, com um modelo de duração
(*hazard*). Os fatores significativos foram:

- o número de manobras;
- o local e a hora;
- a gestão do meio-fio: zonas de embarque reservadas aceleram a parada.

Os carros de aplicativo pararam menos tempo que os táxis. Isso dá a lista de características e a expectativa de
sinal de cada uma.

**Formulação.** O alvo é `pickup − on_scene` (p50 0,63 min e p90 2,03 min no E43). A **regressão quantílica**
([Koenker e Bassett, 1978](https://doi.org/10.2307/1913643)) estima a mediana e o p90 condicionais a:

- densidade de comércio, alimentação, hotel e escritório (r250);
- presença de estacionamento e de meio-fio regulado (`parking:*`);
- estação de trilhos a menos de 250 m;
- classe da via predominante na zona;
- hora;
- empresa (a HV0005 tem p90 de 3,15 min contra 2,03 no geral).

A empresa não se transfere. Ela entra só para não contaminar os outros coeficientes, e na aplicação usa-se a
mistura das empresas.

**Limite.** A TLC mede só o embarque. O desembarque não tem carimbo e, pela literatura, é mais curto. O E45 vai
usar a mediana do embarque também no desembarque, como hipótese explícita e marcada no painel.

**Controle (T4):** a mediana e o p90 globais, sem condicionar.

### 21.5 Modelo 3: classificador "aqui tem semáforo?"

**De onde vem a ideia.** [Qu et al. (2024)](https://arxiv.org/abs/2405.13480) mostram que extrair cruzamentos
semaforizados do OSM exige primeiro agrupar os nós de semáforo próximos num cruzamento só. O E42 já faz isso ao
prender o semáforo ao nó mais próximo a até 30 m. O trabalho do
[AGILE 2022](https://agile-giss.copernicus.org/articles/3/22/2022/agile-giss-3-22-2022.pdf) prevê o tipo de
controle de cada aproximação com random forest e gradient boosting, mas a partir de trajetórias de GPS, que uma
cidade sem dado não tem. O E44 faz o mesmo **só com a estrutura do grafo e o uso do solo**. É o caso mais difícil
e o único que transfere.

**Características (nenhuma depende de tag de controle):**

- grau do nó;
- a classe mais alta e a mais baixa entre as vias que se cruzam;
- número de faixas e mão única;
- ângulo entre as vias;
- densidade de pontos de interesse e de pontos de ônibus (r250, r500);
- distância à fronteira.

O ponto de ônibus fica fora numa variante, porque a cobertura dele também varia (9% em Cachoeirinha), e as duas
variantes são comparadas.

**Rótulo:** semáforo da tag do OSM em Manhattan, onde a cobertura é de 77%.

**Teste (T5):** precisão e revocação ≥ 0,8 em Brooklyn, contra a regra "grau ≥ 4 e via principal".

**Checagem independente (não é critério):** a contagem prevista em Chicago contra os 2.834 a 3.035 oficiais.
Isso mede o viés de transferência de uma cidade densa para uma espalhada. Em Manhattan, 77% dos cruzamentos têm
semáforo; em Chicago, 13%. Um classificador que só aprendeu Manhattan vai tender a prever semáforo demais, e é
exatamente isso que se quer ver antes do E47.

**Uso no modelo 1 (nível 4).** Onde há tag, P(semáforo) = 1. Onde não há, P(semáforo) vem do classificador. O
número esperado de semáforos do caminho é a soma das probabilidades.

### 21.6 O que se espera da transferência

O estudo mais próximo
([European Transport Research Review, 2016](https://doi.org/10.1007/s12544-016-0206-8)) treinou tempos de via com
táxis de Viena e transferiu para Linz (mesmo país) e para Lyon (outro país). Dentro do país, a transferência
funcionou bem. Entre países perdeu precisão, mas não muito. Trabalhos mais recentes reforçam a escolha de
características locais e invariantes:

- [GTG (2025)](https://arxiv.org/abs/2502.01107) aprende representações de via a partir da topologia local, que
  se repete entre cidades mesmo quando a rede inteira não se repete.
- A literatura de transferência de tráfego alerta para a **transferência negativa**, quando a cidade de origem é
  diferente demais.

Daí a expectativa, registrada antes de rodar, por ordem de dificuldade:

1. Brooklyn e Queens: mesmo país e mesma cidade;
2. Chicago: mesmo país, outra estrutura;
3. Westminster: outro país e outra regra de mão;
4. Cachoeirinha: outro país e quase sem tags.

Se Chicago falhar no T3 e o nível 2 (só geometria) for tão bom quanto o 4, o resultado diz que o semáforo não é o
que diferencia as cidades.

### 21.7 Etapas

| Etapa | Entrega |
| --- | --- |
| E44a | Fila noturna: rede e feições de Brooklyn e Queens (mesmo código do E42) e extração das viagens internas a cada uma. |
| E44b | Características de caminho (cruzamentos dos dois tipos, conversões pelo lado da mão, semáforos) com testes unitários em grafos pequenos feitos à mão. |
| E44c | Modelo 1: pares de zonas, ponto fixo, os seis níveis da ablação, T1 e T2, limites de plausibilidade. |
| E44d | Modelos 2 e 3: T4 e T5, checagem da contagem de Chicago. |
| E44e | Relatório em `docs/resultados/` e aba "Friction" no painel, com os parâmetros aprendidos por período e a tabela da ablação. |

Nada disso toca o motor. O motor só muda no E45.

### 21.8 Referências

- Barrington-Leigh, C. e Millard-Ball, A. (2017). The world's user-generated road map is more than 80% complete.
  *PLoS ONE* 12(8): e0180698. [doi](https://doi.org/10.1371/journal.pone.0180698)
- Friedman, J. H. (2001). Greedy function approximation: a gradient boosting machine. *Annals of Statistics*
  29(5). [doi](https://doi.org/10.1214/aos/1013203451)
- Koenker, R. e Bassett, G. (1978). Regression quantiles. *Econometrica* 46(1). [doi](https://doi.org/10.2307/1913643)
- Lawson, C. L. e Hanson, R. J. (1974; reed. SIAM 1995). *Solving Least Squares Problems*. [doi](https://doi.org/10.1137/1.9781611971217)
- Machado-León, J. L., MacKenzie, D. e Goodchild, A. (2024). Modelo de duração (*hazard*) do tempo de parada para
  embarque e desembarque no meio-fio, Seattle. *Transportation* 51(5). [doi](https://doi.org/10.1007/s11116-023-10380-6)
- Qu, A., Valiveru, A., Tang, C., Jayawardana, V., Freydt, B. e Wu, C. (2024). What is a typical signalized
  intersection in a city? A pipeline for intersection data imputation from OpenStreetMap. [arXiv:2405.13480](https://arxiv.org/abs/2405.13480)
- Wang, H., Tang, X., Kuo, Y.-H., Kifer, D. e Li, Z. (2018). A simple baseline for travel time estimation using
  large-scale trip data. *ACM TIST* 10(2). [doi](https://doi.org/10.1145/3293317)
- Wilson, A. G. (1967). A statistical theory of spatial distribution models. *Transportation Research* 1(3).
- Zhan, X., Hasan, S., Ukkusuri, S. V. e Kamga, C. (2013). Urban link travel time estimation using large-scale
  taxi data with partial information. *Transportation Research Part C* 33. [doi](https://doi.org/10.1016/j.trc.2013.04.001)
- Previsão de tipo de controle em cruzamentos com trajetórias e OSM. *AGILE GIScience Series* 3, 22 (2022).
  [pdf](https://agile-giss.copernicus.org/articles/3/22/2022/agile-giss-3-22-2022.pdf)
- Transferência de tempos de via entre cidades (Viena → Linz e Lyon). *European Transport Research Review* (2016).
  [doi](https://doi.org/10.1007/s12544-016-0206-8)
- GTG: Generalizable Trajectory Generation Model for Urban Mobility (2025). [arXiv:2502.01107](https://arxiv.org/abs/2502.01107)
- FHWA, Signal Timing Manual, cap. 3 (atraso de controle do HCM). [link](https://ops.fhwa.dot.gov/publications/fhwahop08024/chapter3.htm)

**Decisões do usuário (27/11/2026):** aprovados os três pontos (as mudanças do 21.1, a fila do E44a e os
limites do 21.3), e o E44 roda inteiro em ciclos de código, teste unitário e execução. Duas ressalvas:

- **O cruzamento sem semáforo é comportamento cultural.** Quanto custa parar num cruzamento sem semáforo
  (respeito ao pare, à preferencial, à faixa) muda de lugar para lugar. Então p1 e p2 aprendidos em Nova York
  **não são um parâmetro universal**. Cada cidade nova precisa de uma investigação própria: como coletar essa
  informação bem coletada. No E47, p1 e p2 aparecem separados no relatório, para se ver quanto do erro em cada
  cidade vem deles.
- **O semáforo pode ser identificado por satélite.** Imagem de satélite ou de rua mostra a faixa de pedestre e o
  semáforo, e a faixa ao lado do semáforo confirma o ponto. A literatura já faz isso com imagens de rua
  (detecção de semáforos e placas para completar o OSM). É o caminho para as cidades com tags fracas como
  Cachoeirinha. Fica registrado como fase futura de coleta, não entra no E44. No E44, o classificador por desenho
  das ruas e uso do solo é o que completa o mapa.

## 22. Depois do E44: os quatro passos (APROVADO em 27/11/2026; C, D e A rodados e falharam, B espera o token do Mapillary; resultados no fim de `docs/resultados/e44/relatorio.md`)

O E44 terminou com um teste passando (T1) e três falhando (T2, T4, T5). Os resultados estão em
`docs/resultados/e44/relatorio.md`. Cada passo abaixo ataca uma das falhas. Os critérios ficam registrados aqui,
antes de rodar, como no §20. A camada 3 (as viagens de Chicago) continua lacrada.

**Ordem**, da mais barata para a que depende de dado novo:

1. passo C (taxa de base);
2. passo D (embarque);
3. passo A (escala local);
4. passo B (semáforo por imagem).

C e D usam só o que já está em disco. A e B precisam de decisões do usuário, listadas em 22.6.

### 22.1 Passo A: forma de Nova York, escala local (responde ao T2)

**O problema.** Os custos de Manhattan, aplicados em Brooklyn e Queens, superestimam as viagens curtas em 16% a 35%.
A forma do modelo se transfere: o nível 3f é o melhor aprendido no destino. A escala não se transfere.

**A ideia.** Separar o que se transfere do que é local:

- **a forma vem de Nova York:** as razões entre as classes de via e o custo do semáforo em segundos-equivalentes de
  arterial;
- **a escala vem de uma medida pública de velocidade da própria cidade:** não são viagens, então não é a camada 2.

**Fontes de escala, por cidade.** Todas são públicas e nenhuma é registro de viagem.

| Cidade | Fonte | O que mede | Classe de via coberta |
| --- | --- | --- | --- |
| Nova York (Manhattan, Brooklyn, Queens) | [DOT Traffic Speeds NBE](https://data.cityofnewyork.us/Transportation/DOT-Traffic-Speeds-NBE/i4gi-tjb9) (NYC DOT) | velocidade média de trecho, por leitores de E-ZPass | principalmente expressas e arteriais principais |
| Chicago | [Chicago Traffic Tracker, congestion by segment](https://catalog.data.gov/dataset/chicago-traffic-tracker-historical-congestion-estimates-by-segment-2018-current) (CDOT) | velocidade estimada pelo GPS dos ônibus da CTA | cerca de 300 milhas de arteriais principais |
| Westminster | [DfT CGN05](https://www.gov.uk/government/statistical-data-sets/average-speed-and-delay-on-local-a-roads-cgn05) (tabela por autoridade local) | velocidade média nas vias "A" locais | arterial (A roads) |
| Cachoeirinha | sem medida pública conhecida | limite legal por classe do CTB (art. 61: arterial 60, coletora 40, local 30 km/h) | todas, mas é limite e não velocidade |

**O modelo de escala.** Para cada período p:

```
r_p      = v_oficial(cidade, arterial, p) / v_oficial(Manhattan, arterial, p)
custo_p  = custo_Manhattan,p / r_p       (segundos por km de cada classe e segundos por semáforo)
```

Duas variantes, decididas pelo teste e não pela preferência:

- **A1:** o fixo por viagem (2,2 a 2,9 min) fica o de Manhattan;
- **A2:** o fixo também é dividido por r_p.

Onde só existe o limite legal (Cachoeirinha), a razão "velocidade real ÷ limite" por classe é aprendida em Nova
York. Essa transferência é a mais fraca do plano e é marcada assim no relatório.

**Teste T2b**, registrado agora:

| | |
| --- | --- |
| Pergunta | numa cidade sem viagens, só com a velocidade oficial, o modelo acerta? |
| Treino → teste | custos de Manhattan + velocidade NYC DOT do destino → dias pares de Brooklyn e Queens |
| Critério | erro mediano ≤ 15% e viés nas curtas dentro de ±10%, em pelo menos 4 dos 5 períodos em cada destino |
| Controle (tem de ser batido) | o fator único de Manhattan, escalado pela mesma r_p (a mesma informação, sem a forma) |
| Teto (só reportado) | o fator único recalibrado nas viagens do destino, o controle do T2 original |

O controle do T2 original usava as viagens do destino, coisa que uma cidade sem dados não tem. Por isso o T2b muda
o controle, e o T2 original continua no relatório como falhou. Se a cobertura do NYC DOT nas arteriais de Brooklyn
e Queens for fraca demais, r_p sai das expressas. A cobertura por classe vai no relatório antes do resultado.

**Literatura.** Transferir a forma e calibrar a escala com uma medida local é o caminho dos trabalhos de
transferência de tempo de via, como a ETRR 2016 (Viena → Linz e Lyon). A transferência negativa, quando a cidade
de origem é diferente demais, é o risco que esse desenho tenta conter.

### 22.2 Passo B: semáforo por imagem (responde ao T5)

**O problema.** O desenho das ruas e o uso do solo não dizem onde há semáforo fora de Manhattan. A tag do OSM é
confiável onde existe: a de Chicago bate com a contagem oficial.

**A ideia (ressalva do usuário, §21).** Observar o semáforo em vez de prevê-lo, e confirmar o ponto com a faixa
de pedestre:

- **B1, imagem de rua (primeiro):** o [Mapillary](https://www.mapillary.com/developer/api-documentation) publica
  "map features" de semáforo. São pontos triangulados por detecção automática em pelo menos três fotos, com
  licença aberta (CC-BY-SA) e cobertura mundial, que varia por cidade. A consulta é por caixa pequena, e uma
  cidade inteira sai pelo SDK em ladrilhos. Um semáforo do Mapillary a até 25 m de um cruzamento marca o
  cruzamento.
- **B2, satélite (depois, só se B1 não cobrir):** classificar faixa de pedestre em recorte de satélite em torno de
  cada cruzamento. [Berriel et al. (2017)](https://arxiv.org/abs/1706.09302) treinaram com rótulos do próprio OSM
  e chegaram a 97% de acurácia em mais de 240 mil imagens de 20 cidades em 3 continentes, com modelos publicados.
  A faixa sozinha não é semáforo. Ela entra como confirmação: semáforo = (Mapillary ou tag) e faixa.

**Teste T5b**, registrado agora:

| | |
| --- | --- |
| Pergunta | a imagem de rua acha os semáforos que o OSM já conhece, sem ter sido treinada nele? |
| Teste | cruzamentos de Brooklyn e Queens, contra a tag do OSM (51% e 21% de cobertura) |
| Critério | precisão e revocação ≥ 0,8 nos cruzamentos com foto a até 25 m |
| Também reportado | fração de cruzamentos com foto, por cidade (sem foto, não há medida) |
| Checagem | contagem em Chicago contra o oficial do CDOT (2.834 a 3.035); Cachoeirinha: quantos semáforos o Mapillary acrescenta às 9 tags |

A precisão contra a tag é uma cota inferior, porque a tag também tem falta, e o relatório diz isso. A amostra de
falsos positivos é conferida à mão (50 casos, com a foto).

### 22.3 Passo C: corrigir a taxa de base do classificador (responde ao T5, sem dado novo)

**O problema.** Em Manhattan, 77% dos cruzamentos têm semáforo. O classificador carrega essa taxa para cidades com
13% a 21% e prevê sinal demais.

**O método.** [Saerens, Latinne e Decaestecker (2002)](https://doi.org/10.1162/089976602753284446) estimam a nova
taxa de base **sem rótulos** do destino, por EM:

1. comece com π = 0,77 (Manhattan);
2. reescale cada probabilidade por π_novo / π_treino na classe positiva e por (1 − π_novo) / (1 − π_treino) na
   negativa, e normalize;
3. π_novo = média das probabilidades reescaladas;
4. repita até convergir.

Sai a taxa estimada e as probabilidades corrigidas. Como alternativa, a estimativa por matriz de confusão
(BBSE; Lipton, Wang e Smola, 2018) usa as dobras de Manhattan. O EM supõe que só a taxa muda: que um cruzamento
com sinal em Chicago "parece" um de Manhattan. Se essa suposição falhar, o teste mostra.

**Teste C**, registrado agora:

| | |
| --- | --- |
| Pergunta | o EM recupera a fração de semáforos de cada cidade sem ver as tags? |
| Critério 1 | fração estimada a ±25% (relativo) da fração da tag em Brooklyn e Queens, e da oficial em Chicago |
| Critério 2 | T5 refeito em Brooklyn com as probabilidades corrigidas: precisão e revocação ≥ 0,8 |
| Controle | a regra "grau ≥ 4 e arterial" (F1 0,53 em Brooklyn) |

Se só o critério 1 passar, a correção serve para **contar** semáforos (o nível 4 do modelo 1 usa a soma das
probabilidades), mas não para **localizá-los**.

### 22.4 Passo D: embarque por empresa (responde ao T4)

**O problema.** 14% dos embarques da Uber duram exatamente 120 a 122 s, e 7% duram 0 s. A Lyft não tem esse pico,
e o p90 do modelo quantílico fica 12,8% acima do real.

**Primeiro, o diagnóstico.** A Lyft também cobra espera depois de 2 min
([anúncio de 2023](https://techcrunch.com/2023/02/17/lyft-is-charging-riders-wait-time-fees-but-drivers-arent-reaping-the-rewards/)),
e mesmo assim não tem pico. Então o pico da Uber pode ser **carimbo** (como a Uber registra `on_scene_datetime`)
e não comportamento. As duas hipóteses deixam rastros diferentes:

| Se for… | o que se espera ver |
| --- | --- |
| comportamento (o passageiro corre para não pagar) | massa acumulada **antes** de 120 s, que cresce perto do limite e varia com o local e a hora |
| carimbo | um átomo **exato** em 120–122 s, sem rampa antes, com fração estável em todas as zonas e horas |

O diagnóstico usa o histograma por segundo de 0 a 300 s, por empresa, zona e hora, e roda antes do modelo. Se for
carimbo, os embarques no átomo (e os de 0 s) são tratados como **censurados**: sabe-se só que o embarque durou até
2 min. Aí o modelo usa só a Lyft, ou um ajuste para censura, e não o quantil cru.

**O modelo.** Uma mistura por empresa:

- P(átomo em 0), P(átomo em 120 s) e uma parte contínua;
- a parte contínua sai da regressão quantílica do E44 (mediana, p75, p90), por zona e período;
- os átomos dependem só da empresa e do período.

O simulador sorteia dessa mistura. A regra de cobrança da plataforma simulada vira parâmetro de cenário.

**Teste T4b**, registrado agora:

| | |
| --- | --- |
| Pergunta | por empresa, o local melhora a previsão do embarque em Brooklyn? |
| Critério | por empresa, p50 e p90 por zona com erro ≤ 15% e menor que o do controle, em Brooklyn sem reajuste |
| Controle | o quantil global de Manhattan **da mesma empresa** |
| Também reportado | o diagnóstico carimbo × comportamento, com os histogramas |

Se o p90 da Uber for dominado pelo átomo, o p90 dela é constante e nenhum modelo de local ganha do controle. Nesse
caso, o resultado esperado e honesto é que o local explica a Lyft e a mediana, e a cauda da Uber é regra.

### 22.5 Etapas

| Etapa | Entrega | Dado novo |
| --- | --- | --- |
| E44f | Passo C: EM de Saerens, BBSE, teste C; testes unitários com taxa de base conhecida em dado sintético | não |
| E44g | Passo D: diagnóstico do pico, mistura por empresa, T4b | não |
| E44h | Passo A: download das velocidades NYC DOT (setembro de 2026), casamento trecho → arestas, r_p, T2b; depois as fontes de Chicago, Westminster e Cachoeirinha, só para preparar o E47 (sem olhar as viagens de Chicago) | sim |
| E44i | Passo B1: semáforos do Mapillary por ladrilho, casamento a 25 m, T5b, amostra conferida à mão | sim, com token |
| E44j | Relatório, aba Friction atualizada, decisão do que o motor recebe no E45 | não |

O ciclo é o mesmo do E44: código, teste unitário, execução e verificação, um passo por vez. O motor só muda no E45.

### 22.6 Decisões que dependem do usuário

1. **Velocidade oficial como "camada 1b".** É dado público sem viagens, mas não existe em toda cidade (Cachoeirinha
   não tem). A proposta é aceitá-la como camada 1b, usada só onde existe, com o limite legal como reserva. Isso não
   mistura a camada 2 nem a 3.
2. **Token do Mapillary.** A API pede um token de cliente, gratuito, de uma conta de desenvolvedor. A conta tem de
   ser do usuário. O token fica em `.env` e nunca é versionado.
3. **Satélite (B2).** Imagem de satélite tem termos de uso que restringem aprendizado de máquina em alguns
   provedores. Só entra se B1 não cobrir, e com a fonte escolhida junto com o usuário.

### 22.7 Referências novas

- Saerens, M., Latinne, P. e Decaestecker, C. (2002). Adjusting the outputs of a classifier to new a priori
  probabilities: a simple procedure. *Neural Computation* 14(1), 21–41. [doi](https://doi.org/10.1162/089976602753284446)
- Lipton, Z., Wang, Y.-X. e Smola, A. (2018). Detecting and correcting for label shift with black box predictors.
  *ICML*. [arXiv:1802.03916](https://arxiv.org/abs/1802.03916)
- Berriel, R. F., Lopes, A. T., de Souza, A. F. e Oliveira-Santos, T. (2017). Deep learning-based large-scale
  automatic satellite crosswalk classification. *IEEE Geoscience and Remote Sensing Letters* 14(9).
  [arXiv:1706.09302](https://arxiv.org/abs/1706.09302)
- Mapillary, API de map features (pontos triangulados por detecção em imagens de rua).
  [documentação](https://www.mapillary.com/developer/api-documentation)
- NYC DOT, Traffic Speeds NBE. [NYC Open Data](https://data.cityofnewyork.us/Transportation/DOT-Traffic-Speeds-NBE/i4gi-tjb9)
- City of Chicago, Chicago Traffic Tracker, Historical Congestion Estimates by Segment.
  [data.gov](https://catalog.data.gov/dataset/chicago-traffic-tracker-historical-congestion-estimates-by-segment-2018-current)
- Department for Transport, Average speed and delay on local "A" roads (CGN05).
  [gov.uk](https://www.gov.uk/government/statistical-data-sets/average-speed-and-delay-on-local-a-roads-cgn05)

## 23. Atrito que depende da densidade da zona, testado deixando um distrito de fora (E44k; APROVADO em 27/11/2026; rodado: Queens passa, Brooklyn falha, **falha**; resultados no fim de `docs/resultados/e44/relatorio.md`)

### 23.1 Por que

O T2 e o T2b falharam do mesmo jeito. O modelo de Manhattan erra para mais nas viagens curtas de Brooklyn e Queens
(+16 a +35%), e uma escala única de velocidade conserta as curtas, mas estraga as longas. A diferença está no que
pesa nas curtas: o tempo fixo por viagem e o custo por cruzamento. A hipótese é que os dois dependem da atividade
urbana em volta: fila dupla, pedestre, carga e descarga, procura do passageiro. A velocidade de cruzeiro da via
seria a mesma.

### 23.2 O índice de densidade (camada 1, sem viagens)

Antes de registrar, olhou-se só a camada 1 dos três distritos:

| Distrito | zonas | atividade, log(1 + POIs em 250 m), p10 / p50 / p90 | cruzamentos em 250 m, log, p10 / p50 / p90 |
| --- | --- | --- | --- |
| Manhattan | 65 | 2,50 / 4,13 / 5,02 | 2,28 / 2,56 / 3,01 |
| Brooklyn | 61 | 1,04 / 3,02 / 3,97 | 2,26 / 2,58 / 2,88 |
| Queens | 69 | 0,95 / 2,08 / 3,24 | 2,42 / 2,72 / 2,87 |

A densidade de cruzamentos quase não muda entre os distritos (Queens tem até mais), então não explica nada. O
índice registrado é **um só**:

- **atividade da zona** z = log(1 + média, nos cruzamentos da zona, do número de comércios, restaurantes e
  escritórios do OSM num raio de 250 m);
- a escala vem só dos distritos de treino: u = (z − p10) / (p90 − p10) das zonas de treino. Assim u = 0 é uma
  zona pouco ativa e u = 1 uma muito ativa;
- numa viagem, ū é a média de u na origem e no destino. O caminho atravessa zonas no meio, e esse efeito fica
  de fora: é uma aproximação.

Na dobra que deixa Manhattan de fora, a zona mediana de Manhattan fica acima do p90 de Brooklyn. Essa dobra é
**extrapolação** e só é reportada. A decisão vem das dobras de Brooklyn e de Queens.

### 23.3 O modelo (nível 3d)

É o nível 3f (semáforo pela tag, os dois cruzamentos sem semáforo fundidos), com três termos interpolados entre
u = 0 e u = 1:

    t = Σ_c km_c · ritmo_c + n_sem · s(ū) + n_cruz · p(ū) + n_conv · c + a(ū)
    s(ū) = s₀ (1 − ū) + s₁ ū,   p(ū) = p₀ (1 − ū) + p₁ ū,   a(ū) = a₀ (1 − ū) + a₁ ū

- **Linear nos parâmetros com o caminho fixo.** Continua o mesmo ajuste do §21.3: BVLS ponderado pelo número de
  viagens (limitado a 500), com ponto fixo de rotas, os dois pontos de partida e no máximo 8 voltas.
- **Escrito pelos extremos.** s₀, s₁, p₀ e p₁ ficam ≥ 0, o que garante custo não negativo em toda a faixa de
  treino. Fora da faixa (u < 0 ou u > 1), a previsão usa o custo com piso zero. O fixo a pode ser de qualquer sinal.
- **Ritmo por classe e conversão iguais em todos os distritos.** É a hipótese em teste: a via não muda, muda o
  entorno.
- **Rota.** Cada distrito é roteado com os custos no ū médio das suas zonas. É uma aproximação, porque a rota
  de cada viagem usaria o ū dela.
- **Ajuste.** Os dois distritos de treino entram juntos (dias ímpares), por período. O teste é nos dias pares do
  distrito deixado de fora, que nunca entra no ajuste.

### 23.4 Controles e critério (registrados antes de rodar)

| Papel | Modelo |
| --- | --- |
| Modelo | 3d, ajustado nos dois distritos de treino |
| Controle 1, sem densidade | 3f ajustado nos mesmos dois distritos juntos. Isola o efeito da densidade do simples efeito de treinar em mais lugares |
| Controle 2, sem viagens do destino | fator único sobre o fluxo livre do OSM, com f = mediana nas células dos dois distritos de treino |
| Referência (só reportada) | 3f só de Manhattan (o T2 original) |
| Teto (só reportado) | fator único recalibrado nas viagens do destino (o controle do T2 original) |

**Critério, por distrito deixado de fora:** em pelo menos 4 dos 5 períodos, o 3d precisa ter:

- erro mediano ≤ 15%;
- viés nas curtas (< 2 km) dentro de ±10%;
- erro mediano menor que o dos dois controles no mesmo período.

**Passa** se Brooklyn **e** Queens passarem. A plausibilidade de s, p e a nos extremos (limites do §21.3) é
conferida e reportada, mas não decide.

Se passar, o 3d é o candidato para o E47: a atividade de Chicago sai da camada 1 de Chicago, sem viagens. Mas o
risco do cruzamento cultural do §21 fica escrito: se o OSM de Chicago marca menos POIs que o de Nova York, ū sai
baixo demais e o modelo prevê viagens rápidas demais. Antes do E47, é preciso comparar a contagem de POIs com
uma fonte oficial de estabelecimentos (licenças comerciais de Chicago), sem olhar viagens.

Se falhar, a densidade de atividade não é a variável que falta. A próxima candidata é a oferta de meio-fio e de
estacionamento, que hoje tem cobertura fraca no OSM.

```mermaid
flowchart LR
  L1["camada 1: POIs do OSM<br/>por zona"] --> U["índice ū<br/>(escala do treino)"]
  T["viagens TLC, dias ímpares<br/>de 2 distritos"] --> FIT["ajuste 3d<br/>ponto fixo + BVLS"]
  U --> FIT
  FIT --> PRED["previsão no distrito<br/>deixado de fora"]
  U --> PRED
  PRED --> CMP{"4 de 5 períodos:<br/>≤ 15%, curtas ±10%,<br/>bate os 2 controles"}
  C1["controle 1: 3f conjunto"] --> CMP
  C2["controle 2: fator único<br/>do treino"] --> CMP
```

| Fase | Entrega | Usa viagens de Chicago? |
| --- | --- | --- |
| E44k | índice de atividade, nível 3d, três dobras, controles, relatório | não |

## 24. Ferramentas novas: pesquisa no Hugging Face e onde cada uma entra (APROVADO em 27/11/2026; pesquisa de 27/11/2026)

### 24.1 O que se procurou e o que se achou

A pergunta foi: que modelo ou dado aberto recente ajuda nos pontos onde o E44 falhou? Esses pontos são o
semáforo (T5 e passo C), a transferência do tempo de viagem (T2, T2b e §23) e, mais adiante, a demanda (E39).
A regra das camadas não muda. Um modelo pré-treinado é uma ferramenta, não um dado. O que ele produz numa cidade
(por exemplo, semáforos detectados) é camada 1 quando vem de imagens ou de cadastros públicos sem viagens.

| # | Ferramenta | O que é | Licença (a conferir no cartão) | Onde entra | Prioridade |
| --- | --- | --- | --- | --- | --- |
| 1 | **Overture Places** | 64 milhões ou mais de lugares (Meta, Microsoft, Foursquare), sem dados do OSM, em Parquet no AWS e no Azure, mensal | CDLA-Permissive-2.0 e Apache-2.0 pelo guia do Overture; o Earth Engine lista ODbL | conferir o índice de atividade do §23 entre cidades | **1** |
| 2 | **OWLv2**, **Grounding DINO**, **Florence-2** | detectores de vocabulário aberto: acham "traffic light" numa foto sem treino específico | Apache-2.0 e MIT | detectar semáforo onde o Mapillary não cobre; conferir o Mapillary | 3 |
| 3 | **SAM 3** (Meta, nov/2025) | segmentação por conceito em texto, em imagem e vídeo | licença própria, acesso controlado (há pedidos negados) | igual ao 2, se o acesso sair | 4 |
| 4 | **Autoware YOLOX** e **YOLO no LISA** | detectores treinados só para semáforo | a conferir (Autoware é Apache) | igual ao 2, mais rápidos; feitos para a câmera do carro, fracos em semáforo pequeno e distante | 3 |
| 5 | **Chronos-2** (Amazon) | modelo pronto de séries temporais, multivariado, com covariáveis passadas e futuras | Apache-2.0 | comparação para o gerador de demanda do E39 | 5 (fora do E44) |
| 6 | **SatCLIP** (Microsoft) | vetor por coordenada aprendido de imagens Sentinel-2 | MIT, "uso de pesquisa" | não entra: o cartão diz que não serve para escala fina, e a nossa escala é quarteirão e zona | descartado |
| 7 | Previsão de tempo de viagem com redes neurais em grafos (Google Maps 2021, Baidu DuETA 2022) | modelos industriais que somam o tempo por trecho de via | não há modelo aberto no Hugging Face | referência apenas: precisam de GPS por trecho, e a TLC dá só o par de zonas | referência |

O Mapillary (§22.2, passo B) continua sendo o primeiro caminho para o semáforo. Ele já entrega o semáforo como
um ponto triangulado de várias imagens, e os detectores 2 a 4 só fazem sentido onde esses pontos faltam.

### 24.2 Passo E (E44l): conferir o índice de atividade com o Overture

**Problema.** O índice do §23 conta comércios, restaurantes e escritórios do OSM. Se o OSM de uma cidade é menos
completo, o índice sai baixo. Aí o modelo vê a cidade como "pouco ativa" e prevê viagens rápidas demais. É o
risco do cruzamento cultural do §21, agora no índice.

**Método.**

1. Baixar o Overture Places só dentro do retângulo de cada cidade: Manhattan, Brooklyn, Queens, Chicago,
   Westminster e Cachoeirinha. A leitura é por filtro de coordenadas no Parquet, sem baixar o mundo.
2. Mapear as categorias do Overture para as três do índice (comércio, alimentação, escritório) por uma tabela
   fixa, escrita antes de olhar os números.
3. Calcular a mesma atividade por zona com as duas fontes, z_OSM e z_Overture, e a razão de completude por
   cidade, k = mediana(contagem OSM / contagem Overture).

**Teste T6, registrado agora.** O índice do OSM transfere se:

- a correlação entre z_OSM e z_Overture nas zonas de Nova York for ≥ 0,8;
- a razão k de cada cidade de destino ficar a ±25% da de Nova York.

Se k sair de fora, há duas saídas, e as duas são reportadas:

- (a) recalcular o índice com o Overture em todas as cidades, mudando a fonte e não o modelo. Isso refaz o
  §23 com o Overture, e o 3d é reajustado com o mesmo protocolo;
- (b) corrigir o OSM do destino por k.

Nenhuma viagem de Chicago é usada. O Overture não tem dado de viagem, então fica na camada 1.

**Depende de:** o resultado do §23. Se o 3d falhar, o T6 ainda vale como diagnóstico da camada 1 para o E47,
mas perde urgência.

**Detalhes do T6, fixados em 27/11/2026 antes de qualquer contagem.** Só se olharam os nomes da taxonomia do
Overture, não as contagens.

- **Versão e filtros.** Overture Places `2026-11-18.0`. Entram só os lugares com `confidence ≥ 0,5` e
  `operating_status` igual a `open` ou vazio. A área é o retângulo dos cruzamentos da rede com folga de 0,5 km,
  a mesma das feições do OSM.
- **Tabela de categorias** (`taxonomy.hierarchy`, nível 1 / nível 2), espelhando as tags do E42:

  | Índice | OSM (E42) | Overture |
  | --- | --- | --- |
  | comércio | `shop=*` | `shopping` (todos os subníveis) + `lifestyle_services / personal_or_beauty_service` (no OSM, cabeleireiro e salão são `shop`) |
  | alimentação | `amenity` = restaurant, cafe, bar, fast_food, pub | `food_and_drink` (todos: restaurant, casual_eatery, alcoholic_beverage_venue, non_alcoholic_beverage_venue) |
  | escritório | `office=*` | `services_and_business` com subnível corporate_or_business_office, financial_service, legal_service, professional_service, real_estate_service, media_service, design_service, technical_service, b2b_service ou telecommunications_service, mais o nível 1 `real_estate_service` |

- **Contagem.** É a mesma do índice: lugares das três categorias num raio de 250 m de cada cruzamento.
- **Correlação.** É a de Pearson entre z_OSM e z_Overture nas zonas da TLC dos três distritos juntos (195
  zonas), com z = log(1 + média da contagem nos cruzamentos da zona). Também se reporta por distrito.
- **Razão de completude k,** no nível do cruzamento, para não depender de zonas que só Nova York tem:
  k = mediana, nos cruzamentos com pelo menos 10 lugares do Overture em 250 m, de (contagem OSM / contagem
  Overture). O k de Nova York junta os três distritos. Passa a cidade de destino com |k_cidade / k_NY − 1| ≤ 0,25.
- **Destinos:** Chicago, Westminster e Cachoeirinha. Cada um é julgado à parte, e o T6 passa no destino que
  passar.

### 24.3 Passo F (E44m): detector de semáforo em imagem de rua, só onde o Mapillary não cobre

**Quando roda.** Depois do passo B, e só se a cobertura de semáforos do Mapillary numa cidade de destino for
menor que 70% dos cruzamentos com imagem a até 30 m. Cachoeirinha é a candidata provável.

**Método.**

1. Para cada cruzamento, baixar as imagens do Mapillary a até 30 m, com o mesmo token do passo B.
2. Rodar o detector. A ordem é OWLv2, por ser o mais simples e de licença permissiva, e depois o YOLO de
   semáforo. Grounding DINO e Florence-2 ficam de reserva. O SAM 3 entra só se o acesso for concedido.
3. Juntar por cruzamento: P(semáforo) = fração das imagens do cruzamento com detecção acima do limiar. Dá uma
   probabilidade por nó, no mesmo formato do classificador do E44, e ela entra no nível 4f sem mudar o modelo.

**Teste T5c, registrado agora.** O mesmo critério do T5:

- calibração do limiar em bairros de Manhattan, com a tag do OSM como verdade;
- aplicação em Brooklyn sem reajuste;
- precisão e revocação ≥ 0,8, batendo a regra "grau ≥ 4 e via principal" e o próprio Mapillary nos
  cruzamentos onde ele existe.

**Custo e limites.** Cerca de 5 imagens por cruzamento. Em Manhattan são uns 4 mil cruzamentos, perto de 20
mil imagens. Na CPU, o OWLv2 leva alguns segundos por imagem: algumas horas por cidade, aceitável, e com GPU
cai muito. As imagens do Mapillary são CC-BY-SA; o projeto guarda só a probabilidade por nó e a atribuição,
não as imagens. O detector foi treinado em fotos da internet e o YOLO em câmera de carro. Nenhum dos dois foi
feito para imagem de celular em ângulo variado, e é por isso que o T5c existe.

### 24.4 Passo G (fora do E44, junto do E39): Chronos-2 como comparação do gerador de demanda

O gerador de demanda do E39 (processo de Cox log-gaussiano) foi feito para simular, não para prever, e tem de
continuar assim. O Chronos-2 entra só como **comparação de previsão**, não como gerador. A comparação:

- prever as chegadas por zona e hora numa semana de teste da TLC, a partir das semanas anteriores;
- covariáveis conhecidas: hora, dia da semana, feriado;
- medir o erro do Chronos-2 contra a média do processo de Cox ajustado.

Se o Chronos-2 for muito melhor, o Cox está perdendo estrutura da série (por exemplo, a dependência entre
zonas vizinhas), e isso vira proposta para o E39. É uma checagem de modelo, não muda o motor.

**Prioridade baixa:** só depois do E45.

### 24.5 Ordem e o que depende do usuário

| Fase | Entrega | Depende de | Usa viagens de Chicago? |
| --- | --- | --- | --- |
| E44k | §23, rodado (falha) | — | não |
| E44l | passo E, Overture e T6 | resultado do §23; aprovação deste § | não |
| E44i | passo B, Mapillary (§22.2) | **token do usuário** | não |
| E44m | passo F, detector e T5c | passo B; cobertura < 70% em algum destino | não |
| E44j | relatório, aba Friction, decisão do E45 | os passos acima | não |
| E39b | passo G, Chronos-2 contra o Cox | E45 concluído | não |

Decisões do usuário:

1. Aprovar este §.
2. Licença do Overture: o projeto guarda só contagens agregadas por zona, nunca os registros. Isso deve caber
   tanto em CDLA quanto em ODbL, mas a atribuição vai no relatório.
3. SAM 3: pedir acesso com a conta do usuário, ou ficar com os modelos de licença aberta. A proposta é ficar
   com os abertos.
4. GPU: o passo F roda na CPU, mais devagar. Se houver GPU disponível, o custo cai muito.

### 24.6 Referências

- Overture Maps Foundation. Places guide. [docs.overturemaps.org](https://docs.overturemaps.org/guides/places) ·
  [AWS Open Data](https://registry.opendata.aws/overture/) ·
  [Earth Engine](https://developers.google.com/earth-engine/datasets/catalog/overture-maps_places_place)
- Minderer, M., Gritsenko, A. e Houlsby, N. (2023). Scaling open-vocabulary object detection (OWLv2). *NeurIPS*.
  [arXiv:2306.09683](https://arxiv.org/abs/2306.09683)
- Liu, S. et al. (2024). Grounding DINO: marrying DINO with grounded pre-training for open-set object detection.
  *ECCV*. [arXiv:2303.05499](https://arxiv.org/abs/2303.05499)
- Xiao, B. et al. (2024). Florence-2: advancing a unified representation for a variety of vision tasks. *CVPR*.
  [arXiv:2311.06242](https://arxiv.org/abs/2311.06242)
- Meta (2025). SAM 3. [Hugging Face](https://huggingface.co/facebook/sam3) ·
  [Transformers](https://huggingface.co/docs/transformers/en/model_doc/sam3)
- Autoware Foundation. Traffic light fine detector (YOLOX-s).
  [Hugging Face](https://huggingface.co/AutowareFoundation/traffic_light_fine_detector) · YOLO no LISA Traffic
  Lights: [dronefreak/lisa-26l](https://huggingface.co/dronefreak/lisa-26l)
- Ansari, A. F. et al. (2025). Chronos-2: from univariate to universal forecasting.
  [arXiv:2510.15821](https://arxiv.org/abs/2510.15821)
- Klemmer, K. et al. (2025). SatCLIP: global, general-purpose location embeddings with satellite imagery. *AAAI*.
  [arXiv:2311.17179](https://arxiv.org/abs/2311.17179)
- Derrow-Pinion, A. et al. (2021). ETA prediction with graph neural networks in Google Maps. *CIKM*.
  [arXiv:2108.11482](https://arxiv.org/abs/2108.11482) · Huang, J. et al. (2022). DuETA. *KDD*.
  [arXiv:2208.06979](https://arxiv.org/abs/2208.06979)

## 25. Separar o tempo fixo do custo do semáforo: etapas a–d e pipeline (E44n–E44q; APROVADO em 28/11/2026; etapa a rodada: nada passa da regra de não identificado, d não é acionada; etapa b falha; etapa c falha: 1 de 5 períodos no Bronx, o 3f conjunto segue como modelo transferível)

### 25.1 Por que

O §23 falhou por um motivo preciso. O modelo 3d reduziu o viés das viagens curtas nas três dobras, mas repartiu
o efeito da atividade de um jeito diferente em cada uma:

- nas dobras de Brooklyn e Queens, cresceu o **tempo fixo**;
- na dobra de Manhattan, cresceu o **semáforo**.

Os dois termos andam juntos nos dados: zonas ativas têm mais semáforos por km e viagens mais curtas. Isso tem
nome na literatura: **não identificação prática**. Enquanto ela durar, nenhum modelo com atividade transfere com
segurança, porque a divisão que serve em Nova York pode não servir em Chicago.

Este § organiza quatro etapas:

| Etapa | Pergunta |
| --- | --- |
| a | Quanto da divisão os dados de fato determinam? |
| b | Uma informação que já temos, a distância de cada viagem, separa os dois termos? |
| c | O modelo que sair de a e b transfere para distritos que nunca foram olhados? |
| d | Se a rota única for o problema, uma rota probabilística resolve? (só se for acionada) |

**Regras que continuam valendo:**

- Só camadas 1 e 2. Nenhuma viagem de Chicago antes do E47.
- Os critérios abaixo ficam fixados antes de rodar.
- Brooklyn e Queens já foram usados como teste no §23. Por isso **a, b e d são etapas de desenvolvimento**, com
  resultado só reportado. **A decisão sai de c**, em distritos novos (Bronx e Staten Island), com o modelo
  congelado antes de abrir as viagens deles.

### 25.2 Etapa a (E44n): perfil de verossimilhança e diagnóstico de rota

**Método.** Para medir se um parâmetro é determinado pelos dados:

1. fixá-lo num valor;
2. reajustar todos os outros;
3. anotar o erro de treino;
4. repetir numa grade de valores.

A curva resultante é o **perfil**.

- **Perfil fundo,** com o erro subindo rápido dos dois lados do ótimo: o parâmetro está identificado.
- **Perfil raso:** o parâmetro não está identificado. Os outros parâmetros compensam a mudança.

O perfil é preferível à matriz de informação (Fisher), que olha só a curvatura no ótimo e pode enganar com
termos quase colineares (Wieland et al., 2021).

**Como fica barato.** Com as rotas fixas, o modelo é linear nos parâmetros. O passo caro, o ponto fixo de
rotas, não é refeito:

- para cada dobra e cada período, uma única rota é calculada com os coeficientes finais do §23;
- dela sai a matriz de desenho do treino;
- sobre essa matriz, cada ponto do perfil é um BVLS com um parâmetro preso. Leva segundos.

**Grade:**

| Parâmetro | Faixa | Passo |
| --- | --- | --- |
| Fixo a₁ (em u = 1) | 0 a 6 min | 0,25 min |
| Fixo a₀ (em u = 0) | −1 a 4 min | 0,25 min |
| Semáforo s₁ (em u = 1) | 0 a 60 s | 2,5 s |
| Semáforo s₀ (em u = 0) | 0 a 60 s | 2,5 s |

**Saídas:**

1. **Faixa de 1%.** É o intervalo onde o erro de treino (MSE ponderado) fica a até 1% do mínimo. Com centenas
   de milhares de viagens, um intervalo de confiança clássico seria estreito demais, porque os erros não são
   independentes. Por isso a regra é prática.
2. **Crista.** É a combinação de (s, a) que os dados determinam: o autovetor de menor autovalor do bloco (s₀,
   s₁, a₀, a₁) de XᵀWX, com o resto reajustado. Se for perto de "n_sem·s + a" por viagem, o que se transfere é a
   soma, e não cada termo.
3. **Efeito no destino** (só reportado). Ao longo da crista, quanto muda o erro no distrito deixado de fora? Se
   o treino fica igual e o destino muda muito, os dados de Nova York não decidem a transferência sem informação
   de fora.
4. **Diagnóstico de rota.** Em cada célula, compara-se a distância mediana declarada pela TLC (`trip_miles`)
   com a distância da rota do modelo. Isso dá a razão de desvio. Reporta-se essa razão por faixa de ū (terços).

**Critérios (registrados agora):**

- **Não identificado.** Um parâmetro é dito não identificado se a faixa de 1% cobre mais da metade da faixa
  plausível: s entre 10 e 40 s, e a entre 0 e 5 min. Basta isso numa das três dobras.
- **Gatilho da etapa d.** A etapa d é acionada se a razão de desvio mediana do terço mais ativo diferir da do
  terço menos ativo em mais de 0,10, em pelo menos 2 das 3 dobras. Nesse caso, a rota única está empurrando tempo
  para o termo errado.

**Detalhes fixados em 28/11/2026, antes de rodar:**

- **Agregação nos períodos.** Numa dobra, um parâmetro conta como não identificado se a faixa de 1% passar da
  metade da faixa plausível em pelo menos 3 dos 5 períodos.
- **Treino.** O perfil usa só o treino da dobra (dias ímpares dos dois distritos de treino), com as rotas
  calculadas nos coeficientes finais do 3d daquela dobra e período.
- **Razão de desvio.** Usa as células de treino da dobra, juntando os 5 períodos. Os terços são do ū da célula,
  e a razão de cada célula é a distância mediana da TLC dividida pela distância média da rota do modelo nos 20 ×
  20 pares de cruzamentos amostrados.

**Custo:** 15 rotas (3 dobras × 5 períodos), cerca de 10 a 20 min de CPU cada, e a grade em segundos.

### 25.3 Etapa b (E44o): separar o fixo pela distância de cada viagem

**Ideia.** A TLC informa, para cada viagem, a distância percorrida (`trip_miles`) e a duração (`trip_time`). Os
dois termos reagem de forma diferente à distância:

- o **tempo fixo** não depende da distância: é embarcar, desembarcar e procurar meio-fio;
- o **semáforo** cresce com os cruzamentos atravessados, ou seja, com a distância.

Dentro de uma mesma célula (mesmo par de zonas e mesmo período), as viagens variam de distância por desvios,
pequenas variações de rota e pontos de embarque diferentes. A reta "duração contra distância" dentro da célula
tem:

- uma **inclinação** que mistura o ritmo e o semáforo;
- um **intercepto** que carrega o tempo fixo.

**Método em dois estágios:**

1. **Estágio 1, tempo fixo por zona.**
   - Em cada célula com pelo menos 50 viagens e intervalo interquartil de distância de pelo menos 0,3 km,
     ajusta-se a reta mediana, robusta a viagens atípicas: regressão quantílica em τ = 0,5.
   - Tempo fixo da célula: o intercepto, corrigido para os cruzamentos da rota do modelo.
   - Por fim ajusta-se a(ū) = a₀(1 − ū) + a₁ū nas células dos distritos de treino (ver os detalhes abaixo).
2. **Estágio 2, o resto com o fixo preso.**
   - O §23 é refeito com a(ū) fixado pelo estágio 1.
   - Só ritmo, semáforo, cruzamento e conversão são ajustados.
   - O ajuste continua sendo BVLS com ponto fixo de rotas.

**Riscos e defesas:**

- **Desvio para fugir do trânsito** (mais km com ritmo mais rápido). Isso achata a inclinação e infla o
  intercepto. Defesas: a regressão mediana, e a comparação, em dados sintéticos gerados pelo próprio modelo, do
  intercepto com o valor verdadeiro.
- **Erro de hodômetro e GPS na distância.** O ruído na variável explicativa atenua a inclinação e infla o
  intercepto. Defesa: um limite de quanto isso pesa, estimado pela variação entre os dias pares e ímpares da
  mesma célula.

**Testes de código (antes de rodar em dados reais):**

- Com viagens sintéticas de a, s e ritmo conhecidos, com ruído na distância e na duração, o estágio 1 recupera
  a₀ e a₁ com erro de até 0,3 min.
- O estágio 2 recupera s com erro de até 3 s.

**Critério de desenvolvimento** (decide se b segue para c como "modelo 3e", só com Manhattan, Brooklyn e
Queens). Tem duas partes, e as duas precisam ser cumpridas:

1. **Consistência entre dobras.** O sinal de a₁ − a₀ é o mesmo nas três dobras, a diferença entre o maior e o
   menor a₁ é de até 1 min, e s(u) fica entre 10 e 40 s nas três dobras em pelo menos 4 dos 5 períodos. A
   falha do §23 foi justamente a forma mudar de dobra para dobra.
2. **Não piorar.** Em Brooklyn e Queens, o erro mediano do 3e não passa o do 3d em mais de 1 ponto percentual
   em mais de 1 período. Isso é reportado, mas não substitui o teste de c.

Se b falhar, segue para c o 3d com priors de engenharia, sem o estágio 1 (variante c′ abaixo).

**Detalhes fixados em 28/11/2026, antes de rodar:**

- **Viagens do estágio 1.** Só dias ímpares (treino), com os mesmos filtros das células: 1 < duração < 120 min,
  0 < distância < 30 km, origem diferente do destino. Para cada período, é a mesma divisão do §21.
- **Correção do intercepto.** Conversões (virar cruzando o fluxo) não crescem com a distância. Por isso o
  intercepto também as carrega. A correção subtrai n_conv × c, com n_conv da rota do modelo para o par de zonas
  e c do 3f conjunto (controle 1) da mesma dobra e período. Nada mais é subtraído.
- **Regressão mediana** por mínimos quadrados reponderados (IRLS, até 50 voltas), sem dependência nova.
- **Defesa contra erro na distância.** O plano previa usar a variação entre dias pares e ímpares, mas ela mede
  a média da célula, e não o ruído de cada viagem. Fica no lugar dela o limite clássico de erro na variável: a
  regressão inversa (distância contra duração) dá a inclinação do outro extremo. O intercepto é reportado pelos
  dois lados. Só o da regressão direta entra no estágio 2.
- **a(ū) direto nas células (mudado em 28/11/2026, antes de rodar com dados reais).** O plano previa tirar
  um fixo por zona e ajustar a reta nas zonas. O teste sintético mostrou que isso é viesado. O fixo de uma célula
  depende do ū médio da origem e do destino, e a média por zona mistura o u das zonas parceiras. A reta fica
  achatada: com a₀ = 1,0 e a₁ = 3,0 verdadeiros, o a₀ saiu 1,56. Por isso, a₀ e a₁ saem de mínimos quadrados
  ponderados pelas viagens, intercepto corrigido da célula contra o ū da célula, só nas células dos dois
  distritos de treino. É a forma que o próprio modelo usa.

**Custo:** uma leitura das viagens, que é rápida, mais um ajuste do porte do §23: 15 trabalhos, cerca de 1,5 a
3,5 h de CPU cada, 8 em paralelo, numa noite.

### 25.4 Etapa d (E44q, condicional): rota probabilística

**Só roda se o gatilho da etapa a disparar,** e sempre antes de c.

**Método.** Segue Zhan et al. (2013) e Zhan e Ukkusuri (2015).

1. **Rotas candidatas.** Em cada célula, até K = 5 rotas, todas as k mais curtas com custo de no máximo 1,3 ×
   o da melhor.
2. **Peso de cada rota.** Combina duas coisas:
   - **escolha da rota,** um logit no custo com escala θ;
   - **compatibilidade com a distância declarada:** a verossimilhança da distância mediana da TLC dada a
     extensão da rota, normal com desvio de 8%.
3. **Ajuste em alternância.** Os pesos dão uma matriz de desenho média. O BVLS ajusta os parâmetros sobre ela,
   e os pesos são recalculados. São até 8 voltas, como no ponto fixo atual. θ é escolhido numa grade de 5
   valores pelo erro de treino.

**Critério de desenvolvimento:** a razão de desvio deixa de depender de ū, com diferença entre os terços de até
0,05, e o critério 1 da etapa b continua valendo. Se a etapa d passar, o modelo levado a c é o de b com rota
probabilística.

**Custo:** cerca de 5 × o de b. É o mais caro, e por isso é condicional.

### 25.5 Etapa c (E44p): modelo hierárquico com priors de engenharia, em distritos novos (a decisão)

**Por que distritos novos.** Toda escolha feita em a, b e d usou Manhattan, Brooklyn e Queens. Testar de novo
neles seria escolher o modelo olhando o teste. Bronx e Staten Island nunca foram abertos.

**Dados novos (camada 1):** redes e feições do E42 do Bronx e de Staten Island, baixadas e congeladas como as
outras, com índice de atividade e contagem de semáforos (tag do OSM). As viagens da TLC desses dois distritos
(camada 2) ficam fechadas até o modelo ser congelado.

**Modelo.** Cada distrito de treino b tem parâmetros θ_b (ritmo por classe, s₀, s₁, p, conversão, a₀, a₁).

- **Puxados para uma média comum,** por um termo normal θ_b ~ N(μ, τ²). Isso é o *partial pooling*.
- **Priors de engenharia em μ:**
  - semáforo com mediana de 22 s e 95% entre 10 e 45 s, lognormal, que é a faixa das fórmulas clássicas de
    atraso em semáforo;
  - conversão com a faixa do §21.3;
  - fixo centrado no estágio 1 da etapa b, com desvio de 0,5 min. Se b falhar, centrado em 1,5 min com desvio
    de 1,5 min (variante c′).
- **Estimação.** Com as rotas fixas, o modelo é gaussiano linear. A estimativa mais provável (MAP) é um BVLS
  aumentado: cada prior e cada laço θ_b ~ μ entram como "pseudo-observações". τ é escolhido por validação
  deixando um dos três distritos de treino de fora, sem viagens do Bronx nem de Staten Island.
- **Incerteza.** Vem da aproximação de Laplace, a curvatura no ótimo, e dá uma faixa de 80% para cada célula.
- **Previsão num distrito novo.** Usa só μ, o ū do distrito tirado da camada 1, e a rota com os custos no ū
  médio dele. Nenhuma viagem do destino entra.

**Detalhes da estimação, fixados em 28/11/2026, antes de abrir as viagens do Bronx e de Staten Island:**

- **A etapa b falhou, então segue a variante c′.** O modelo é o 3d do §23, com o fixo a(ū) livre e prior
  N(1,5 min; 1,5 min).
- **Estimação em dois níveis (Bayes empírico), no lugar do BVLS aumentado.**
  1. **Ajuste separado de cada distrito.** Em cada um dos três distritos de treino, o 3d é ajustado sozinho
     (ponto fixo de rotas + BVLS, como no §23), com a mesma escala u para os três: p10 e p90 das zonas dos três.
     Isso dá θ_b.
  2. **Média comum, parâmetro a parâmetro.** A média comum μ_k combina os três θ_bk com o prior, sob o modelo
     θ_bk ~ N(μ_k, τ_k²). A posterior de μ_k é calculada numa grade de 2.001 pontos, dentro dos limites do
     parâmetro. A estimativa é a moda e a incerteza é o desvio da posterior.

  O motivo da troca: as células não são viagens independentes, e o peso de até 500 por célula daria aos dados
  uma precisão falsa. Assim o termo de dados dominaria qualquer prior. A etapa a já mostrou que cada distrito
  determina bem os seus próprios parâmetros. O que falta saber é quanto eles variam entre distritos, e isso é τ.
- **Priors em μ:**

  | Parâmetro | Prior |
  | --- | --- |
  | Semáforo s₀ e s₁ | lognormal com mediana de 22 s e desvio log de 0,384 (95% entre 10 e 45 s) |
  | Cruzamento p₀ e p₁ | uniforme em 0–20 s |
  | Conversão | uniforme em 0–30 s, a faixa do §21.3 |
  | Ritmo por classe | uniforme entre 8 e 60 km/h |
  | Fixo a₀ e a₁ | N(1,5; 1,5²) min |

- **τ.** τ_k = λ × largura plausível do parâmetro k. As larguras são 30 s para o semáforo, 20 s para o
  cruzamento, 30 s para a conversão, 5 min para o fixo e, para o ritmo, a diferença entre os ritmos de 8 e de 60
  km/h. λ sai da grade {0,05; 0,1; 0,2; 0,4; 0,8} por validação dentro do treino:
  - para cada distrito de treino deixado de fora, μ é calculado com os outros dois;
  - prevê-se o treino (dias ímpares) do distrito deixado de fora, com as rotas do próprio θ_b dele (aproximação
    que evita rotear de novo para cada λ);
  - vence o λ de menor erro mediano médio.
- **Previsão do distrito novo.** O ponto é μ, roteado no ū médio do distrito. A faixa de 80% é feita assim:
  1. sorteiam-se 400 vetores θ ~ N(μ, τ² + var(μ)), cortados nos limites dos parâmetros;
  2. calcula-se o tempo de cada célula com as rotas de μ;
  3. a faixa vai dos quantis 10% a 90%.
- **Controles, como no §23, agora com três distritos.**
  - **Controle 1:** 3f conjunto nos três distritos de treino.
  - **Controle 2:** fator único com f das células de treino dos três.
  - **Teto:** fator recalibrado nos dias ímpares do destino. O único uso das viagens ímpares do destino é este,
    e ele só é reportado.
- **Staten Island decide** só se tiver pelo menos 300 células com 20 ou mais viagens, por período, nos dias
  pares. Se não tiver, é só reportado.
- **Ordem.**
  1. Os ajustes separados e o 3f conjunto rodam só com Manhattan, Brooklyn e Queens.
  2. O commit de congelamento grava os θ_b, os μ, os λ e este critério.
  3. Só depois as viagens do Bronx e de Staten Island são lidas.

**Treino:** Manhattan, Brooklyn e Queens juntos, dias ímpares, por período.
**Teste:** dias pares do Bronx (decide) e de Staten Island (decide se tiver pelo menos 300 células por período
com 20 ou mais viagens; se não tiver, só reportado).

**Controles,** os mesmos do §23, agora com três distritos:

| Papel | Modelo |
| --- | --- |
| Modelo | hierárquico (3e, 3e com rota probabilística, ou c′) |
| Controle 1 | 3f conjunto nos três distritos. É o candidato atual do E47 e precisa ser batido |
| Controle 2 | fator único do treino |
| Teto (só reportado) | fator recalibrado no destino |

**Critério, por distrito de teste:** em pelo menos 4 dos 5 períodos, o modelo precisa ter:

- erro mediano ≤ 15%;
- viés nas curtas (< 2 km) dentro de ±10%;
- erro mediano menor que o dos dois controles;
- semáforo e fixo dentro das faixas plausíveis em μ.

A cobertura da faixa de 80% é reportada e precisa ficar entre 70% e 90% para a incerteza ser levada ao E47.

**Decisão:**

- **Passa** (Bronx, e Staten Island quando decide): o modelo hierárquico substitui o 3f conjunto como candidato
  do E47. A atividade de Chicago vem do Overture, pelo T6 (§24.2).
- **Falha:** o 3f conjunto continua como candidato. A atividade fica fora do E47, e o registro diz que, com os
  dados de Nova York, não se sabe dividir o custo urbano entre o tempo fixo e o semáforo.
- **Em qualquer caso, o 3f conjunto é refeito com cinco distritos** para o E47. Treinar em mais lugares foi o
  ganho mais firme do §23.

**Custo:** baixar e preparar as duas redes leva minutos. Rotear os três distritos de treino e os dois de teste
nos 5 períodos leva cerca de uma noite com 8 processos.

### 25.6 Pipeline de execução

```mermaid
flowchart TD
  A0["E44n · etapa a<br/>rotas finais do §23<br/>(15 rotas, sem ponto fixo)"] --> A1["perfil de a₀ a₁ s₀ s₁<br/>faixa de 1% · crista"]
  A0 --> A2["razão de desvio<br/>trip_miles / rota, por terço de ū"]
  A1 --> R1["relatório a<br/>(só reportado)"]
  A2 --> G{"terços diferem<br/>mais de 0,10 em<br/>2 de 3 dobras?"}
  B0["E44o · etapa b<br/>testes sintéticos"] --> B1["estágio 1: intercepto<br/>mediano por célula → a(u)"]
  B1 --> B2["estágio 2: §23 com<br/>a(ū) preso"]
  B2 --> GB{"forma igual<br/>nas 3 dobras?"}
  G -- "sim" --> D["E44q · etapa d<br/>rota probabilística"]
  GB -- "sim" --> M3e["modelo 3e"]
  GB -- "não" --> Mc["variante c′<br/>3d com priors"]
  D --> M3e
  M3e --> FZ["CONGELAR modelo,<br/>priors e critério"]
  Mc --> FZ
  N["Bronx e Staten Island<br/>camada 1 (redes, feições)"] --> FZ
  FZ --> C["E44p · etapa c<br/>hierárquico em M+B+Q<br/>abrir viagens do Bronx e SI"]
  C --> GC{"4 de 5 períodos:<br/>≤ 15%, curtas ±10%,<br/>bate os 2 controles"}
  GC -- "passa" --> E47a["candidato do E47:<br/>hierárquico + Overture"]
  GC -- "falha" --> E47b["candidato do E47:<br/>3f conjunto em 5 distritos"]
```

**Ordem e paralelismo:**

| Ordem | Fase | Entrada | Saída | Custo | Usa viagens de Chicago? |
| --- | --- | --- | --- | --- | --- |
| 1 | E44n, etapa a | coeficientes do §23 | perfis, crista, razão de desvio, gatilho de d | ~3 h de CPU | não |
| 1 (junto com a) | Bronx e Staten Island, camada 1 | OSM e feições do E42 | duas redes congeladas, ū, semáforos | minutos | não |
| 2 | E44o, etapa b | viagens de M, B e Q | 3e ou c′ | uma noite | não |
| 3 (se acionada) | E44q, etapa d | gatilho de a e modelo de b | 3e com rota probabilística | ~5 noites | não |
| 4 | congelamento | o modelo escolhido | commit com o modelo, os priors e o critério, antes de abrir as viagens novas | — | não |
| 5 | E44p, etapa c | M, B e Q (treino), Bronx e SI (teste) | veredito e candidato do E47 | uma noite | não |
| 6 | E44j | tudo acima | relatório, aba Friction, decisão do E45 | — | não |

As etapas a e b podem começar juntas: o estágio 1 de b não depende de a. Mas b só é julgada depois de a, para que
a crista de a ajude a ler os parâmetros de b. O passo B do §22.2 (Mapillary), quando houver token, entra como
mais um conferidor da contagem de semáforos, e não muda a ordem.

**Decisões do usuário:**

1. Aprovar este §.
2. Abrir as viagens do Bronx e de Staten Island só na etapa c. A proposta é sim, como se faz com Chicago.
3. Aceitar o custo da etapa d, se for acionada: cerca de 5 noites de CPU.

### 25.7 Referências

- Bertsimas, D., Delarue, A., Jaillet, P. e Martin, S. (2019). Travel time estimation in the age of big data.
  *Operations Research* 67(2), 498–515. [PDF](https://www.mit.edu/~jaillet/general/travel-time-18.pdf)
- Zhan, X., Hasan, S., Ukkusuri, S. V. e Kamga, C. (2013). Urban link travel time estimation using large-scale
  taxi data with partial information. *Transportation Research Part C* 33, 37–49.
  [PDF](https://www.cecs.ucf.edu/shasan/wp-content/uploads/2020/09/2013_Zhan_Urban_link_travel_time_estimation.pdf)
- Zhan, X. e Ukkusuri, S. V. (2015). Probabilistic urban link travel time estimation model using large-scale
  taxi trip data. *TRB*. [TRID](https://trid.trb.org/view/1338399)
- Jenelius, E. e Koutsopoulos, H. N. (2013). Travel time estimation for urban road networks using low frequency
  probe vehicle data. *Transportation Research Part B* 53, 64–81.
  [IDEAS](https://ideas.repec.org/a/eee/transb/v53y2013icp64-81.html)
- Wieland, F.-G. et al. (2021). On structural and practical
  identifiability. *Current Opinion in Systems Biology*. [arXiv:2102.05100](https://arxiv.org/abs/2102.05100)
- Ban, X., Herring, R., Hao, P. e Bayen, A. (2009). Delay pattern estimation for signalized intersections using
  sampled travel times. *Transportation Research Record*.
  [ITS Berkeley](https://its.berkeley.edu/publications/delay-pattern-estimation-signalized-intersections-using-sampled-travel-times)
- Westgate, B. S., Woodard, D. B., Matteson, D. S. e Henderson, S. G. (2013). Travel time estimation for
  ambulances using Bayesian data augmentation. *Annals of Applied Statistics*.
  [arXiv:1312.1873](https://arxiv.org/abs/1312.1873)

## 26. E44j: síntese do E44 e o que o motor recebe no E45 (APROVADO em 28/11/2026)

### 26.1 O que o E44 aprendeu e o que transfere

| Modelo | Em Manhattan | Fora do treino | Vai para o motor? |
| --- | --- | --- | --- |
| 3f de um distrito (ritmo por classe de via, semáforo, cruzamento, conversão, fixo) | T1 na borda: 10,1% | T2 falha: superestima as curtas em 16–35% | não |
| 3f com resíduo de boosting (nível 5) | T1 passa: 5,4% | depende das viagens do lugar | não: o resíduo é por par de zonas, não por aresta |
| escala pela velocidade oficial (passo A, §22) | — | T2b falha (no máximo 1 de 5) | não |
| 3d, atrito que muda com a atividade (§23) | — | Queens passa, Brooklyn falha | não |
| hierárquico entre distritos (§25, etapa c) | — | Bronx 1 de 5 | não |
| **3f conjunto, ajustado em vários distritos** | — | o melhor modelo sem viagens do destino na maioria das dobras: 9–16% no distrito de fora; no Bronx, 8,8–12,2% | **sim** |
| classificador de semáforo (T5, passo C) | — | falha: mudança de conceito, não só de taxa | não; o motor usa a tag do OSM |
| embarque por zona (T4b) | mediana passa | mediana transfere; p90 da Uber é censura em 2 min | sim, a mediana e a cauda da Lyft |

### 26.2 Proposta para o E45

1. **Pesos do grafo.**
   - O custo de cada aresta é km × ritmo da classe de via, mais os custos por semáforo, por cruzamento sem
     controle e por conversão cruzando o fluxo.
   - Cada viagem ganha também um tempo fixo.
   - Os coeficientes são os do 3f conjunto ajustado nos cinco distritos de Nova York (§26.3), um conjunto por
     período do dia.
   - Fica desligado por padrão, e os testes de teoria V1–V6 continuam passando com tudo desligado.
2. **Semáforos.** Vêm da tag do OSM em todas as cidades. Onde a tag é fraca (Cachoeirinha), o cenário diz isso; a
   conferência pelo Mapillary (passo B) entra quando houver token.
3. **Parada no embarque.**
   - A mediana vem do modelo por zona do T4b.
   - A cauda vem da Lyft, que não é censurada: o p90 fica perto de 3,1 min.
   - A regra de cobrança de espera da plataforma é parâmetro de cenário.
   - O desembarque não tem carimbo na TLC, então fica como parâmetro de cenário com valor padrão.
4. **O que fica de fora:** o 3d, o hierárquico, o resíduo e o classificador de semáforo. Nenhum transferiu num
   teste registrado.
5. **O que já não é teste cego:** Bronx e Staten Island foram abertos no §25. O único teste cego que resta é
   Chicago (T3, no E47).

### 26.3 O ajuste nos cinco distritos (E44r)

- **Modelo.** O mesmo 3f conjunto do controle 1 do §25: um ponto fixo de rotas mais BVLS, com a escala de atividade
  comum. Só que agora o treino junta os dias ímpares de Manhattan, Brooklyn, Queens, Bronx e Staten Island.
- **Não há critério de aprovação.** É um ajuste final e não um teste. O teste é Chicago, no E47.
- **Relatado apenas:**
  - os coeficientes por período, lado a lado com o ajuste de três distritos;
  - a checagem de plausibilidade;
  - o erro e o viés de curtas de cada distrito nos dias pares. É erro dentro do distrito, em dias novos, e não
    transferência.
- **Saída:** `docs/resultados/e44/conjunto5.json`, que é o que o motor vai ler no E45.

### 26.4 Aba Friction

Ganha uma segunda parte: os passos C, D e A do §22, o 3d do §23, o T6 do §24 e as etapas a–c do §25. Fecha com
uma tabela de "o que vai para o motor", que é a §26.1. O cartão do E44 na página inicial passa de "em andamento"
para "concluído".

### 26.5 Decisões do usuário

1. Aprovar a proposta do §26.2 para o E45. A mudança no motor só começa com o E45 aprovado.
2. Mapillary (passo B): continua esperando o token.

## 27. E45: o motor recebe o atrito aprendido (APROVADO em 28/11/2026, com o §26)

O motor hoje calcula o tempo de cada aresta como km ÷ (velocidade do OSM × fator único) e roda um Dijkstra entre
cruzamentos. O E45 troca isso, **quando o cenário pede**, pelo 3f conjunto dos cinco distritos (§26.3). Sem o
pedido, nada muda: os logs de referência (test_golden) e os testes de teoria V1–V6 têm de sair idênticos.

### 27.1 Etapas

| Etapa | O que entra no motor | De onde vem |
| --- | --- | --- |
| **E45a** | pesos do grafo: ritmo por classe de via, semáforo, cruzamento sem controle, conversão cruzando o fluxo; tempo fixo por viagem com passageiro | `conjunto5.json`, um conjunto por período; semáforo pela tag do OSM |
| **E45b** | parada no embarque e no desembarque | embarque: mediana por zona do T4b e cauda da Lyft; desembarque: parâmetro de cenário |
| **E45c** | atraso de aceite: tempo entre a atribuição e o carro começar a andar | distribuição do piso da espera por zona e hora do E43 |
| **E45d** | portões: carros que saem e entram pela fronteira | fluxo por portão e hora do E43 (desenho próprio, registrado antes do código) |

Cada etapa é uma chave do cenário, desligada por padrão. A ordem é a da tabela, e cada uma fecha com o próprio teste
antes da próxima.

### 27.2 E45a em detalhe

**Roteamento com conversões.** O custo de virar só existe no grafo de conversões do E44 (cada trecho dirigido
vira um nó e cada conversão, uma aresta). Então:

- o tempo entre dois cruzamentos é o caminho mínimo no grafo de conversões, da fonte do cruzamento de origem ao
  sumidouro do de destino, com os custos `A · θ` do período;
- a tabela de tempos entre todos os pares é calculada uma vez por processo, como hoje;
- a rota é a sequência de cruzamentos desse caminho;
- o tempo de cada passo da rota inclui o semáforo, o cruzamento e a conversão do cruzamento de chegada. O tempo de
  um passo depende do passo anterior, por isso o motor passa a pedir os tempos da rota inteira de uma vez, e não
  aresta por aresta.

**Tempo fixo.** O tempo fixo do 3f entra só no trecho com passageiro, porque foi ajustado no `trip_time` da TLC,
que vai do embarque ao desembarque. Não entra na busca nem no reposicionamento.

**Período.** O cenário escolhe o período (`madrugada`, `manha`, `meio_dia`, `tarde`, `noite`). Uma simulação usa
um período só, porque as janelas de medida do projeto cabem dentro de um período. A troca de período no meio da
simulação fica para depois, se for preciso.

**Cenário:** `network: {kind: osm, ..., friction: {model: conjunto5, period: tarde}}`. Com `friction`, o
`speed_factor` tem de ser 1, porque o 3f já carrega a escala. O cenário que pedir os dois é recusado.

### 27.3 Testes do E45a (registrados antes do código)

| Teste | Critério |
| --- | --- |
| Sem `friction` | toda a suíte atual passa, e os logs de referência ficam idênticos |
| Equivalência com o aprendizado | para 2.000 pares sorteados em Manhattan, o tempo do motor é igual a `X · θ`, com X as características do caminho calculadas por `learn.paths`; tolerância de 10⁻³ min (0,06 s) por par, porque o `learn.paths` soma 10⁻⁶ min em cada aresta para o scipy não descartar as de custo zero, e um caminho tem centenas de arestas |
| Equivalência com o motor antigo | com todas as vias no mesmo ritmo e custos de evento zero, a tabela de tempos é igual à da rede atual montada com essa mesma velocidade em todas as arestas (10⁻⁶ min); o motor antigo usa a velocidade de cada aresta, e o 3f, uma por classe, então só esse caso é comparável |
| Coerência da rota | a soma dos passos da rota é igual ao tempo da tabela, em todos os pares sorteados |
| Plausibilidade no motor | numa simulação de Manhattan com o período da tarde, a duração mediana das viagens com passageiro por faixa de distância (0–2, 2–5, 5–10 km) fica a até 15% da mediana da TLC nos dias pares de Manhattan; o viés nas curtas fica a ±10%. É uma checagem de que a peça foi bem ligada, não um teste de transferência: Manhattan está no treino |

Se a plausibilidade falhar com a equivalência passando, o problema está na demanda sintética (pares de origem e
destino diferentes dos da TLC), e isso vai para o relatório, sem ajuste.

### 27.4 Custo

O grafo de conversões de Manhattan tem cerca de 17 mil nós. A tabela entre todos os cruzamentos sai de um
Dijkstra por cruzamento de origem, em blocos, com a mesma memória da tabela de hoje (n² números). As rotas saem de
um Dijkstra por origem pedida, guardado em cache.

### 27.5 E45b em detalhe: paradas no embarque e no desembarque (registrado antes do código, 29/11/2026)

**O que falta hoje.** No motor, o carro chega ao passageiro e sai com ele no mesmo instante. Na TLC há um intervalo
entre a chegada (`on_scene`) e o início da corrida (`pickup`): é o tempo de parar e embarcar. A espera do passageiro,
na TLC e no motor, vai do pedido até a chegada, então o embarque não muda a espera. Ele muda quanto tempo o carro
fica ocupado.

**Onde entra.**
- Depois do evento de chegada (`pickup`, que continua marcando a chegada), o carro abre um trecho novo, **`boarding`**,
  parado (0 km), com a duração sorteada.
- Só depois começa o trecho com passageiro, que continua igual ao do E45a.
- No desembarque, um trecho **`alighting`** parado, com duração fixa de cenário, entre o fim da corrida e o carro
  ficar livre.
- Duração zero não abre trecho. Desligado, não há trecho novo, e os logs ficam idênticos.
- Os dois trechos contam como tempo ocupado na utilização, como o trecho com passageiro.

**O sorteio do embarque.**
- **Fonte:** a Lyft em Manhattan, dias ímpares, embarques entre 0 e 15 min. É a medida não censurada (§22.4,
  passo D).
- **Mediana por local:** a regressão quantílica do T4b da Lyft (p50). O modelo usa as sete feições a 250 m (comércio,
  alimentação, hotel, escritório, estacionamento, meio-fio, estação), em log(1 + média), mais a fração de
  cruzamentos em arterial, mais o período.
- **A unidade de local.** O T4b foi treinado com médias por zona da TLC, que não existem em outras cidades. No
  motor, a média é a dos cruzamentos num raio de **650 m** em volta do ponto de embarque. É o raio de um círculo com
  a área média de uma zona de Manhattan (86,7 km² ÷ 65 zonas = 1,33 km²).
- **A forma e a cauda são globais.**
  - Guarda-se a função de quantis empírica da Lyft em Manhattan, por período, em 201 pontos.
  - O sorteio é t = max(0, Q(u) + m_local − Q(0,5)), com u uniforme.
  - Isso desloca a distribuição inteira até a mediana do local. A cauda muda só por esse deslocamento (alguns
    segundos), o que segue a decisão do §26 (mediana local, cauda global).
- **O gerador de números é próprio**, semeado pela semente do cenário. Ligar o embarque não mexe nos outros sorteios.
- **Período:** o cenário escolhe, como no E45a.

**O desembarque.** A TLC não tem carimbo do fim do desembarque. O `trip_time` termina quando o motorista encerra a
corrida, e o tempo fixo do 3f (E45a) já cobre parte do que acontece no fim da viagem. Então o desembarque é um
parâmetro de cenário, **`alighting_min`, padrão 0**. Um valor diferente de zero é hipótese do cenário, e não dado.

**A regra de cobrança de espera** (§22.4) não entra: o passo D mostrou que ela não muda o comportamento.

**Cenário:** `stops: {boarding: {model: lyft_t4b, period: tarde}, alighting_min: 0}`. Sem `stops`, nada muda. O
embarque funciona com ou sem o atrito do E45a, e com a rede em grade ou real.

**O arquivo do modelo** (`world/stops_models/lyft_t4b.json`) sai do mesmo ajuste do T4b (`learn.boarding.fit`,
Lyft, dias ímpares de Manhattan, amostra de 60 mil, semente 0). Ele guarda os coeficientes e os quantis por período.

### 27.6 Testes do E45b

| Teste | Critério |
| --- | --- |
| Sem `stops` | toda a suíte passa, e os logs de referência ficam idênticos |
| O sorteio reproduz o modelo | num local fixo, 20 mil sorteios: mediana a ±2% de m_local e p90 a ±3% de Q(0,9) + m_local − Q(0,5) |
| O motor usa o sorteio | em rede de mentira: cada trecho `boarding` tem a duração sorteada, 0 km, entre a chegada e o trecho com passageiro; o trecho com passageiro e a espera não mudam; `alighting_min` > 0 abre o trecho no fim; mesma semente, mesmo log |
| A unidade de local | em Manhattan (tarde), a mediana prevista com a vizinhança de 650 m, em média por zona, comparada à mediana prevista pelo T4b com a média da zona: diferença absoluta mediana ≤ 5% |
| Plausibilidade no motor | uma tarde simulada em Manhattan (atrito tarde + embarque tarde, mesma montagem do E45a): mediana e p90 de todos os embarques sorteados a ±10% da mediana e do p90 da Lyft em Manhattan nos dias pares, das 16h às 20h |

**Também relatado:**
- quanto o embarque muda a utilização e a espera média, contra a mesma tarde só com o atrito;
- a mediana prevista contra a observada nas zonas do Brooklyn, como no T4b, agora com a vizinhança de 650 m.

Se a unidade de local falhar, o raio fica como está e o relatório diz quanto ele desvia. Não se procura o raio que
passa.

### 27.7 E45c em detalhe: atraso de aceite (registrado antes do código, 29/11/2026; troca a fonte do §27.1)

**Por que a fonte muda.** O §27.1 dizia que o atraso viria da distribuição do piso da espera do E43 (o p10 da espera
por zona e hora). Esse piso não serve direto:
- **Ele mistura o aceite com o deslocamento.** É o p10 da espera inteira (`on_scene − request`), e essa espera
  inclui a viagem do carro mais próximo. A mediana do piso, de 0,5 a 1,2 min conforme a hora, tem o tamanho de um
  carro a 300 m.
- **Tem valores negativos às 4h e às 5h** (−4,5 min), provavelmente corridas agendadas, em que o carro chega antes
  do carimbo do pedido.
- **A TLC não tem o carimbo da atribuição**, então não há medida direta do aceite.

O usuário escolheu (29/11/2026) **descontar do piso da TLC o piso simulado sem atraso**.

**O mecanismo no motor.**
- Na atribuição, o carro fica reservado, como hoje. O processo da viagem espera o atraso d antes de o carro começar
  a andar, num trecho parado novo, **`accepting`** (0 km), que conta como ocupado.
- A espera do passageiro inclui esse trecho.
- **Carro chamado durante o reposicionamento:** ele termina a quadra enquanto aceita. O atraso que falta é
  max(0, d − tempo para terminar a quadra).
- **Cenário:** `accept: {period: tarde}`, que lê o valor estimado, ou `accept: {delay_min: x}`, um valor de hipótese.
  Sem `accept`, nada muda.
- **d é constante por período.** Um deslocamento constante desloca o p10 da espera exatamente; uma distribuição
  sairia de diferenças de p10, que não são atrasos individuais.

**A estimativa (só a tarde, a janela da validação: 16h–20h).**
1. **Pedidos:** o traço do 16/09, os mesmos pedidos reais, com hora e zona.
2. **Motor:** atrito da tarde (E45a) e embarque da tarde (E45b), sem atraso.
3. **Frota principal: N₀.** É a frota em que a espera média simulada entre 18h e 19h, sem atraso, iguala a da TLC
   no mesmo dia e horário.
   - Busca por bisseção, como no §16, com 1 semente, em passos de 50 carros.
   - É a densidade de carros que o motor precisa para reproduzir a espera média. A diferença que resta no p10 é o
     que o deslocamento não explica.
4. **Por zona e hora**, com pelo menos 50 pedidos na TLC desse dia e 50 na simulação (3 sementes juntas):
   d_zh = p10 da espera da TLC − p10 da espera simulada.
5. **A espera da TLC entra filtrada:** entre 0 e 60 min.
6. **d da tarde = mediana dos d_zh**, com piso em zero.
7. **Sensibilidade (relatada):** a mesma conta com N₀ − 1.000 e N₀ + 1.000 carros.
   - Se d mudar mais de 0,2 min entre essas frotas, a estimativa é dominada pela frota, e o relatório diz isso com
     esse nome.
   - O valor do cenário continua sendo o de N₀.

**Saída:** `world/stops_models/accept.json`, com d por período (só a tarde nesta etapa), N₀ e a dispersão dos d_zh.

### 27.8 Testes do E45c

| Teste | Critério |
| --- | --- |
| Sem `accept` | toda a suíte passa, e os logs de referência ficam idênticos |
| O motor (rede de mentira) | com o carro livre, o trecho `accepting` dura d e fica entre a atribuição e a busca; a espera de cada pedido é a de antes mais d, quando a fila não muda; no reposicionamento, o atraso total é max(d, tempo da quadra) |
| Plausibilidade no motor | na tarde do 16/09, com N₀, atrito, embarque e atraso: a diferença absoluta mediana entre os p10 por zona e hora (simulado contra TLC) é ≤ 0,2 min e menor que a mesma conta sem o atraso |

É uma checagem de montagem, e não de transferência: o atraso foi estimado nesses mesmos pedidos. A validação de
Manhattan do §16 refeita com o motor completo (calibrar N e conferir fora da amostra, em outro dia) vem depois do
E45d, com critério registrado antes.

## 28. E45d: a fronteira como condição de contorno por conservação (APROVADO em 29/11/2026, com a nova ordem)

> Pedido de 29/11/2026, depois da revisão do [PERCURSO.md](PERCURSO.md):
> - tratar a borda da cidade como uma condição de contorno de conservação, no sentido da física;
> - não acompanhar quais carros entram e saem, só o fluxo deles, como uma perturbação que sempre existe na região;
> - as entradas podem gerar mais caos em lugares específicos (o exemplo é Guarulhos em São Paulo);
> - pesquisar a literatura antes de desenhar.
>
> Esta seção troca a ordem do §27.1: o E45d vem antes de refazer o E45c (opção 2 do PERCURSO §8).

### 28.1 A ideia: um volume de controle

Manhattan é um volume de controle. Dentro dele, o motor simula cada carro. Na borda, só interessa o fluxo. A
equação é a mesma da massa num fluido, separada em duas classes, livres (L) e ocupados (O):

    dN_O/dt = (pedidos atendidos dentro) + (ocupados que entram) − (desembarques dentro) − (ocupados que saem)
    dN_L/dt = (desembarques dentro) + (vazios que entram) − (pedidos atendidos dentro) − (vazios que saem)

Os dois primeiros termos de cada linha já estão no motor. O E45d acrescenta os da borda:

| Fluxo na borda | Observado na TLC? | No motor |
| --- | --- | --- |
| **Ocupados que entram**: corrida de fora que termina na ilha | sim: hora e zona do desembarque | um carro **nasce livre** no nó do desembarque, nessa hora. Não precisa de identidade: ele já chega desembarcando |
| **Ocupados que saem**: corrida que começa na ilha e termina fora | sim: hora e zona do embarque, distrito de destino | o pedido entra na simulação; o carro busca e embarca normalmente (a espera conta), dirige até o **portão** do destino e **sai da frota** |
| **Vazios que entram** | **não**: carro sem passageiro não gera registro | um termo-fonte latente, injetado nos portões (§28.3) |
| **Vazios que saem** | não | fica fora nesta etapa (§28.6) |

Os portões são os nós da rede de Manhattan onde as pontes e os túneis chegam à ilha. Cada distrito de fora fica
ligado ao portão de menor custo no grafo com o atrito. É aí que se concentra o "caos" local: o tráfego de
entrada e saída se acumula em poucos pontos, como em Guarulhos.

### 28.2 O que o dado já diz: a conservação revela o fluxo que não se vê

Pelas médias por dia útil do E43 (`tlc_decomposicao.json`):

| Por dia útil | Corridas |
| --- | --- |
| Dentro da ilha | 150.429 |
| Ocupados que entram | 48.700 |
| Ocupados que saem | 73.433 |
| **Saldo ocupado** | **−24.733** |

- Se o estoque de carros na ilha se repete de um dia útil para o outro (premissa: é o que define um regime
  periódico), **cerca de 24.700 carros por dia têm de entrar vazios**. São uns 1.030 por hora em média.
- Ninguém os registra, mas a conservação obriga que existam. É exatamente a "perturbação que sempre existe" do
  pedido: não se sabe quem são, só quantos.
- O saldo muda com a hora: fica perto de zero às 8h–10h e chega a −2.900 por hora às 21h. Às 18h–19h saem 1.108
  ocupados a mais do que entram.
- No §16 a ilha era fechada. Todo esse saldo faltava, e a frota calibrada compensava a falta, sem saber, ficando
  à beira da saturação (PERCURSO §6).

A conservação diária fixa o **total** do fluxo latente, mas não o seu **perfil por hora**. Esse perfil é a parte que
precisa de modelo.

### 28.3 O termo-fonte latente: retorno com atraso

**Hipótese física.** Um carro que leva alguém para fora da ilha volta vazio uma fração ρ das vezes, depois de um
atraso τ. Esse atraso é a corrida lá fora mais a viagem de volta até o portão. A entrada de vazios é então uma
convolução da saída de ocupados:

    E_vazio(g, t) = ρ · Σ_d ∫ S_ocup(d, t − τ) · k_d(τ) dτ

- S_ocup(d, t) é a saída de ocupados para o distrito d (observada).
- k_d é a distribuição do atraso, tirada da TLC: a duração das corridas da ilha para d, mais o tempo de volta de d
  ao portão g, pelo grafo com o atrito.
- **ρ é o único parâmetro livre, e a conservação o fixa:** ρ = 24.733 / 73.433 ≈ 0,34.
- Na simulação, E_vazio é a intensidade de um processo de Cox. É o mesmo gerador do E39, com o mesmo CV, porque
  a borda também tem rajadas. Cada evento injeta um carro livre no portão g.

**Por que esse e não outro.** Entre os perfis compatíveis com o total diário, o de máxima entropia sem outra
informação seria o constante, 1.030 por hora (Wilson, 1967). O retorno com atraso usa informação que o dado tem: a
hora em que os carros saíram. Os dois entram no teste (§28.5), e o constante é o controle.

**O nível inicial.** A conservação dá as variações do estoque, não o nível. Sobra um número: a frota dentro da ilha
no começo da janela, N(t₀). Ele passa a ser calibrado no lugar do N fixo do §16. A diferença é que agora o
estoque muda ao longo da tarde, como na cidade real.

### 28.4 O que a literatura diz (pesquisa de 29/11/2026)

| Linha | O que oferece | Como entra |
| --- | --- | --- |
| **MFD multirregional e controle de perímetro** (Geroliminis e Aboudolas, 2013; Haddad; [arXiv 2209.05726](https://arxiv.org/pdf/2209.05726)) | a equação de conservação por região, dn/dt = entradas − saídas + demanda externa, com o fluxo de borda como variável de controle | é a forma do §28.1: Manhattan como uma região com perímetro |
| **MFD para táxi e ride-sourcing** (Ramezani e Nourinejad, TR-C 2018; [arXiv 2211.14560](https://arxiv.org/pdf/2211.14560)) | conservação separada para carros vazios e ocupados entre regiões, com o reposicionamento dos vazios | a separação em L e O; confirma que os vazios cruzando a borda são um termo próprio |
| **Redes de filas abertas e fechadas** (Zhang e Pavone, [arXiv 1409.6775](https://arxiv.org/pdf/1409.6775v2.pdf)) | define rede fechada (frota fixa) e aberta (agentes chegam de fora e saem) | o motor de hoje é uma rede fechada; o E45d o torna aberto. A maior parte da literatura de ride-hailing usa redes fechadas ([1609.07219](https://www.arxiv.org/pdf/1609.07219), [1803.04959](https://arxiv.org/abs/1803.04959v2), [2504.02346](https://arxiv.org/html/2504.02346v2)) |
| **Prática dos simuladores** ([arXiv 2404.07547](https://arxiv.org/pdf/2404.07547), [2308.10512](https://arxiv.org/pdf/2308.10512)) | descartam as corridas que cruzam a borda (5% em Berlim) | é o que o §16 fez. Em Manhattan, as corridas que cruzam a borda são 45% das que tocam a ilha, e descartar não é opção |
| **TASEP com borda aberta** (Krug, 1991; [arXiv 1410.4002](https://arxiv.org/pdf/1410.4002), [0803.2625](https://arxiv.org/pdf/0803.2625)) | num sistema conduzido, as taxas de injeção (α) e de retirada (β) na borda **decidem a fase do interior**: densidade baixa, alta ou corrente máxima, com transição abrupta entre elas | é a física do penhasco: a borda não é detalhe, ela escolhe a fase. Fechar a ilha forçou o sistema a achar o fluxo pela fila |
| **Gerador de borda com rajadas** ([arXiv 1909.12861](https://arxiv.org/pdf/1909.12861v1.pdf); [1708.02486](https://arxiv.org/pdf/1708.02486)) | a demanda de táxi em NY é Poisson não homogênea; a chegada em aeroportos tem correlação que um Poisson não pega | justifica o Cox do E39 na fonte latente, e não um Poisson puro |
| **Hugging Face** | só conjuntos de corridas de táxi de NY e de ride-hailing de outros países; nada sobre condição de contorno | não entra |

**A leitura que une tudo.** O penhasco do PERCURSO §6 se parece com uma transição de fase induzida pela borda.
Com a ilha fechada, a única forma de o interior ter o fluxo certo era a fila. Isso é uma hipótese, e o teste T-d
(§28.5) a põe à prova.

### 28.5 Testes (registrados antes do código)

| Teste | O que mede | Critério |
| --- | --- | --- |
| **T-a** desligado | sem `boundary` no cenário | suíte e logs de referência idênticos |
| **T-b** conservação (rede de mentira) | em cada instante, estoque = inicial + nascidos na borda − saídos pela borda | igualdade exata; cada carro que sai some do despacho e não volta |
| **T-c** fluxos na borda (Manhattan, 16/09) | ocupados que entram e saem por hora, na simulação, contra a TLC | por hora, dentro de ±5% (são entradas do motor; o teste pega erro de montagem) |
| **T-d** o penhasco sumiu? (a hipótese) | calibrar N(t₀) pela espera média das 18h–19h do 09/09, como no §16, com atrito e embarque; depois medir a espera com N(t₀) × 0,95 e × 1,05 | com a borda aberta (retorno com atraso), as duas esperas ficam dentro de ±50% da calibrada. Com a ilha fechada, isso não acontece (no §16, −0,7% de frota, de 4.531 para 4.500 carros, dava +80%) |
| **T-e** fora da amostra (a validação que falhou no §16) | a mesma calibração, aplicada ao 16/09 | espera média 18h–19h dentro de ±25% da TLC (no §16: 47,7 contra 4,0 min) e melhor que o controle |
| **Controle** | perfil latente constante (1.030/h), mesmo ρ total | relatado nos mesmos T-d e T-e; se ganhar do retorno com atraso, o perfil não importa e o relatório diz isso |

Se T-d falhar, a hipótese de que a borda causa o penhasco cai. A frota calibrada pela espera continua mal
condicionada por outro motivo, e o próximo passo seria mudar o alvo de calibração. Se T-d passar e T-e falhar, a
borda ajuda, mas falta peça; aí se refaz o E45c, agora sobre essa base.

### 28.6 Limites declarados

- **Vazios que saem não entram nesta etapa.** O dado não os vê, e a conservação só fixa o saldo líquido. Um
  motorista que encerra o turno e vai embora vazio fica dentro de ρ (é um retorno a menos).
- **A premissa do estoque periódico** é testável só pela tendência de vários dias úteis seguidos. O relatório
  mostra o saldo acumulado por dia antes de usar ρ.
- **O portão é o de menor custo**, não o observado (a TLC não traz a rota). Com o atrito, a escolha de ponte ou
  túnel segue o grafo.
- **Só Manhattan.** Para as cidades sem viagens (E47), o fluxo na borda tem de vir de outro lugar: o modelo
  gravitacional do E48, ou dado oficial de contagem nas entradas.

### 28.7 Etapas

| Etapa | Entrega |
| --- | --- |
| E45d0 | portões na rede de Manhattan; saldo por hora e por dia útil (checar a periodicidade); ρ e os k_d. Só relatório |
| E45d1 | motor: nascer livre, sair pelo portão, fonte de Cox nos portões; chave `boundary` desligada por padrão; T-a e T-b |
| E45d2 | T-c, T-d e T-e em Manhattan, com o controle |

**Decisões do usuário:**
1. Aprovar o desenho e os critérios.
2. Aprovar a mudança de ordem: o E45c volta depois do E45d.

**Decididas em 29/11/2026, depois do E45d0:**
- **Zona 265 ("Outside of NYC", 19% das saídas).** O portão é o mais rápido, pelo grafo com atrito a partir do
  embarque, entre Holland, Lincoln, George Washington e Henry Hudson. Fica declarado como limitação.
- **Portão das demais zonas.** É o de menor custo: o tempo no grafo dentro da ilha mais a distância do lado de fora.
  Substitui o centróide mais perto em linha reta, que pôs o JFK na Williamsburg.
- **Os vazios não se identificam, e isso não se resolve com esse dado.** A TLC só vê o saldo líquido (a "soma
  zero"). A conservação fixa o total, e o perfil é uma hipótese, testada pelas consequências (T-d e T-e).
- **Hipótese guardada para depois do E45d2:** o atrito cresce com o fluxo de borda da zona. Isso explicaria o viés
  do E44 nas viagens curtas do Brooklyn. Vai ter seção própria, com critério registrado antes.

### 28.8 O contrato de contorno: o que transfere para uma cidade sem dado

> Pedido de 29/11/2026: o estudo de Manhattan é muito específico. O que importa é a metodologia que constrói as
> estruturas que caracterizam uma cidade. As condições de contorno do simulador têm de ficar anotadas de forma que,
> num mapa sem dado de viagem, se consiga ao menos montar a estrutura da cidade e gerar a simulação mais adequada
> possível.

**Princípio.** O motor nunca lê a TLC. Ele recebe uma condição de contorno genérica:
- os **portões**;
- os **nascimentos**: carros que aparecem livres num nó e numa hora, ocupados ao chegar ou vazios;
- os **pedidos de saída**: pedidos cujo destino é um portão, depois dos quais o carro sai da frota.

De onde vem cada peça depende da cidade. Em Nova York vem do dado (camada 2). Numa cidade sem viagens, vem da
estrutura (camada 1) mais um modelo aprendido em Nova York.

| Peça | O que é | Invariante ou aprendida? | Em Manhattan (treino) | Numa cidade sem viagens |
| --- | --- | --- | --- | --- |
| **Conservação** | estoque(t) = inicial + nascimentos − saídas; o saldo do dia fecha | **invariante**: vale em qualquer cidade, é física | conferida: saldo negativo em 30 de 30 dias, fechado pelos vazios | aplicada igual: fixa o fluxo latente a partir dos fluxos previstos |
| **Portões** | onde as vias principais cruzam a divisa | **estrutura** (camada 1) | 19 portões pelo OSM (E45d0) | o mesmo código, só com o OSM |
| **Classe do portão** | tipo de via, faixas, ponte, túnel, divisa seca | estrutura | do OSM | do OSM |
| **Polos especiais** | aeroportos, rodoviárias, grandes estações (o "efeito Guarulhos") | estrutura | JFK, LaGuardia e Newark: 5% das saídas só para Newark | `aeroway=aerodrome` e estações do OSM |
| **O que há do outro lado** | massa de atividade além de cada portão: população, empregos, pontos de interesse | estrutura (Overture e censo, como no §24) | as zonas da TLC fora da ilha | Overture e censo dos municípios vizinhos |
| **Fluxo ocupado por portão e hora** | quantos entram e saem com passageiro | **aprendida** | medido na TLC | previsto por um modelo gravitacional: massa de dentro × massa de fora × e^(−β·custo), com β e o perfil horário aprendidos em NY (liga com o E48) |
| **ρ e o atraso de retorno** | fração que volta vazia; corrida lá fora mais a volta | aprendida | ρ = 0,34; atrasos por destino (E45d0) | ρ levado de NY como parâmetro; o atraso pelo custo no grafo até o polo do outro lado |
| **Estoque inicial** | carros dentro da região no começo da janela | calibrado | calibrado pela espera (T-d) | parâmetro de cenário, ou a variável de decisão: é o N\* do projeto |

**Como testar a transferência sem abrir Chicago.** Nova York tem cinco distritos. Com o contrato acima, o Brooklyn
pode virar uma "cidade sem dado de borda":
1. aprender o modelo de fluxo de borda em Manhattan e no Queens;
2. prever os fluxos dos portões do Brooklyn só com a estrutura;
3. comparar com o saldo medido do Brooklyn.

Esse teste fica registrado como proposta. Ele vem depois do E45d2 e precisa de critério próprio antes de rodar.

**Consequência para o código do E45d1.**
- O motor recebe a condição de contorno como um objeto próprio, ao lado dos pedidos e sem nada de Nova York.
- A montagem a partir da TLC fica num módulo de validação separado.
- Uma montagem futura a partir da estrutura entra no mesmo lugar, sem mexer no motor.

## 29. E46: a lei de oferta no lugar da frota fixa (PROPOSTO em 29/11/2026, aguarda aprovação)

> Origem: o E45d2 falhou no T-d (frota ×0,95 → espera +370%) e no T-e (16/09: 39 contra 4,2 min). O penhasco
> ficou no mesmo lugar com a borda aberta. Pela regra do §28.5, muda o alvo da calibração.

### 29.1 O diagnóstico

Três rodadas (§17, E45c e E45d2) mostraram o mesmo penhasco. Com a oferta fixa, a espera fica em 4 a 5 min até
uma frota crítica perto de 5.000 carros, e abaixo dela vai para 15 a 40 min. Isso é a teoria de filas: com oferta
fixa e utilização perto de 1, a espera explode. Calibrar o número de carros pela espera, perto desse ponto, é mal
condicionado por natureza.

A TLC mostra outra coisa. O 09/09 e o 16/09 têm cargas um pouco diferentes e quase a mesma espera (4,33 e 4,18 min).
Algo no sistema real devolve a espera para perto do mesmo nível. O E45d2 abriu a borda, mas os nascimentos seguem
uma agenda fixa e não sabem se há fila. Faltou a **realimentação**.

Há dois mecanismos candidatos, e eles são diferentes:

1. **A oferta responde à espera (ou ao preço dinâmico).** Motoristas entram no aplicativo quando há fila e saem
   quando ficam muito tempo parados. Isso muda o número de carros presentes.
2. **A "caça ao ganso selvagem" (*wild goose chase*).** Perto da saturação, o carro livre mais próximo está longe.
   O carro gasta mais tempo indo buscar e menos tempo levando, e a capacidade efetiva cai justo quando a demanda
   sobe. Isso cria um segundo equilíbrio ruim, com espera alta. Nosso despacho é o guloso "carro livre mais
   próximo, a qualquer distância", que é exatamente o caso que produz esse efeito. As plataformas reais limitam o
   raio de chamada.

O penhasco pode vir de um, do outro ou dos dois. O desenho separa os dois.

### 29.2 O que a literatura diz

| Trabalho | O que diz | Uso aqui |
| --- | --- | --- |
| Castillo, Knoepfle & Weyl (2017), *Surge pricing solves the wild goose chase* | com despacho sem limite e oferta escassa, o tempo de busca cresce e a capacidade cai; há equilíbrios múltiplos, e o ruim tem espera alta | o mecanismo 2; o braço "raio limitado" |
| Chen & Sheldon (2016), dados da Uber | motoristas trabalham mais horas quando há preço dinâmico: a oferta é elástica no curto prazo | a forma da lei de entrada |
| Hall, Horton & Knoepfle (2019), *Pricing in designed markets* | a oferta de horas se ajusta ao ganho por hora; a utilização volta a um nível parecido depois de choques | o que transfere é a forma do ajuste, não o nível |
| Zha, Yin & Yang (2016), *Economic analysis of ride-sourcing markets* | equilíbrio entre a espera do passageiro e o tempo parado do motorista; o modelo de encontro dá a espera em função dos carros livres | a variável que a lei observa |

As referências ficam como estão citadas e devem ser conferidas antes de entrarem no relatório.

### 29.3 A lei de oferta (genérica no motor, sem nada de Nova York)

O motor passa a aceitar uma **lei de oferta** como parte da condição de contorno do §28.8. Ela tem duas metades.

**Entrada (motorista que liga o aplicativo dentro da região).** O motor mantém uma média móvel da espera dos pedidos
atendidos, W̄(t), com constante de tempo τ_w. A taxa de entrada de carros vazios é

  λ_on(t) = λ₀ · exp(ε · (W̄(t) − W_ref) / W_ref)

- ε é a **elasticidade**: quanto a oferta reage a uma espera acima da referência.
- W_ref é a espera em que a entrada fica no nível de base λ₀.
- O carro nasce num nó sorteado entre as origens dos pedidos da última hora. É a "fila que o motorista vê" e não
  exige dado de fora.

**Saída (motorista que desliga).** Um carro livre que fica parado mais que θ minutos sai com risco μ por minuto. O
carro some como na saída pela borda (status EXITED), e a conservação do T-b continua valendo. Agora o estoque é
inicial + nascimentos (agenda e lei) − saídas (portão e desligamento).

**Parâmetros:**

| Parâmetro | Tipo (§28.8) | Valor |
| --- | --- | --- |
| τ_w | estrutural, fixo | 10 min (o motorista olha o que aconteceu há pouco) |
| θ | estrutural, fixo | 20 min parado |
| μ | estrutural, fixo | 1/30 por minuto depois de θ |
| λ₀ | **fechado pela conservação** | o fluxo que, com W̄ = W_ref, repõe os desligamentos esperados da frota inicial |
| W_ref | **aprendido** | calibrado |
| ε | **aprendido** | calibrado |

Ficam dois números aprendidos, W_ref e ε. A frota inicial N(t₀) deixa de ser calibrada: ela vira um ponto de
partida, e a lei leva o estoque ao nível que a demanda pede. Por isso o T-f abaixo testa se N(t₀) quase não importa.

**Raio de chamada.** O despacho guloso ganha um limite opcional, max_pickup_min: um pedido só chama um carro a no
máximo X minutos. Sem carro dentro do raio, o pedido espera o próximo ciclo. Isso já existe no despacho em lote e
passa a existir no guloso. O valor fica fixo em X = 10 min, porque é estrutural (vem do produto da plataforma) e não
deve ser ajustado para acertar a espera.

### 29.4 Calibração e identificação

Uma média de espera não identifica dois parâmetros: W_ref e ε se compensam. Então a calibração usa a **espera média
por hora das 16h às 20h do 09/09** (quatro números da TLC). A demanda sobe ao longo da tarde, e a resposta da espera
a essa subida separa o nível (W_ref) do ganho (ε).

- Grade: ε ∈ {0; 0,5; 1; 2; 4}, W_ref em passos de 0,5 min entre 2 e 8 min. São 65 pontos com 1 semente, cerca de
  3,5 h com 1 processo.
- Escolha: o ponto com o menor erro médio absoluto nas quatro horas.
- Os 3 melhores pontos são refeitos com 3 sementes, e fica o de menor erro médio.
- ε = 0 é a oferta sem resposta, o controle, dentro da mesma grade.

### 29.5 Os braços

| Braço | Lei de oferta | Raio de chamada | O que isola |
| --- | --- | --- | --- |
| **A** controle | não | não | o E45d2 (já rodado; recalibrado por hora para comparar igual) |
| **B** raio | não | 10 min | só o mecanismo 2 |
| **C** lei | sim | não | só o mecanismo 1 |
| **D** lei + raio | sim | 10 min | os dois |

Todos usam a borda do E45d2 (retorno com atraso), atrito e embarque da tarde, sem o atraso de aceite. Nos braços A
e B, que não têm a lei, o calibrado continua sendo N(t₀), agora pelas quatro horas.

### 29.6 Testes (registrados antes do código)

| Teste | O que mede | Critério |
| --- | --- | --- |
| **T-a** desligado | sem lei e sem raio | suíte e logs de referência idênticos |
| **T-b'** conservação | estoque = inicial + nascidos (agenda e lei) − saídos (portão e desligamento), em cada instante, na rede de mentira | igualdade exata |
| **T-f** bem condicionado (o penhasco sumiu?) | com os parâmetros calibrados, mudar N(t₀) para ×0,8 e ×1,2 | espera média 18h–19h dentro de ±25% da calibrada (mais exigente que o T-d: ±20% de frota, não ±5%) |
| **T-g** fora da amostra | os mesmos parâmetros em 16/09 | espera média 18h–19h dentro de ±25% da TLC |
| **T-h** vários dias | os mesmos parâmetros nos outros dias úteis de setembro (sem o 09/09 e o 16/09), 1 semente | em pelo menos 80% dos dias, espera 18h–19h dentro de ±25% da TLC; desvio-padrão entre dias, na simulação, no máximo o dobro do da TLC |
| **T-c'** saídas pela borda | saídas atendidas por hora no 09/09 | dentro de ±10% em todas as horas (no E45d2: −33% às 19h) |
| **Plausibilidade** (relatada, não é critério) | carros presentes por hora e horas ligadas por carro | comparadas com a ordem de grandeza dos relatórios agregados da TLC (veículos distintos por dia), que não separam Manhattan |

**Como ler o resultado:**
- **B passa, C não:** o penhasco é do despacho (caça ao ganso). A lei não é necessária para a espera, e o raio vira
  peça estrutural do contrato.
- **C passa, B não:** o penhasco é da oferta fixa. A lei é a peça aprendida que transfere.
- **Só D passa:** os dois mecanismos contam.
- **Nenhum passa no T-f:** a instabilidade vem de outro lugar (por exemplo, do atrito que cresce com o fluxo de
  borda, a hipótese guardada no §28.7). Para tudo e volta ao PERCURSO antes de outra tentativa.
- **Passa no T-f e falha no T-g ou no T-h:** a calibração ficou estável, mas falta peça. Só então se refaz o E45c
  (atraso de aceite) sobre essa base.

### 29.7 O que transfere (linhas novas no contrato do §28.8)

| Peça | Invariante ou aprendida? | Em Manhattan (treino) | Numa cidade sem viagens |
| --- | --- | --- | --- |
| **Forma da lei de oferta** | invariante (é o modelo) | entrada exponencial na espera, saída por tempo parado | a mesma |
| **τ_w, θ, μ e o raio** | estrutural, fixo | valores do §29.3 | os mesmos |
| **ε (elasticidade)** | aprendida; hipótese: parecida entre cidades | calibrada | levada de NY |
| **W_ref** | aprendida; hipótese: local (depende do mercado) | calibrada | parâmetro de cenário, com faixa de sensibilidade |

Com a lei ligada, o N\* do projeto (a frota mínima) muda de sentido. Deixa de ser "quantos carros pôr" e passa a ser
"quantos carros a lei põe no pico", ou o teto de frota que se impõe à lei. Isso fica para a decisão 3.

### 29.8 Limites declarados

- **Sem preço.** A lei responde à espera, que é o que o motor vê. Na realidade, o motorista vê o preço dinâmico, e o
  preço segue a fila. Aqui a espera faz o papel do preço.
- **A TLC não mostra os motoristas ligados.** A lei é identificada só pelas consequências na espera, nunca pela
  oferta observada. Por isso a plausibilidade é só relatada.
- **Dois parâmetros aprendidos com quatro números de um dia** é pouco. Por isso o T-h usa os outros dias úteis.
- **O raio fixo em 10 min é uma escolha**, não uma medida. O relatório mostra a sensibilidade em 6 e 15 min, só no
  braço que passar.

### 29.9 Etapas e custo

| Etapa | Entrega | Custo (1 processo) |
| --- | --- | --- |
| E46a | motor: lei de oferta e raio no despacho guloso, chaves desligadas por padrão; T-a e T-b' | código e testes |
| E46b | braço B (só raio): calibração por hora no 09/09; T-f, T-g e T-c' | cerca de 1,5 h |
| E46c | braços C e D: grade, 3 melhores com 3 sementes; T-f, T-g e T-c' | cerca de 8 h |
| E46d | T-h no braço que passar no T-f e no T-g | cerca de 1 h por braço |

O B roda primeiro, porque é o mais barato e já separa os mecanismos. Se ele passar no T-f, a lei pode não ser
necessária, e o C e o D rodam só para comparação.

**Decisões do usuário:**
1. Aprovar o desenho, os quatro braços e os critérios (T-f a ±25% com ±20% de frota; T-g e T-h a ±25%).
2. Aprovar os valores fixos (τ_w = 10 min, θ = 20 min, μ = 1/30 por minuto, raio = 10 min), ou trocar algum antes
   de rodar.
3. O sentido do N\* com a lei ligada: o pico que a lei produz, ou um teto de frota imposto à lei.
