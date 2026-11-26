# Vários agentes numa zona de interação

> Como escalar de um decisor (o despachante) para muitos agentes que reagem entre si.
> Plano: [PLANO.md](PLANO.md) §6 · Visualização: [VISUALIZACAO.md](VISUALIZACAO.md) §6

## 1. O que quebra quando há muitos agentes

| Problema | Exemplo | Por que quebra com escala |
| --- | --- | --- |
| Quem vê quem | Cada motorista olha onde estão todos os outros | O custo cresce com n² |
| Conflito simultâneo | Dois motoristas vão para a mesma vaga | No mesmo instante, quem decide é a ordem de execução do SimPy, que é arbitrária |
| Manada | Todos veem o mesmo calor e correm para o mesmo ponto | O sistema oscila em vez de se acomodar |
| Equilíbrio | Cada um se adapta ao que os outros fazem | O N\* passa a depender de onde o jogo se acomoda |

## 2. A zona como mediadora

Os agentes não interagem diretamente. Cada um interage com a **zona**, que guarda o estado coletivo e resolve
os conflitos.

```mermaid
flowchart LR
    M["Motoristas livres"] -->|"intenções"| Z["Zona mediadora<br/>livres, pedidos recentes,<br/>razão oferta/demanda"]
    P["Passageiros"] -->|"pedidos"| Z
    Z -->|"resultado da rodada<br/>(ordem sorteada, semente própria)"| M
    Z -->|"resumo agregado"| V["Zonas vizinhas<br/>e plataforma"]
```

- **Quem vê quem:** o agente observa totais por zona, nunca a lista de agentes. O custo fica linear.
- **Conflito:** as decisões acontecem em rodadas de 30 s. Dentro da rodada, a ordem é sorteada, e cada decisão
  enxerga as anteriores.
- **Escala:** milhares de agentes viram dezenas de zonas trocando resumos.

## 3. Manada e equilíbrio: olhar a média, não cada um

É a ideia dos **jogos de campo médio**. Para o motorista, o tempo esperado até a próxima corrida numa zona *z* é

> T_z = deslocamento até z + (livres_z + 1) / λ_z

- Quem vê **só a demanda** (`segue_demanda`) usa livres_z = 0 e escolhe a zona mais quente. Com todos fazendo
  o mesmo, é a manada.
- Quem vê **demanda e oferta** (`segue_oportunidade`) se acomoda quando T_z se iguala entre as zonas usadas.
  Sem deslocamento, isso dá **livres_1 / livres_2 ≈ λ_1 / λ_2** (equilíbrio de Wardrop). É a verificação V6.

Há dois amortecedores contra oscilação: a escolha com ruído (logit, com temperatura em minutos) e a
reconsideração apenas a cada 5 min parado.

## 4. Efeito no dimensionamento

```mermaid
flowchart TD
    B["Bisseção em N"] --> E["Simular até os agentes se acomodarem<br/>(aquecimento de 60 min)"]
    E --> M["Medir a meta na janela de pico"]
    M --> B
    B --> R["N* por comportamento"]
    R --> A["Preço da anarquia =<br/>N* motorista autônomo / N* plataforma"]
```

## 5. Escada de escala

| Degrau | O que entra | Como decidem | Teste-âncora |
| --- | --- | --- | --- |
| **D1** (E11–E15) | Zona mediadora; o motorista decide para onde ir; a plataforma serve de régua | Regras fixas (logit) | V6: duas zonas convergem para λ₁/λ₂ |
| **D2** | O motorista aceita ou recusa; o passageiro desiste vendo a espera estimada | Regras fixas, mediadas pela zona | Conservação: nenhum pedido ou carro some ou se duplica nas rodadas |
| **D3** | Várias plataformas, preço dinâmico | Regras por plataforma | Sem preço dinâmico, o resultado é igual ao de D2 |
| **D4** | Agentes que aprendem com os dias | Reforço multiagente com política compartilhada e campo médio (extra `rl`) | Não pior que a regra de D1 |

Só se sobe um degrau quando o anterior explica o que se vê.

## 6. O que fica igual

- **Um só processo SimPy.** As réplicas já rodam em paralelo; distribuir agentes entre máquinas não é
  necessário agora.
- **O log como fonte da verdade.** As decisões entram no log, e o replay as lê.

## Referências

- Lasry e Lions (2007): jogos de campo médio.
- Yang et al. (2018): reforço multiagente de campo médio. Li et al. (2019): aplicação ao despacho na DiDi.
- Lin et al. (KDD 2018): gestão de frota com reforço multiagente.
- Wardrop (1952): equilíbrio de usuários. Roughgarden: preço da anarquia.
- Pavone et al. (2012): rebalanceamento de frota por modelo fluido.
