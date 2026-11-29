# Percurso da solução: o que foi tentado, o que ficou e onde estamos

> 29/11/2026, depois do E45c. Uma revisão macro, sem nada novo rodado. Cada nó aponta para a seção do
> [PLANO.md](PLANO.md) ou o relatório onde está o detalhe. Legenda das cores: verde = passou e ficou no projeto;
> vermelho = falhou no critério registrado e saiu; amarelo = passou em parte, inconclusivo ou ficou como achado;
> cinza = pendente ou não acionado.

## 1. A pergunta e as quatro fases

O objetivo do projeto é **a menor frota (N\*) que atende cada cenário**, com intervalo de confiança. Tudo o que
veio depois serve para que esse N\* valha numa cidade real.

```mermaid
flowchart TD
    Q(["Qual a menor frota N* que atende<br/>um cenário, com IC?"])
    Q --> A["Fase A · cidade sintética<br/>E0–E27, §1–§13"]:::ok
    A --> B["Fase B · rede real e<br/>Manhattan, 1ª rodada<br/>E28–E38, §14–§17"]:::fail
    B --> C["Fase C · aprender o atrito<br/>da cidade no grafo<br/>E42–E44, §20–§26"]:::mid
    C --> D["Fase D · o motor recebe<br/>o atrito: E45, §27"]:::mid
    D --> E["E46 Manhattan, 2ª rodada<br/>E47 Chicago, teste lacrado<br/>E48 demanda por máxima entropia"]:::todo
    A -. "lateral" .-> L["E39 Cox na demanda ✓<br/>E41 painel ✓<br/>E40 quântico: só radar"]:::ok

    classDef ok fill:#d8f0dd,stroke:#2f9e57
    classDef mid fill:#fdf0d5,stroke:#c9871f
    classDef fail fill:#f8d7d7,stroke:#d23c3c
    classDef todo fill:#eeeeee,stroke:#999999
```

**Fase A** respondeu à pergunta original na grade sintética. **Fase B** mostrou que o motor não reproduz
Manhattan. **Fases C e D** atacam o porquê, peça por peça. A profundidade de agora (E45c) é o quarto nível dessa
descida: Manhattan falhou, porque o tempo de viagem não tem atrito; o atrito foi aprendido; o motor recebe o
atrito; o motor recebe as paradas; o motor recebe o aceite.

## 2. Fase A: a cidade sintética (§1–§13)

```mermaid
flowchart TD
    A0["E0–E10 motor, réplicas, verificação V1–V5<br/>N* = 113 [111, 116] no base"]:::ok
    A0 --> A1["E11–E15 motorista como agente<br/>reposicionar corta 29% da frota<br/>(111 → 79)"]:::ok
    A1 --> A2["E16–E19 plataforma mais esperta<br/>v2 = 75, motorista + histórico = 75"]:::ok
    A2 --> A3["E20–E23 A/B pareado com controle<br/>embaralhado, 4 desenhos"]:::ok
    A3 --> Q1["v2 ganha da E15?<br/>passa em 3 de 4"]:::ok
    A3 --> Q2["previsão rende?<br/>só para a plataforma no base"]:::mid
    A3 --> Q3["coordenar rende?<br/>inconclusivo, IC 0 a +2,7%"]:::mid
    A3 --> A4["E24–E27 previsão que esquece<br/>e motorista que recusa"]
    A4 --> R1["recente corrige a demanda que anda<br/>mas não passa a não inferioridade"]:::mid
    A4 --> R2["recusar buscas longas<br/>REDUZ a frota (sentido oposto)<br/>achado a confirmar"]:::mid

    classDef ok fill:#d8f0dd,stroke:#2f9e57
    classDef mid fill:#fdf0d5,stroke:#c9871f
    classDef fail fill:#f8d7d7,stroke:#d23c3c
    classDef todo fill:#eeeeee,stroke:#999999
```

O que ficou da Fase A:
- O motor, o método de N\* (bisseção com sementes comuns, IC pareado) e a verificação contra a teoria.
- **Informação vale mais que coordenação**, e a previsão pode piorar o resultado quando a demanda se desloca.
- Três pendências foram deixadas e não voltaram:
  - a previsão que detecta mudança;
  - o teste registrado da recusa;
  - a camada de custo (M1.4).

## 3. Fase B: a primeira cidade real e Manhattan, 1ª rodada (§14–§17)

```mermaid
flowchart TD
    B0["E28–E32 rede OSM versionada por hash<br/>Cachoeirinha: N* 17 → 14–15"]:::ok
    B0 --> B0a["frota pequena: efeito mínimo de 1%<br/>não discrimina nada"]:::mid
    B0 --> B1["E33–E38 validação em Manhattan<br/>contra a TLC (Uber e Lyft)"]
    B1 --> BC["C tempo de viagem: 16,2%<br/>(critério 10%)"]:::fail
    B1 --> BA["A padrão espacial: Spearman −0,36<br/>(critério 0,7)"]:::fail
    B1 --> BB["B forma p90/mediana: 1,42 vs 2,33"]:::fail
    B1 --> BD["D Lei de Little: passa, trivial<br/>(todos os carros ocupados)"]:::mid
    B1 --> BX["fora da amostra: 47,7 min vs 4,0 min"]:::fail
    BC & BA & BB & BX --> DG{{"Diagnóstico (§17)"}}
    DG --> D1["1 · calibração na beira<br/>da saturação"]
    DG --> D2["2 · faltam peças na espera:<br/>aceite, embarque"]
    DG --> D3["3 · viagens curtas 42% rápidas:<br/>falta custo fixo e de cruzamento"]
    DG --> D4["4 · Manhattan não é fechada:<br/>3.082 carros entram, 4.601 saem"]

    classDef ok fill:#d8f0dd,stroke:#2f9e57
    classDef mid fill:#fdf0d5,stroke:#c9871f
    classDef fail fill:#f8d7d7,stroke:#d23c3c
    classDef todo fill:#eeeeee,stroke:#999999
```

Os quatro diagnósticos viraram as quatro propostas do §17, e são eles que as Fases C e D perseguem:

| Diagnóstico | Proposta do §17 | Onde foi tratado | Estado |
| --- | --- | --- | --- |
| 3 · falta atrito | tempo de viagem com custo fixo | E44 inteiro, E45a | **resolvido dentro de NY** |
| 2 · faltam peças na espera | atraso de aceite medido no dado | E45b (embarque), E45c (aceite) | embarque ok, aceite reprovado |
| 4 · ilha aberta | portões de entrada e saída | E45d | **não começado** |
| 1 · beira da saturação | calibrar no regime com folga (fração de carros livres) | registrado no §20 para o E46 | **não aplicado; voltou duas vezes** |

## 4. Fase C: aprender o atrito (§20–§26)

É o ramo com mais caminhos tentados. A pergunta era se o atrito aprendido em Nova York transfere para uma cidade
sem viagens.

```mermaid
flowchart TD
    C0["E42 feições do OSM por cruzamento<br/>E43 decomposição da TLC"]:::ok
    C0 --> C1["E44 · 3f: ritmo por via + semáforo<br/>+ cruzamento + conversão + fixo"]
    C1 --> T1["T1 Manhattan: 10,1% linear<br/>5,4% com resíduo"]:::ok
    C1 --> T2["T2 → Brooklyn e Queens<br/>curtas +16% a +35%"]:::fail
    C1 --> T4["T4 embarque por local<br/>perde para o p90 global"]:::fail
    C1 --> T5["T5 classificador de semáforo<br/>precisão 0,62"]:::fail

    T2 --> PA["Passo A · escala pela<br/>velocidade oficial: 1 de 5"]:::fail
    T2 --> K["§23 · atrito pela atividade<br/>da zona (3d): Queens ok, Brooklyn não"]:::fail
    K --> E6["§24 · índice de atividade:<br/>T6 OSM vs Overture<br/>NY e Londres ok, Chicago não"]:::mid
    K --> S25["§25 · separar fixo de semáforo"]
    S25 --> S25a["a · perfil: dobras discordam"]:::mid
    S25 --> S25b["b · fixo pela distância"]:::fail
    S25 --> S25c["c · hierárquico, Bronx 1 de 5"]:::fail
    S25 --> S25d["d · rota probabilística<br/>não acionada"]:::todo
    K --> CJ["controle 1 · 3f conjunto<br/>treinado em vários distritos"]:::ok
    CJ --> R["§26 · 3f conjunto, 5 distritos<br/>erro 8–15% em cada um"]:::ok

    T4 --> PD["Passo D · por empresa:<br/>Uber p90 é censura em 2 min<br/>Lyft p50 transfere"]:::mid
    PD --> BL["embarque = mediana local<br/>+ forma da Lyft"]:::ok

    T5 --> PC["Passo C · taxa de base (EM)<br/>falha: muda o conceito"]:::fail
    T5 --> PB["Passo B · Mapillary<br/>espera o token"]:::todo
    PB --> PF["Passo F · detector em imagem"]:::todo

    classDef ok fill:#d8f0dd,stroke:#2f9e57
    classDef mid fill:#fdf0d5,stroke:#c9871f
    classDef fail fill:#f8d7d7,stroke:#d23c3c
    classDef todo fill:#eeeeee,stroke:#999999
```

O que a Fase C fechou:
- **A forma transfere, a escala não.** Nenhuma das cinco tentativas de fazer o atrito depender do lugar venceu um
  modelo de custos iguais em toda a cidade treinado em vários distritos:
  - escala oficial;
  - atividade da zona;
  - fixo pela distância;
  - hierárquico;
  - classificador.
- **Do embarque, a mediana depende do local, e a cauda é da Lyft.** O p90 da Uber é um artefato da regra de
  cobrança.
- **Semáforo só por observação direta.** A correção estatística falhou, e o Mapillary espera o token.
- **Alertas que ficaram abertos no 3f conjunto:**
  - a coletora passa de 100 km/h em 4 períodos;
  - a conversão custa 31–41 s na madrugada e na manhã;
  - Brooklyn superestima as curtas em 5–12%.
- **Para Chicago (E47), não há transferência validada.** O relatório tem de dizer isso antes de abrir o lacre.

## 5. Fase D: o motor recebe as peças (§27)

```mermaid
flowchart TD
    D0["E45a · atrito 3f no motor<br/>(grafo de conversões)"]:::ok
    D0 --> D0r["corridas por faixa: −1% a −4%<br/>contra a TLC: passa"]:::ok
    D0 --> D1["E45b · embarque e desembarque"]:::ok
    D1 --> D1r["p50 0,63 vs 0,63 · p90 2,94 vs 3,00<br/>passa"]:::ok
    D1 --> W1["⚠ frota do §16 (4.531):<br/>espera 4,1 → 13,6 → 18,6 min"]:::mid
    W1 --> D2["E45c · atraso de aceite<br/>p10 TLC − p10 simulado, com N₀ fixo"]
    D2 --> D2e["N₀ = 4.900, d = 0,98 min<br/>dominado pela frota"]:::mid
    D2e --> D2r["conferência: erro do p10 0,78 min<br/>(critério 0,2); espera 4,4 → 32 min"]:::fail
    D2r --> D3["E45d · portões<br/>sem desenho ainda"]:::todo
    D3 --> D4["refazer a validação do §16<br/>com o motor completo"]:::todo

    classDef ok fill:#d8f0dd,stroke:#2f9e57
    classDef mid fill:#fdf0d5,stroke:#c9871f
    classDef fail fill:#f8d7d7,stroke:#d23c3c
    classDef todo fill:#eeeeee,stroke:#999999
```

As peças, uma a uma, estão certas no que medem diretamente:
- as durações das corridas batem com a TLC a menos de 4%;
- a distribuição do embarque bate com a da Lyft.

O que falha é a **espera do passageiro**, porque ela depende de quantos carros há, e esse número é calibrado.

## 6. O padrão que se repete: o penhasco de saturação

O mesmo problema apareceu três vezes, cada vez numa camada mais funda:

```mermaid
flowchart LR
    S1["§17 · calibra N pela espera média<br/>N = 4.531 → 4,1 min<br/>4.500 → 7,5 min<br/>dia seguinte: 48 min"]:::fail
    S2["E45b · liga o embarque<br/>com a mesma frota<br/>4,1 → 18,6 min"]:::mid
    S3["E45c · liga o aceite<br/>com N₀ recalibrado<br/>4,4 → 32 min"]:::fail
    S1 --> S2 --> S3
    S3 --> X{{"A espera média como alvo de<br/>calibração é mal condicionada:<br/>perto da meta, poucos carros<br/>mudam tudo"}}

    classDef mid fill:#fdf0d5,stroke:#c9871f
    classDef fail fill:#f8d7d7,stroke:#d23c3c
```

**Por que ele volta.**
- O motor só chega à espera real de 4 min quando forma fila, porque ainda faltam peças. Uma delas é a ilha
  aberta: hoje, os carros que entram livres não existem.
- Com fila, a espera muda muito com poucos carros. Assim, toda calibração "N pela espera média" cai na borda.
- Qualquer peça nova que ocupe o carro por mais tempo empurra a simulação para o outro lado.
- O E45c tentou estimar uma peça da espera usando uma frota calibrada pela própria espera. É um raciocínio
  circular, e reprovou por isso.

**O que o plano já dizia e não foi seguido.**
- O §17 propôs, e o §20 registrou para o E46, **calibrar no regime com folga**, pela fração de carros livres e não
  só pela espera média.
- O E45b e o E45c voltaram a usar a espera média porque eram conferências locais de uma peça. Na prática,
  herdaram o defeito do §16.
- Aqui está a perda de rumo: cada etapa do E45 estava certa sozinha, mas a calibração da frota, que era o
  problema 1 do §17, ficou para depois e contaminou as etapas.

## 7. Revisão macro: o que está firme, o que está aberto

| Camada | Firme | Aberto |
| --- | --- | --- |
| Método de N\* | bisseção, IC pareado, gates registrados, controles | critério em carros para frotas pequenas |
| Comportamento | reposicionar rende ~30%; informação > coordenação | previsão que detecta mudança; recusa como gate |
| Rede e atrito | 3f conjunto, 8–15% dentro de NY; motor com atrito | coletora rápida demais; curtas de Brooklyn; transferência para fora de NY |
| Paradas | embarque local com a forma da Lyft | desembarque é só parâmetro |
| Espera | — | aceite reprovado; portões não feitos; **calibração da frota** |
| Cidades sem viagem | — | Chicago lacrado; Westminster, Cachoeirinha |

## 8. Pontos de decisão para retomar

```mermaid
flowchart TD
    N(["Onde estamos: E45c reprovado"]) --> O1["Opção 1 · seguir em frente<br/>E45c conjunto (d, N), depois E45d"]
    N --> O2["Opção 2 · inverter a ordem<br/>E45d portões primeiro, depois<br/>calibrar a frota no regime com folga,<br/>depois estimar o aceite"]
    N --> O3["Opção 3 · subir um nível<br/>congelar o motor como está e<br/>aceitar que a espera em Manhattan<br/>não fecha; voltar ao N* por cenário"]
    O1 --> R1["risco: estimar o aceite com a ilha<br/>fechada; os 3.082 carros que<br/>entram viram 'aceite' na conta"]:::mid
    O2 --> R2["ataca a causa comum do §17;<br/>falta definir como medir a fração<br/>de livres na TLC (não há o dado direto)"]:::ok
    O3 --> R3["mais rápido; a validação real<br/>fica como limitação declarada"]:::mid

    classDef ok fill:#d8f0dd,stroke:#2f9e57
    classDef mid fill:#fdf0d5,stroke:#c9871f
```

**Recomendação: a opção 2.** Os quatro diagnósticos do §17 não são independentes: a ilha fechada e a frota
calibrada pela espera distorcem qualquer estimativa feita sobre a espera. Fazer os portões antes, e mudar o alvo
de calibração antes de estimar o aceite, segue a ordem das causas, não a ordem da tabela do §27.1. Antes de
qualquer código, é preciso registrar no PLANO como estimar a fração de carros livres a partir da TLC. Ela não é
observada: os registros da TLC não identificam o veículo, então não dá para seguir um carro de uma corrida para
a outra. O alvo de calibração alternativo precisa de desenho próprio. Um candidato é a forma da espera por zona,
que no §16 já mostrava a fila (teste B).
