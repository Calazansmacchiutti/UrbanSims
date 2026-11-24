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
