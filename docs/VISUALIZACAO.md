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
