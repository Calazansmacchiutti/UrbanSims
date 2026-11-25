# Pesquisa: dados abertos para validar Westminster (Londres)

> Feita em 25/11/2026 (busca na web). Pergunta: o que existe em Londres para validar o cenário de Westminster,
> como os dados da TLC fizeram em Manhattan ([PLANO.md](PLANO.md) §16–17)?

## 1. O que existe

| O que o projeto precisa | Em Nova York (TLC) | Em Londres | Fonte |
| --- | --- | --- | --- |
| **Viagens de aplicativo com hora do pedido e do carro no local** | sim, todo mês, por zona | **não existe em dado aberto.** Numa resposta de 2026 a um pedido pela Lei de Acesso à Informação (FOI), a TfL diz que não tem dados de onde os carros de aplicativo operam: quem tem são as operadoras, que não são obrigadas a responder FOI. A TfL pede ao governo poder para exigir esses dados | [FOI à TfL](https://www.whatdotheyknow.com/request/request_for_phv_data_for_academi), [TfL aos deputados](https://www.taxi-point.co.uk/post/taxi-and-phv-inquiry-tfl-urges-mandatory-data-sharing-powers-in-latest-evidence-to-mps) |
| **Velocidade nas vias** | sai das próprias viagens (`trip_time`, `trip_miles`) | **sim, agregada:** o Departamento de Transportes (DfT) publica velocidade média e atraso nas vias "A" por autoridade local, por período do dia (tabelas CGN0503 e CGN0504; por via desde 2021). Londres tem as menores velocidades da Inglaterra: 14,4 mph na média da Grande Londres em 2022, 8,3 mph em Camden em 2021 | [DfT CGN05](https://www.gov.uk/government/statistical-data-sets/average-speed-and-delay-on-local-a-roads-cgn05), [relatório 2022](https://gov.uk/government/statistics/travel-time-measures-for-the-strategic-road-network-and-local-a-roads-january-to-december-2022/travel-time-measures-for-local-a-roads-january-to-december-2022-report), [relatório 2021](https://www.gov.uk/government/statistics/travel-time-measures-for-the-strategic-road-network-and-local-a-roads-january-to-december-2021/travel-time-measures-for-local-a-roads-january-to-december-2021-report) |
| Velocidade por período no centro | — | relatórios Travel in London da TfL: velocidade média por período e área (2019–2024), com aviso de quebra de série | [Travel in London 2025](https://content.tfl.gov.uk/travel-in-london-2025-road-traffic-trends-acc.pdf) |
| Volume de corridas de aplicativo | por viagem | só participação modal agregada (Travel in London); licenças de motoristas e veículos, sem local de operação | [TfL open data](https://tfl.gov.uk/info-for/open-data-users/our-open-data) |
| Tempos de viagem entre zonas | — | o Uber Movement teve tempos entre zonas de Londres (2016 em diante) e velocidades por rua (2019). **Não confirmei se ainda está disponível** | [lançamento em Londres](https://www.uber.com/en-GB/newsroom/launching-uber-movement-london) |

Atenção: a série do DfT tem quebra em abril de 2025 (mudou a amostra de veículos); 2025 não se compara com anos
anteriores.

## 2. O que dá para fazer em Westminster

```mermaid
flowchart LR
    M["Manhattan<br/>(dado por viagem)"] -->|"mede o que é<br/>comportamento do serviço"| K["Conhecimento que viaja:<br/>custo fixo da viagem,<br/>atraso de casamento e aceite,<br/>método de validação"]
    L["Westminster<br/>(dado agregado)"] -->|"mede o que é<br/>da cidade"| V["velocidade por período<br/>(DfT, TfL)"]
    K --> W["Cenário de Westminster<br/>calibrado em parte"]
    V --> W
    W --> D["Declarar: velocidade validada;<br/>espera transferida, não validada"]
```

1. **Calibrar a velocidade** de Westminster (o `speed_factor`) com a velocidade média do DfT ou da TfL no período
   de pico. É o que Londres permite validar.
2. **Transferir de Manhattan** o que é do serviço e não da cidade: o custo fixo de cada viagem e o atraso de
   casamento e aceite antes da busca, assim que a segunda rodada da F1 os medir.
3. **Declarar o limite:** em Westminster a espera é uma previsão com componentes transferidos, não validada.

## 3. Por que Manhattan foi o lugar certo para começar

- É o único lugar com **dado público, por viagem, da espera de aplicativo** (pedido → carro no local), na escala
  de milhões de viagens por mês.
- É o banco de testes da literatura (gnn-rl-for-amod, OSPO): o resultado fica comparável.
- O que se mede lá **viaja para outras cidades**: o método (calibrar um número, validar o resto com critério
  escrito antes) e os parâmetros do serviço (atraso de aceite, custo fixo da viagem). O que é da cidade
  (rede, velocidade, demanda) se mede em cada cidade, com o dado que ela tiver.
