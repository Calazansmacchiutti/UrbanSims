# UrbanSim

Plataforma de **dimensionamento de frotas** sob demanda, construída sobre **SimPy**: dado um cenário
(cidade, demanda, política de despacho) e uma meta de serviço, encontra a **menor frota N\*** que cumpre a
meta, com intervalo de confiança, piso teórico com futuro conhecido e replay visual.

**Primeiro resultado:** [docs/resultados/](docs/resultados/) (relatório, curvas e replays do perfil
`ride_hailing` no cenário base).

**Motoristas como agentes:** [docs/resultados/base_ride_hailing_agentes/](docs/resultados/base_ride_hailing_agentes/relatorio.md)
(N\* cai de 111 para 79 quando o motorista livre escolhe a zona vendo pedidos e carros livres).

## Dashboard

All results in one page, in English, with tabs for live replays, fleet sizing, driver behavior, A/B experiments,
theory checks, real-data validation (Manhattan) and cities. It opens offline as plain files:

```bash
uv run urbansim verify --json docs/resultados/verificacao/resultado.json   # theory checks for the dashboard
uv run urbansim site                                                       # writes site/index.html
```

Every number comes from a result file in `docs/resultados/`. On GitHub, `.github/workflows/pages.yml` publishes
`site/` to GitHub Pages (one-time setup: Settings → Pages → Source: GitHub Actions). The visual template
(`src/urbansim/site/assets/theme.css` and `charts.js`) follows calazansmacchiutti.github.io and can be reused in
other projects. Plan: [docs/PLANO.md §19](docs/PLANO.md).

## Documentação

- [docs/PLANO.md](docs/PLANO.md): etapas E0–E10 até o primeiro resultado, com o que foi entregue em cada uma
- [docs/ARQUITETURA.md](docs/ARQUITETURA.md): fluxograma dos elementos lógicos, pacote-alvo, contratos
- [docs/ENTREGAVEIS.md](docs/ENTREGAVEIS.md): macro e micro entregáveis, portões, repositórios de apoio
- [docs/LITERATURA.md](docs/LITERATURA.md): revisão de literatura ligada aos blocos da arquitetura
- [docs/DECISOES.md](docs/DECISOES.md): decisões tomadas, perfis de serviço e o que segue aberto
- [docs/MULTIAGENTE.md](docs/MULTIAGENTE.md): como escalar para vários agentes numa zona de interação
- [docs/VISUALIZACAO.md](docs/VISUALIZACAO.md): replay do log, tela N*−1 contra N*, tecnologia por fase
- [docs/REQUISITOS.md](docs/REQUISITOS.md): ambiente, dependências, dados, requisitos e pendências
- `docs/diagramas.html`: os fluxogramas renderizados no navegador (`uv run python scripts/render_diagrams.py`)

## Uso

```bash
uv sync
uv run pytest                      # 100+ testes; -m verification roda só a suíte V1–V5
uv run urbansim verify             # V1 Erlang C, V2 lei de busca, V3 Little, V5 sementes comuns, V6 equilíbrio

uv run urbansim run scenarios/base.yaml                  # uma réplica, KPIs na janela de pico
uv run urbansim run scenarios/base.yaml --ci             # réplicas adaptativas com IC de 95%
uv run urbansim run scenarios/base.yaml --save           # grava o EventLog em outputs/
uv run urbansim replay scenarios/base.yaml --vehicles 80 --compare 113   # HTML lado a lado
uv run urbansim sweep scenarios/base.yaml --n 60:160:10 --profile ride_hailing --workers 8
uv run urbansim size scenarios/base.yaml --profile ride_hailing --workers 12   # N* + relatório
uv run urbansim compare scenarios/base.yaml --workers 12   # N* por comportamento dos motoristas
uv run urbansim replay scenarios/base.yaml --vehicles 90 --behavior segue_demanda --compare-behavior segue_oportunidade
```

Cenários ficam em `scenarios/*.yaml` e são validados por esquema (campo desconhecido, tipo errado ou horário
sem aspas são erro). Unidades: minutos, km, km/h, pedidos por hora.

## Pacote

```
src/urbansim/
├── config.py              SimConfig: parâmetros internos do motor
├── tolerances.py          tolerâncias numéricas (PROVISÓRIAS, P2) num só lugar
├── core/
│   ├── engine.py          processos SimPy; grava tudo no EventLog
│   ├── scheduler.py       DecisionScheduler: por evento, periódico, autoagendado
│   ├── eventlog.py        trechos com rota, pedidos, eventos, amostras por minuto
│   ├── kpis.py            KPIs só a partir do log, numa janela de medição
│   └── entities.py        Request, Vehicle
├── world/                 grade sintética (rota e tempo de viagem), demanda por thinning
├── policies/dispatch/     nearest (guloso), batch (húngaro)
├── agents/                motoristas como agentes: zona mediadora, segue_demanda,
│                          segue_oportunidade, plataforma (PLANO §6, MULTIAGENTE.md)
├── experiments/
│   ├── scenario.py        cenário YAML validado por pydantic
│   └── replications.py    réplicas adaptativas com IC
├── sizing/
│   ├── profiles.py        ride_hailing, transporte_sob_demanda, locadora
│   ├── sweep.py           curva serviço × N, cache e execução paralela
│   ├── bisection.py       FleetSizer: N* com IC por bootstrap
│   ├── offline_bound.py   piso com futuro conhecido (Vazifeh 2018) e V4
│   └── analytic.py        faixa inicial pela carga oferecida
├── verification/          V1, V2, V3, V5, V6 (equilíbrio em duas zonas)
└── analysis/              MSER-5, replay (HTML + Canvas), gráficos SVG, relatório
```

## Nova política

```python
from urbansim.policies.dispatch import DispatchPolicy


class MinhaPolitica(DispatchPolicy):
    name = "minha"
    batch_interval = 2.0  # None = decide a cada evento; número = lote a cada N minutos

    def assign(self, now, requests, vehicles, network):
        return [(vehicles[0], requests[0])]  # pares (veículo, pedido)
```

Para decidir em instantes escolhidos pela própria política, sobrescreva `timing` com
`DecisionTiming.SELF_SCHEDULED` e `decide(state)` devolvendo `(pares, próximo_instante)`.

## Próximos passos

M2 (rebalanceamento, lote, pooling, paciência estocástica), M3 (turnos, energia e recarga) e M4 (cidade real
com OSMnx) correm em paralelo. Ver [docs/ENTREGAVEIS.md](docs/ENTREGAVEIS.md).
