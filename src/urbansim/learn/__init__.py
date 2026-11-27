"""Aprendizado do atrito da cidade no grafo (PLANO §20 e §21, E44).

- ``paths``: grafo de conversões (cada nó é um trecho dirigido, cada aresta uma conversão) e as características
  de um caminho: km por classe de via, semáforos, cruzamentos sem semáforo e conversões que cruzam o fluxo;
- ``friction``: o modelo de tempo de viagem pela soma do caminho, com ponto fixo e ablação;
- ``boarding``: o tempo de parar e embarcar, por regressão quantílica;
- ``signals``: o classificador "aqui tem semáforo?" só com o desenho das ruas e o uso do solo.

Só usa as camadas 1 (grafo e feições do OSM) e 2 (viagens da TLC, cidades de treino). Nada daqui lê dado de
Chicago além da camada 1.
"""
