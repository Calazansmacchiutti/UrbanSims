# Visualização

> Como a simulação vira imagem. Arquitetura: [ARQUITETURA.md](ARQUITETURA.md) · Entregáveis: [ENTREGAVEIS.md](ENTREGAVEIS.md)

## 1. Princípio: replay a partir do log, nunca dentro do motor

O motor grava o EventLog (M0.3). O visualizador apenas reproduz esse log depois. Por três razões:

- **Velocidade:** a bisseção de N\* roda centenas de réplicas. Desenhar cada uma tornaria a busca inviável.
- **Escolha:** só as réplicas que interessam são assistidas. As outras rodam sem tela.
- **Independência:** dá para trocar o visualizador (grade, mapa real, 3D) sem tocar no motor.

```mermaid
flowchart LR
    subgraph Motor["Motor SimPy (sem tela)"]
        SIM["Réplicas da bisseção de N*"]
    end
    SIM --> LOG[("EventLog<br/>trechos com rota")]
    SIM --> KPI["KPIs, N*, IC"]
    LOG --> SEL{"Escolher réplicas<br/>para assistir"}
    SEL --> PAR["Par N*−1 contra N*<br/>(mesma semente)"]
    SEL --> UNI["Réplica única"]
    PAR --> VIEW["Visualizador de replay"]
    UNI --> VIEW
    KPI --> PAINEL["Painel: KPIs ao vivo<br/>e curva atendimento × N"]
    VIEW --- PAINEL
    VIEW --> REL["Relatório M7.1<br/>link ou vídeo do replay"]
```

## 2. O que o log precisa guardar

O visualizador interpola a posição de cada veículo ao longo da rota, entre o início e o fim do trecho. O log
**não** guarda posição a cada tique, só os trechos. Isso entra como requisito do M0.3.

| Registro | Campos mínimos para o replay |
| --- | --- |
| Trecho de veículo | `vehicle_id`, `t_start`, `t_end`, `state` (livre, indo buscar, ocupado, recarregando), `route` (sequência de nós), `request_id` |
| Pedido | `request_id`, `t_request`, `origin`, `destination`, `t_assigned`, `t_pickup`, `t_dropoff` ou `t_abandon` |
| Cabeçalho | cenário (YAML), semente, N, perfil, versão do código |

## 3. A tela principal: N\*−1 contra N\*

Esta é a visão que liga a imagem à matemática. Duas réplicas com a **mesma semente** (sementes comuns): os
mesmos pedidos chegam nas mesmas horas e lugares, e a única diferença é um veículo. Num lado a espera
cresce e as pessoas desistem no pico; no outro, não. É a frota mínima vista a olho nu.

```
┌──────────── N* − 1 = 41 ────────────┬──────────── N* = 42 ────────────┐
│  · ■ ·    ●○  ■→        ✕           │  · ■ ·    ●   ■→                │
│    ■→ ●◎      ■   ●◎◎   ✕           │    ■→ ●       ■   ●             │
│  ■      ●◎◎ ■→    ✕                 │  ■      ●   ■→     ■            │
├─────────────────────────────────────┴─────────────────────────────────┤
│ 08:42  ▶ 10x   espera p90: 9.1 min ✗ | 6.4 min ✓   abandono: 8% | 3%  │
│ curva atendimento × N  ────────●───── (cursor no N atual)             │
└───────────────────────────────────────────────────────────────────────┘
```

### Vocabulário visual

| Elemento | Representação |
| --- | --- |
| Veículo livre | Bloco verde |
| Veículo indo buscar | Bloco âmbar com seta |
| Veículo ocupado | Bloco azul |
| Veículo recarregando (M3.2) | Bloco roxo |
| Pessoa esperando | Ponto com halo que cresce com a espera e muda de cor ao passar da meta |
| Desistência | ✕ vermelho que some aos poucos |
| Demanda não atendida | Mapa de calor por zona (H3 a partir do M4.4) |
| Controles | Play e pausa, velocidade (1x a 60x), relógio, salto para o pico |

O estilo é visão de cima 2D, com arte própria. Não reproduz a aparência de nenhum jogo.

## 4. Tecnologia por fase

```mermaid
flowchart TD
    G["M0.7 Grade sintética<br/>HTML + Canvas, lê o log em JSON"] -->|"M4.1 rede real"| M["M4.6 Mapa real<br/>deck.gl TripsLayer + MapLibre + mapa OSM"]
    M -.->|"só se o tráfego entrar no modelo"| T["Tráfego microscópico<br/>SUMO-GUI ou animação do UXsim"]
    G --> R["M7.1 Relatório"]
    M --> R
```

| Fase | Tecnologia | Por quê |
| --- | --- | --- |
| M0.7, grade | Um arquivo HTML com Canvas que lê o log em JSON | Nenhuma dependência; abre no navegador; dá para compartilhar |
| M4.6, cidade real | deck.gl `TripsLayer` sobre MapLibre com mapa base do OSM | Gratuito; aguenta milhares de veículos; padrão na área. Atribuição ODbL obrigatória |
| Opcional | SUMO-GUI ou as animações do UXsim | Só quando o tráfego microscópico fizer parte do cenário |

O Google Maps continua fora, pelos mesmos termos de uso da decisão anterior.

## 5. Limites

- O replay mostra **uma** réplica, que é uma amostra. A conclusão continua vindo do IC, não da imagem. O
  painel deve mostrar sempre o N\* com IC ao lado.
- Para logs grandes (cidade real, dia inteiro), o visualizador carrega só a janela de tempo pedida.

## 6. Dinâmica de agentes (E11–E14, implementada)

Quando o motorista passa a decidir para onde ir (PLANO §6), o replay precisa mostrar **o que ele viu, o que
decidiu e por quê**, além de como ele se move. O replay continua lendo só o log. Por isso cada decisão é gravada
com o motivo e a observação.

### Tela: comportamento A contra comportamento B

O par lado a lado continua, mas agora compara **comportamentos** com a mesma frota e a mesma semente,
além de N\*−1 contra N\*:

```bash
uv run urbansim replay scenarios/base.yaml --vehicles 90 --behavior segue_demanda \
    --compare-behavior segue_oportunidade --profile ride_hailing
```

Captura real (Edge sem tela) de `docs/resultados/agentes/`: à esquerda a manada, à direita o equilíbrio.

![Manada contra equilíbrio](resultados/agentes/captura_manada_x_equilibrio.png)

Esboço original:

```
┌──────── parado · N = 113 ────────────┬──────── segue_demanda · N = 113 ─────┐
│ ▒▒▒▒▒▒▒░░░        ■ ■   ■            │ ▒▒▒▒▒▒▒░░░                           │
│ ▒▒▓▓▓▒▒░░  ●◎        ■     ■         │ ▒▒▓▓▓▒▒░░ ■■■●   ◁┄┄┄■               │
│ ▒▒▓▓▓▒▒░░ ●◎◎   ■         ■          │ ▒▒▓▓▓▒▒░░ ■■ ●  ◁┄┄┄┄┄┄■             │
│ ▒▒▒▒▒▒▒░░░     ■     ■          ■    │ ▒▒▒▒▒▒▒░░░ ■                         │
├──────────────────────────────────────┴──────────────────────────────────────┤
│ 02:31 ▶ 10x   livres no centro: 4 | 21   espera p90: 7.4 ✗ | 5.9 ✓          │
│ [x] mapa de calor que o motorista vê   [x] intenções   [ ] só carros livres  │
└─────────────────────────────────────────────────────────────────────────────┘
  ▒▓ calor dos pedidos recentes   ■ carro livre   ◁┄┄■ reposicionando até o destino
```

### Clicar num carro: a ficha do agente

Captura real: o motorista 7 nos dois lados do par (parado à esquerda, `segue_oportunidade` à direita).

![Ficha do motorista](resultados/agentes/captura_ficha_do_motorista.png)

Esboço original:

```
┌─ Motorista 47 ──────────────────────────────────────────────────────────┐
│ linha do tempo  ░░██████▒▒░░░░▶▶▶▶██████░░▶▶██████████                  │
│                 livre  ocupado  buscando  reposicionando                │
│                                                                         │
│ 02:14  ficou livre em (18, 3), periferia                                │
│ 02:14  observou: zona centro 14 pedidos/15 min, zona atual 0            │
│ 02:14  decidiu: ir para o centro, 6,1 km (ganho esperado compensa)      │
│ 02:22  chamado no meio do caminho, pedido #812, a 0,5 km                │
│ corridas: 9   km vazio: 23,4   tempo livre: 31%                         │
└─────────────────────────────────────────────────────────────────────────┘
```

### Elementos novos no vocabulário visual

| Elemento | Representação |
| --- | --- |
| Veículo reposicionando | Bloco verde-claro com seta tracejada até o destino escolhido |
| Intenção | Linha fina tracejada do carro ao destino; some quando ele chega ou é chamado |
| O que o motorista vê | Mapa de calor dos pedidos recentes por zona, ligável e desligável |
| Decisão | Pulso curto no carro no instante da decisão |
| Ficha do agente | Linha do tempo de estados, decisões com motivo, corridas e km vazio |
| Livres por zona | Barras ao longo do tempo: carros livres no centro contra na periferia, nos dois lados do par |

### Como isso ajuda a ler a matemática

- **A causa do N\* alto fica visível:** no lado `parado`, os carros livres se acumulam na periferia enquanto o
  calor está no centro.
- **O efeito manada também:** se todos os motoristas correm para o mesmo ponto, a linha de intenções vira um
  feixe e as barras de livres por zona oscilam. Esse é o sinal para a fase multiagente (PLANO §6.5).
- **Uma decisão errada pode ser investigada:** a ficha mostra o que o motorista sabia quando decidiu.

Na fase multiagente, a mesma ficha ganha as interações (quem ele viu, a que reagiu). O visualizador muda pouco,
porque tudo continua vindo do log.

## 7. Rede real (E31, Cachoeirinha)

O mesmo visualizador desenha a cidade real: as ruas da versão do OSM ao fundo, a tela no formato da cidade e os
carros andando trecho a trecho, cada um no tempo da sua rua. O subtítulo traz a versão da rede e a atribuição
do OpenStreetMap.

![Cachoeirinha: parado contra segue_oportunidade, N = 14](resultados/cachoeirinha_ride_hailing_agentes/captura_replay_rede_real.png)

Mesma semente nos dois lados: à esquerda os motoristas ficam parados (p90 de 8,8 min, não cumpre a meta de 7),
à direita eles se reposicionam (5,8 min, cumpre). As zonas laranja são o mapa de calor que o motorista vê; as
setas tracejadas, os destinos que ele escolheu.

## 8. Como rodar ao vivo

O replay não roda a simulação enquanto você assiste. Ele **grava uma réplica inteira em cerca de 2 segundos** e
depois toca o filme num HTML que abre em qualquer navegador, sem servidor e sem internet. Para "rodar ao vivo",
você gera e abre na hora.

### Passo a passo (no terminal, na pasta do projeto)

```bash
# 1. Um replay de um cenário, numa frota escolhida
uv run urbansim replay scenarios/cachoeirinha.yaml --vehicles 14 --profile ride_hailing

# 2. Dois comportamentos lado a lado, mesma frota e mesma semente
uv run urbansim replay scenarios/cachoeirinha.yaml --vehicles 14 --compare-behavior segue_oportunidade --profile ride_hailing

# 3. Duas frotas lado a lado (o que um carro a menos muda)
uv run urbansim replay scenarios/cachoeirinha.yaml --vehicles 13 --compare 15 --behavior segue_oportunidade --profile ride_hailing

# 4. Outra réplica (outro sorteio de pedidos)
uv run urbansim replay scenarios/cachoeirinha.yaml --vehicles 14 --seed 7 --profile ride_hailing
```

O comando imprime o caminho do arquivo (`outputs/cachoeirinha_replay_....html`). Para abrir direto do terminal:

```powershell
start outputs\cachoeirinha_replay_parado14_segue_oportunidade14_s0.html
```

Troque `scenarios/cachoeirinha.yaml` por `scenarios/base.yaml` (a grade), `centro_movel.yaml`, `demanda_baixa.yaml`
ou `despacho_lote.yaml`. `--behavior` aceita `parado`, `segue_demanda`, `segue_oportunidade` e `plataforma`.
`--profile ride_hailing` faz o painel mostrar a meta e o selo "cumpre / não cumpre".

### Controles na tela

| Controle | O que faz |
| --- | --- |
| ▶ Play / ❚❚ Pausa | toca o filme a partir do relógio atual |
| Barra de tempo | arrasta para qualquer minuto do horizonte |
| velocidade | minutos simulados por segundo de filme |
| Ir para a janela de medição | pula para o pico (a borda azul aparece enquanto o relógio está na janela) |
| mapa de calor / intenções | liga e desliga as zonas laranja e as setas de reposicionamento |
| clicar num carro | abre a ficha do motorista: linha do tempo, km vazio, últimas decisões e o que ele viu |

### Outra cidade

```bash
uv run urbansim network fetch --query "São José dos Campos, São Paulo, Brasil" --place sao-jose-dos-campos-sp
uv run urbansim network list
```

Copie `scenarios/cachoeirinha.yaml`, troque `place` e `version` pelo que o `fetch` imprimiu e ajuste a demanda
(`per_hour`) à área da cidade. O primeiro `fetch` de uma cidade leva alguns minutos (servidor do OSM); os
seguintes usam o cache.

**Se o servidor do OSM não responder** (o público, overpass-api.de, às vezes fica sobrecarregado), use um espelho:

```powershell
$env:URBANSIM_OVERPASS_URL = "https://maps.mail.ru/osm/tools/overpass/api"
uv run urbansim network fetch --query "City of Westminster, London, England, United Kingdom" --place london-westminster
```

Assim foi baixado Londres (borough de Westminster, versão `4a6c8f7fc136`); veja `scenarios/londres_westminster.yaml`.

![Londres, Westminster: parado contra segue_oportunidade, N = 32](resultados/londres_westminster_ride_hailing_agentes/captura_replay.png)
