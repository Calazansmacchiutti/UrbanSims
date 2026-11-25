# Decisões do projeto

> Log de decisões. Cada linha registra o que foi decidido, a evidência e o que continua aberto.
> Arquitetura: [ARQUITETURA.md](ARQUITETURA.md) · Entregáveis: [ENTREGAVEIS.md](ENTREGAVEIS.md) · Literatura: [LITERATURA.md](LITERATURA.md)

## Decisões tomadas (23/11/2026)

| # | Decisão | Escolha | Evidência |
| --- | --- | --- | --- |
| D1 | Público-alvo | **Os quatro tipos de cliente.** A plataforma se posiciona como ferramenta de planejamento (como a Via e a Spare) e atende locadoras de frota, plataformas de ride-hailing e transporte público sob demanda através de **perfis de serviço** | Mercado com os quatro perfis (ver abaixo) |
| D2 | Meta de serviço (A1) | **Preset por perfil**, e não um número único. Valores iniciais na tabela de perfis | Alonso-Mora 2017 (2, 5 e 7 min); Via (4–6 min urbano, ~15 min rural); metas de agências dos EUA (≤ 15 min) |
| D3 | Frota elétrica (A3) | **Eixo de cenário em todos os perfis.** Recarga (M3.2) entra no caminho crítico do perfil `locadora` | 99: frota eletrificada e locação de elétricos a motoristas; Uber Electric; projeção da McKinsey para 2040 |
| D4 | Regime de medição (A5) | **A janela de pico é um regime próprio**, medida separadamente. O dia inteiro entra só para custo e utilização | É o pico que dimensiona a frota; MSER-5 supõe estacionariedade, e o pico não é estacionário |
| D5 | Diferencial | **Pergunta inversa com incerteza**: a menor frota que cumpre a meta, com IC, piso teórico e frota robusta. Os construtores públicos de fornecedores parecem fazer o caminho direto (escolher a frota e ver os KPIs) | Descrições públicas da Via e da Spare; as ferramentas internas não foram vistas |

| D6 | Formato de cenário | **YAML lido com `safe_load` e validado por esquema pydantic.** O `pyproject.toml` continua em TOML. Hydra fica de fora; OmegaConf é opção futura para composição no M5 | YAML é o padrão em configuração de experimentos de ML/RL e permite composição (âncoras). O risco de conversão implícita do YAML 1.1 (`7:30` vira 450) é coberto pela validação |

## Perfis de serviço

Cada perfil é uma configuração (`ServiceProfile`) e não um código separado: o mesmo motor e o mesmo
FleetSizer atendem todos. Os valores marcados como *proposta* não vêm de nenhuma fonte e precisam ser
validados.

| Perfil | Cliente | Pergunta de frota | Meta inicial | Veículo e pooling | Oferta | Custo dominante | Unidade de N\* |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `locadora` | Locadoras que alugam carros a motoristas de aplicativo | Quantos carros comprar, quantos elétricos, quantos carregadores | Meta do ride-hailing sobre a fatia de demanda atendida + utilização ≥ 60% (*proposta*) | Carro, 1–4 lugares; pooling opcional | Carros alugados; motoristas com turnos longos | Capex, energia, carregadores | Carros comprados |
| `ride_hailing` | Plataformas (99, Uber) | Quantos motoristas ativos por hora e onde posicioná-los | Espera p90 ≤ 7 min, abandono ≤ 5% (*proposta*, apoiada em Alonso-Mora 2017) | Carro, 1–4 lugares; pooling opcional | Motoristas com turnos voluntários | Hora de motorista e incentivo | Motoristas ativos por hora |
| `transporte_sob_demanda` | Prefeituras e operadoras (SPTrans, Teu Bus) | Quantas vans contratar por zona e horário | Espera p90 ≤ 15 min, abandono ≤ 10% (*proposta*, apoiada na Via e em agências dos EUA) | Van, 8–15 lugares; **pooling obrigatório**; pontos virtuais de embarque | Turnos fixos contratados | Custo por veículo-hora | Veículos-hora contratados |

O quarto tipo de cliente, **fornecedores de software de planejamento**, não é um perfil: é o papel da própria
plataforma. Ele traz três requisitos de produto: receber qualquer cidade pelo OSM, comparar cenários lado a
lado e entregar um relatório que quem planeja consiga usar.

## Continua aberto

| # | Decisão | Por que ainda não | Próximo passo |
| --- | --- | --- | --- |
| A2 | Cidade-alvo da validação | Depende de achar um serviço real com dados públicos | Levantar dados do Teu Bus (Cachoeirinha, RS) e do estudo de São José dos Campos |
| A4 | Tempo de viagem na rede real | Custo medido no M4.1 (E31): tabela de todos os pares em 0,45 s e 0,03 a 0,15 s por réplica em Cachoeirinha, mais barato que a grade do base. Falta calibrar a velocidade: hoje é a do OSM em fluxo livre (`speed_factor` = 1) | Calibrar `speed_factor` com tempos observados (Teu Bus ou um serviço de rotas) |
| A6 | Paralelismo | Depende do tamanho da carteira | Medir no M5.2 |
| — | Valores das metas | São propostas | Validar com fontes de cada perfil ou com um cliente real |

## Fontes

- [Alonso-Mora et al. 2017](https://doi.org/10.1073/pnas.1611675114) e a [patente derivada](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11619951) com os valores de espera máxima testados
- [Via: tempos de espera aceitáveis](https://its-australia.com.au/news/how-to-design-an-on-demand-mobility-service-riders-love) · [National Academies: metas de agências](https://nap.nationalacademies.org/resource/29519/9780309748650_508.pdf)
- [99 e Seteloc: locação de elétricos](https://99app.com/newsroom/99-e-seteloc-disponibilizam-400-veiculos-eletricos-para-locacao-de-motoristas-parceiros-em-7-cidades-brasileiras/) · [Uber Electric](https://www.tecmundo.com.br/mercado/410141-uber-lanca-nova-categoria-com-veiculos-100-eletricos-em-brasilia-e-curitiba.htm) · [Projeção da McKinsey](https://www.portaldotransito.com.br/noticias/mobilidade-e-tecnologia/cinco-motivos-pelos-quais-os-apps-devem-liderar-a-eletrificacao-no-brasil/?noamp=mobile)
- [SPTrans: transporte sob demanda](https://diariodotransporte.com.br/2025/01/23/sptrans-prepara-introducao-de-transporte-sob-demanda-em-sao-paulo/) · [Estudo de referência de São José dos Campos](https://www.sjc.sp.gov.br/media/141228/relatorio-de-benchmark-das-principais-iniciativas-voltadas-a-melhoria-do-transporte-publico.pdf)
- [Spare Realize](https://blog.sparelabs.com/the-power-of-realize/)
