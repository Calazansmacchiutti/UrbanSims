# UrbanSim

Plataforma de simulação de mobilidade urbana sob demanda, construída sobre **SimPy**:
demanda sintética, frota de veículos, despacho plugável e avaliação de estratégias.

## Documentação

- [docs/ARQUITETURA.md](docs/ARQUITETURA.md): fluxograma dos elementos lógicos, pacote-alvo, contratos
- [docs/ENTREGAVEIS.md](docs/ENTREGAVEIS.md): macro e micro entregáveis, portões, repositórios de apoio
- [docs/LITERATURA.md](docs/LITERATURA.md): revisão de literatura ligada aos blocos da arquitetura
- [docs/DECISOES.md](docs/DECISOES.md): decisões tomadas, perfis de serviço e o que segue aberto
- [docs/PLANO.md](docs/PLANO.md): etapas E0–E10 até o primeiro resultado, metas visíveis e testes
- [docs/VISUALIZACAO.md](docs/VISUALIZACAO.md): replay do log, tela N*−1 contra N*, tecnologia por fase
- [docs/REQUISITOS.md](docs/REQUISITOS.md): ambiente, dependências, dados, requisitos e pendências antes do M0
- `docs/diagramas.html`: os fluxogramas renderizados no navegador (`uv run python scripts/render_diagrams.py`)

## Arquitetura (protótipo atual)

```
Gerador de demanda ─┐      ┌──────── Motor SimPy ────────┐
                    ├────▶ │ Pedidos → Operador → Veículos│ ───▶ Métricas ───▶ Experimentos
Rede viária ────────┘      └──────────────▲───────────────┘
                                          │
                              Políticas de despacho (trocável)
```

| Módulo | Papel |
| --- | --- |
| `config.py` | `SimConfig`: parâmetros do cenário (tempo em minutos) |
| `network.py` | `GridNetwork`: grade sintética, distância de Manhattan. Fase 2: OSMnx |
| `demand.py` | Poisson não homogêneo (thinning), origens concentradas no centro |
| `entities.py` | `Request` e `Vehicle` com seus estados |
| `simulation.py` | Processos SimPy: chegada, paciência, viagem, laço de lote |
| `dispatch/` | `DispatchPolicy` + `nearest` (guloso) e `batch` (húngaro) |
| `metrics.py` | KPIs: atendimento, abandono, espera média/p90, km vazio, utilização |
| `experiments.py` | Compara políticas com as mesmas sementes (números aleatórios comuns) |

## Uso

```bash
uv sync
uv run pytest
uv run urbansim --vehicles 50 --demand 120 --seeds 5
```

## Nova política

```python
from urbansim.dispatch import DispatchPolicy

class MinhaPolitica(DispatchPolicy):
    name = "minha"
    batch_interval = 2.0          # None = decide a cada evento

    def assign(self, now, requests, vehicles, network):
        return [(vehicles[0], requests[0])]  # pares (veículo, pedido)
```

## Roteiro

1. Núcleo SimPy com grade sintética e duas políticas (este repositório).
2. Rede real com OSMnx e zonas H3; demanda calibrada em dados públicos.
3. Ambiente Gymnasium e PPO para rebalanceamento.
4. PettingZoo e MARL; tráfego com UXsim ou SUMO.
