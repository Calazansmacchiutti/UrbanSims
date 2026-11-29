# E46: lei de oferta e raio de chamada (PLANO §29)

## E46a: o motor

O motor ganhou duas peças. As duas ficam desligadas por padrão e não trazem nada de Nova York.

**Raio de chamada no despacho guloso.** Um pedido só chama o carro livre mais próximo se ele estiver a no máximo X
minutos. Se não houver carro nesse raio, o pedido continua na fila e volta a ser avaliado na próxima decisão, que
acontece a cada pedido novo, a cada carro que fica livre e a cada nascimento. Sem o raio, a política é a mesma de
antes, com o mesmo log. O cenário passou a aceitar `max_pickup_min` também na política gulosa.

**Lei de oferta, dentro da condição de contorno do §28.** A cada 0,25 min, o motor:
1. calcula a espera recente W̄, que é a média das esperas dos embarques dos últimos 10 min. Se não houve embarque,
   fica o valor anterior, e no começo vale W_ref;
2. sorteia um número de Poisson de carros novos com taxa λ₀ · exp(ε · (W̄ − W_ref) / W_ref). Cada carro nasce
   livre na origem de um pedido sorteado entre os da última hora. É onde o motorista "vê" a demanda;
3. sorteia o desligamento de cada carro livre parado há mais de 20 min, com probabilidade 1 − e^(−μ·0,25) e
   μ = 1/30 por minuto. Quem desliga sai como na saída pela borda e não volta.

**Detalhes de implementação que não estavam no §29:**
- **O passo de 0,25 min.** A entrada é um processo de Poisson com taxa constante dentro de cada passo. É uma
  aproximação do processo contínuo.
- **Um teto de 50 vezes λ₀ na taxa de entrada.** Serve como proteção numérica: com ε = 4 e uma espera dez vezes a
  referência, a exponencial passaria de 10¹⁵. O relatório do E46c tem de dizer se alguma rodada calibrada encostou
  no teto.
- **Uma corrente aleatória própria.** A lei não muda nenhum sorteio de quem não a usa.
- **O registro.** O log guarda os nascimentos da lei com o tipo `logon`, os desligamentos como saídas sem pedido,
  a lei usada e a série de W̄.

**O que fica para o E46c:** como fechar λ₀. O §29.3 diz que ele "repõe os desligamentos esperados da frota inicial"
na espera de referência. O procedimento vai ser uma rodada piloto com ε = 0 e λ₀ = 0, com a saída ligada, na frota
calibrada do braço A. Ela mede a taxa média de desligamento entre 16h e 17h, e esse valor vira λ₀. Não depende de ε
nem de W_ref, então é uma rodada só.

| Teste | Resultado |
| --- | --- |
| **T-a** desligado | a suíte inteira passa (333 testes: os 326 de antes e 7 novos). O guloso sem raio dá o mesmo log da política antiga, e a borda sem lei não registra nada da lei |
| **T-b'** conservação (rede de mentira) | em 60 instantes, os carros com trecho aberto são exatamente inicial + nascidos (agenda e lei) − saídos (portão e desligamento). Vale com e sem saídas por portão. Quem sai não tem trecho depois nem é chamado de novo |
| desligamento | só sai carro livre, e só depois de 20 min parado |
| raio | nenhuma busca passa do raio |
| entrada | a taxa vale λ₀ na referência e λ₀·e^ε com o dobro da espera, e para no teto. Com frota pequena, a lei põe mais carros que a entrada constante |
| determinismo | a mesma entrada dá o mesmo log |

**Rodada de fumaça em Manhattan** (09/09, braço B, raio de 10 min, 5.100 carros, 1 semente):
- espera média entre 18h e 19h de 4,35 min, contra 4,46 min sem o raio;
- 336 s por rodada, contra cerca de 194 s sem o raio: os pedidos fora do alcance são reavaliados a cada decisão.

A rodada de fumaça confere só que a peça funciona, e não é teste. Os testes do braço B são do E46b. Com esse tempo
por rodada, o custo previsto no §29.9 sobe cerca de 70%.
