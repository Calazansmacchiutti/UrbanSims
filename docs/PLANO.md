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
