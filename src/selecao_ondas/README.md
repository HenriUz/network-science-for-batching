# Seleção de pedidos e corredores por onda guiada por ciência de redes

Código do TCC de Nikolas Pires (UNIFEI), *Order Batching e Análise de Redes*. Ele cobre a
caracterização das instâncias, o gerador de grafos de demanda, as métricas de rede e os
métodos construtivos e de busca para o modelo monoobjetivo do Primeiro Desafio de Otimização do
Mercado Livre (SBPO 2025): maximizar unidades coletadas ÷ corredores visitados, com o
total de unidades da onda entre `LB` e `UB`.

A pasta é independente do restante do repositório: não importa nem altera `src/process`
ou `src/methods`.

## Relação com o restante do repositório

`src/methods/similarity.py` liga dois pedidos por itens em comum (`common_items`) ou pelo
Jaccard dos corredores tocados (`common_aisles`). Aqui a projeção pedido–pedido usa a
afinidade por corredores com o peso de Adamic–Adar, que reduz o peso de corredores que
atendem quase todos os pedidos. Ela é esparsificada pelos `k` vizinhos mais afins, o que
permite processar as 50 instâncias oficiais (até 68 mil pedidos) em no máximo cerca de 30 s.
Também são construídos o grafo bipartido pedido–corredor e a projeção corredor–corredor,
usados pelas heurísticas.

## Requisitos

```
pip install -r src/selecao_ondas/requirements.txt
```

As instâncias completas (conjuntos A, B e X) e as melhores soluções conhecidas (BKS) vêm do
repositório oficial, que não é copiado para cá:

```
git clone https://github.com/mercadolibre/challenge-sbpo-2025
```

## Arquivos

| Arquivo | O que faz |
|---|---|
| `instancia.py` | Lê instâncias e soluções no formato oficial; avalia viabilidade e objetivo com a mesma lógica do `checker.py` oficial. |
| `grafos.py` | Gerador de grafos: pedido–item, item–corredor, pedido–corredor, projeção pedido–pedido (afinidade por itens, por corredores ou combinada, com `k` vizinhos) e projeção corredor–corredor; métricas de rede (densidade, componentes, agrupamento, modularidade por Leiden). |
| `heuristicas.py` | Seletor de pedidos, decodificador de corredores, B0 (sem rede), TS (Tabu Search sem informação de rede), H1 (descascamento inspirado em Charikar no grafo pedido--corredor), H2 (comunidades de pedidos), H3 (crescimento guiado pela rede de corredores) e H4 (comunidades de corredores). |
| `caracterizar_instancias.py` | Id, quantitativos e BKS das 50 instâncias, verificando cada BKS. |
| `caracterizar_redes.py` | Métricas de rede de todas as instâncias. |
| `rodar_heuristicas.py` | Executa B0, TS e H1--H4 para a melhor onda de cada instância e calcula o *gap* em relação à BKS. |
| `lotes.py`, `rodar_lotes.py` | Simulam o atendimento sequencial do backlog em ondas com B0, TS e H1, descontando o estoque consumido em cada onda. |
| `fronteira.py` | Fronteira aproximada unidades × corredores (modelo biobjetivo) pela trajetória do descascamento. |
| `converter_zalando.py`, `rodar_zalando.py` | Conversão das instâncias da Zalando (Abelli et al., 2024) para o formato do desafio e execução das heurísticas. |
| `classical_obp.py`, `rodar_classical_obp.py` | Decodificador de backlog completo com custo de percurso e comparação pareada de TS/GA com e sem orientação por afinidade de rede, nas instâncias originais da Zalando. |
| `dicionario_dados_zalando.md` | Dicionário de dados das instâncias da Zalando. |
| `dicionario_dados_datasets.md` | Dicionário conjunto: formato oficial Mercado Livre, arquivos locais e dados originais e convertidos da Zalando. |
| `gerar_tabelas.py` | Tabelas LaTeX dos resultados, incluindo desempenho por densidade de $G_{OA}$ e, se presente, resultados da execução sequencial do backlog. |
| `desenhar_grafos.py` | Figura dos grafos de demanda (instâncias A-0001 e A-0017). |
| `comparar_comunidades.py` | Compara Leiden, Louvain e Infomap em G_O e G_A, incluindo modularidade, tamanhos e NMI. |
| `comparar_metricas_crescimento.py` | Ablation de critérios de H3: força/grau locais e rankings por força, grau, PageRank e k-core; mede viabilidade, razão e perfil de centralidade dos corredores selecionados. |
| `results/metricas_crescimento/README.md` | Dicionário dos arquivos da ablação, método de comparação, síntese dos resultados e instruções para reproduzi-los com as instâncias oficiais e BKS. |

## Uso

Os comandos abaixo são executados a partir de `src/selecao_ondas`:

```
REPO=caminho/para/challenge-sbpo-2025

# grafos de uma instância (salva .npz)
python grafos.py $REPO/datasets/a/instance_0005.txt --afinidade corredores --k 10 --salvar grafos

# caracterização, redes e heurísticas
python caracterizar_instancias.py $REPO resultados/instancias_caracterizacao.csv
python caracterizar_redes.py $REPO/datasets resultados/redes_caracterizacao.csv 10
python rodar_heuristicas.py $REPO resultados/heuristicas_resultados.csv
python rodar_heuristicas.py $REPO resultados/heuristicas_x.csv x               # um conjunto só

# avaliação adicional do backlog em ondas sucessivas
python rodar_lotes.py $REPO resultados/lotes_resultados.csv

# comparação controlada de Leiden, Louvain e Infomap em uma instância
python comparar_comunidades.py $REPO/datasets/a/instance_0005.txt resultados/comunidades.csv 10

# ablação de métricas para priorizar corredores na H3
python comparar_metricas_crescimento.py ../../dataset resultados/metricas_crescimento

# caracterização estrutural com centralidades
python caracterizar_redes.py $REPO/datasets resultados/redes.csv 10 --centralidades
# incluir betweenness também (mais caro):
python caracterizar_redes.py $REPO/datasets resultados/redes.csv 10 --centralidades --betweenness

# fronteira e figura
python fronteira.py $REPO/datasets/a/instance_0005.txt resultados/fronteira_a5.csv
python desenhar_grafos.py $REPO resultados/grafos_demanda

# Zalando (https://github.com/zalandoresearch/batching-benchmarks; descompactar instances.zip)
python converter_zalando.py instancias_zalando zalando_convertidas
python rodar_zalando.py zalando_convertidas resultados/heuristicas_zalando.csv small medium

# tabelas LaTeX
python gerar_tabelas.py resultados resultados/tabelas_resultados.tex
```

O experimento de ablação mantém a mesma heurística de crescimento e varia
somente a regra de priorização do próximo corredor. `forca_local` é o H3
original (soma de pesos das conexões com corredores já abertos); `grau_local`
conta vizinhos já abertos sem pesos; `forca`, `grau`, `pagerank` e `k_core`
usam rankings globais dos corredores. O CSV detalhado também reporta o
percentil médio e a fração entre os 10% de maior centralidade dos corredores
da solução. O resumo compara as razões pareadas pelo teste de Wilcoxon e
corrige os valores-p pelo método de Holm. Essas estatísticas ajudam a
interpretar o perfil selecionado, mas não devem ser interpretadas como
causalidade. Os 20 arquivos locais não têm procedência oficial confirmada;
valide as hipóteses também nas instâncias oficiais antes de generalizar.

## Melhor onda e simulação sequencial do backlog

`rodar_heuristicas.py` mantém o objetivo estrito do desafio SBPO: encontrar uma
onda de maior razão unidades/corredores, comparada à BKS publicada. B0 e TS
servem como referências sem informação de rede; H1 é o descascamento adaptado
ao grafo bipartido pedido--corredor, e H2--H4 exploram comunidades e conexões
nas projeções. H1 já faz parte dessa avaliação: não é uma nova heurística
introduzida pelo experimento de Tabu Search.

TS inicia pela solução B0 e explora adições, remoções e trocas de corredores;
usa no máximo 20 iterações, tenure tabu 7, até 6 corredores candidatos por
tipo de movimento (até 18 vizinhos por iteração), parada após 8 iterações sem
melhorar o melhor resultado e semente 0.

Como avaliação complementar, `rodar_lotes.py` aplica B0, TS e H1 repetidamente
ao backlog. Os pedidos de cada onda são removidos e o estoque dos corredores
visitados é descontado, de modo que nenhuma unidade possa ser reutilizada em
ondas posteriores. O procedimento mantém o limite superior de capacidade
(`UB`), mas não impõe o limite inferior específico do desafio Mercado Livre
(`LB`) a cada onda. A tabela resume cobertura dos pedidos, completude,
quantidade de ondas, visitas totais a corredores e unidades por visita. O CSV
identifica se a interrupção decorreu de estoque insuficiente, pedido acima de
`UB` ou ausência de onda viável encontrada pela heurística.

Esse procedimento é uma extensão experimental sequencial, não uma avaliação
do OBP clássico: o desafio oficial define uma única onda, não a partição de
todo o backlog, e não fornece distâncias de percurso entre corredores. Além
disso, a auditoria de estoque mostra que somente cinco das 50 instâncias
permitem atender todo o backlog sob as restrições de estoque e `UB`; as
demais não devem ser interpretadas como falhas de completude das heurísticas.
Visitas totais a corredores são apenas uma proxy operacional, não distância
ou tempo de rota. A tabela de gap por densidade divide as instâncias em
quartis da densidade de $G_{OA}$; ela é descritiva e não controla porte,
conjunto ou outras características da instância.

## OBP com backlog completo e custo de percurso

Para testar um problema com roteamento explícito, `classical_obp.py` e
`rodar_classical_obp.py` usam as instâncias públicas da Zalando Team BART.
Esses dados contêm zona, corredor e posição dos itens, além das capacidades
de pedidos e contêineres. O custo de percurso segue o avaliador publicado:
distância de ida e volta à esteira e caminho ordenado dentro de cada
\textit{picklist}. Diferentemente do experimento do desafio SBPO, aqui todos
os pedidos são atribuídos exatamente uma vez e todo o estoque requerido é
consumido sem reutilização.

O benchmark de referência (licença MIT) oferece DGA e RDGA; ambos são
executados com a meta de itens ajustada à demanda total para avaliar o
backlog completo. TS e GA usam o mesmo decodificador e limites de lote. As
variantes `TS-network` e `GA-network` mudam somente a geração de trocas ou
mutações, usando afinidade entre pedidos que compartilham artigos, ponderada
pela raridade do artigo. A comparação pareada com TS e GA sem essa orientação
é a ablação do efeito da rede. Os arquivos de resultados registram densidade,
grau médio, fração de nós isolados, dispersão de PageRank e afinidade agrupada.

Reprodução (clone oficial e extração dos diretórios desejados de
`instances.zip` são pré-requisitos):

```sh
PYTHONPATH=src/selecao_ondas python src/selecao_ondas/rodar_classical_obp.py \
    /caminho/para/instancias /caminho/para/batching-benchmarks \
    results/classical_obp.csv --prefix small --seeds 5
```

O benchmark não publica BKS para a variante de backlog completo; DGA/RDGA são
referências heurísticas, não ótimos conhecidos. As primeiras execuções
também cobrem apenas cinco instâncias pequenas e geradas. Portanto, os
resultados por densidade e PageRank são exploratórios e não validam um
classificador de algoritmos nem permitem generalizar para redes densas.

### Perfis sintéticos controlados

Para estender a análise estrutural sem misturar dados artificiais aos
benchmarks, gere cinco réplicas de 100 pedidos em cada perfil (sem arestas,
denso, e cinco estrelas com hubs de PageRank):

```sh
python src/selecao_ondas/gerar_instancias_sinteticas_obp.py \
    results/classical_obp_synthetic_instances --replicates 5 --orders 100
PYTHONPATH=src/selecao_ondas python src/selecao_ondas/rodar_classical_obp.py \
    results/classical_obp_synthetic_instances /caminho/para/batching-benchmarks \
    results/classical_obp_synthetic_network_search.csv \
    --prefix sparse --prefix dense --prefix hub --seeds 5
```

As 15 instâncias foram factíveis e cobriram os 100 pedidos. A densidade média
foi 0% (esparso), 85,531% (denso) e 1,919% (hubs); o CV de PageRank foi,
respectivamente, 0, 0,031 e 1,897. No perfil denso, TS-network reduziu a
distância em média 0,55% frente a TS e GA-network, 0,09% frente a GA. No
perfil de hubs, as médias pioraram 0,50% e 0,19%, respectivamente; no perfil
sem arestas, as variantes empataram. São médias descritivas em somente cinco
instâncias sintéticas por perfil, sem testes inferenciais ou BKS. Não
comprovam causalidade nem permitem recomendar um algoritmo para instâncias
reais. Os resultados estão em `results/classical_obp_synthetic_network_search.csv`.

## Resultados

A pasta `results/` traz as saídas usadas no texto. Nas 50 instâncias oficiais,
o descascamento (H1) teve *gap* médio de 5,99% em relação à BKS e atingiu a BKS
em 14 delas; a referência sem rede (B0) teve 22,32%. TS, também sem informação
de rede, teve *gap* médio de 7,71%, atingiu nove BKS e melhorou ou empatou com
B0 em todas as instâncias. Os resultados de TS foram executados e validados
nas mesmas 50 instâncias; não é necessário reexecutá-la para a comparação
reportada. As heurísticas são determinísticas (Leiden e TS com semente fixa),
de modo que uma nova execução reproduz os mesmos valores de razão; apenas os
tempos variam.
