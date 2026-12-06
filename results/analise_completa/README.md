# Tabelas consolidadas da avaliação

Os arquivos desta pasta consolidam resultados já executados e acrescentam a
Busca Tabu nas 20 instâncias locais. As formulações ficam separadas: a melhor
onda do desafio SBPO, instâncias locais sem procedência confirmada e OBP
clássico de backlog completo com custo de percurso.

## Resumo condensado dos achados

### Desafio SBPO: melhor onda e BKS

Foram avaliadas 50 instâncias oficiais (20 do conjunto A, 15 do B e 15 do X).
As 50 BKS foram verificadas; os 800 registros do arquivo por instância
correspondem a 16 execuções de método/variante em cada caso.

| Método | Gap médio | BKS atingida | Leitura |
|---|---:|---:|---|
| H1 | 5,99% | 14/50 | Menor gap médio e mediano no agregado |
| H4 (Leiden) | 7,31% | 14/50 | Competitivo; mesmo total de BKS que H1 |
| TS | 7,71% | 9/50 | Melhorou ou empatou com B0 nas 50 instâncias |
| B0 | 22,32% | 2/50 | Referência sem orientação por rede |

H1 é o melhor resultado numérico agregado, mas não se demonstrou superioridade
estatística sobre TS. TS melhorou significativamente B0 após a correção de
Holm; como começa pela solução de B0 e mantém o melhor incumbente, não perder
para B0 é esperado pelo desenho da busca. Portanto, os resultados indicam
heurísticas promissoras, mas não isolam um efeito causal geral da Ciência de
Redes.

### Características da rede e desempenho

H1 é uma única heurística de descascamento do grafo bipartido
pedido--corredor, inspirada em Charikar; não é uma busca adicional por
subgrafo de maior densidade. H2 e H4 foram comparadas com Leiden, Louvain e
Infomap. A ablação controlada da H3 mantém a heurística e varia seis regras
para priorizar corredores: força local ponderada, força global, grau local,
grau global, PageRank e *k*-core.

Na estratificação por densidade de $G_{OA}$, H1 teve menor gap médio nos três
quartis mais esparsos/intermediários (5,95%, 2,96% e 9,36%); TS liderou no
quartil mais denso (4,54%). O padrão também aparece na densidade de $G_A$,
mas essas faixas têm apenas 12 ou 13 instâncias e a associação é descritiva,
sem controle por porte ou conjunto. Nas demais características examinadas
(isolados, componente gigante, agrupamento e modularidade), H1 e TS alternam
a liderança; H4 também vence alguns quartis. Não há evidência suficiente para
um classificador geral que escolha o algoritmo apenas por uma característica
da rede.

Na ablação H3, a força local ponderada (regra original) teve o menor gap
médio (11,67%). PageRank (14,33%) e força global (13,57%) não melhoraram
significativamente sobre ela após Holm; grau local, grau global e *k*-core
tiveram gaps bem maiores e desempenho significativamente inferior. Embora os
corredores selecionados por H3-PageRank fossem de fato altamente ranqueados
(83,7% no décimo superior), isso não se traduziu em melhor objetivo. O
PageRank medido é o dos corredores selecionados pela H3, não uma classificação
global das instâncias por PageRank.

### OBP clássico: backlog completo e distância

Este é um experimento separado do desafio SBPO: todos os pedidos são
atribuídos e o objetivo é a distância de percurso, sem BKS publicada. Foram
avaliadas cinco instâncias Zalando pequenas e 15 instâncias sintéticas (cinco
por perfil), com sementes pareadas; sementes repetidas não são instâncias
independentes.

Nas cinco instâncias Zalando, TS-network reduziu a distância média em cerca
de 0,28% frente a TS; GA-network não melhorou frente a GA (piora média de
cerca de 0,04%). As redes reais desse pequeno conjunto eram todas esparsas,
logo não permitem avaliar o efeito em redes densas. No ensaio sintético, as
variantes com rede empataram no perfil sem arestas; no perfil denso, TS-network
e GA-network melhoraram as médias em 0,55% e 0,09%; no perfil com hubs de
PageRank, pioraram em 0,50% e 0,19%, respectivamente. O resultado sugere que
a orientação pode depender da estrutura, mas é exploratório: há somente cinco
instâncias por perfil e os perfis diferem em mais de uma propriedade.

**Conclusão geral:** a ciência de redes oferece descritores e regras de
orientação úteis para formular hipóteses e comparar heurísticas, mas estes
resultados não sustentam uma recomendação universal por densidade, PageRank
ou outra métrica isolada. Melhor onda do desafio e OBP de backlog completo
mantêm objetivos e referências distintos e não devem ser agregados.

As seções de Resultados e Considerações Finais estão em
[`../../artigo/resultados.tex`](../../artigo/resultados.tex) e
[`../../artigo/conclusao.tex`](../../artigo/conclusao.tex). A Metodologia foi
mantida sem alteração nesta atualização do resumo.

## Arquivos

- `mercado_livre_por_instancia.csv`: 800 linhas, 16 métodos/variantes em cada
  uma das 50 instâncias oficiais. Cada linha contém o BKS auditado, resultado,
  tempo e as métricas estruturais de rede.
- `mercado_livre_resumo_metodos.csv`: síntese dos 10 métodos principais; gaps
  negativos são contados como superação da BKS, não como igualdade.
- `mercado_livre_resumo_por_conjunto.csv`: mesmos indicadores, separados por
  conjunto A, B e X.
- `mercado_livre_resumo_densidade.csv`: desempenho por quartis da densidade
  bipartida pedido--corredor para os 10 métodos principais.
- `mercado_livre_resumo_caracteristicas.csv`: estratificações adicionais por
  densidade das projeções, isolados, componente gigante, agrupamento e
  modularidade do grafo de corredores; inclui os métodos principais e a
  ablação H3.
- `mercado_livre_vencedores_caracteristicas.csv`: método(s) com menor gap
  médio em cada quartil de cada característica estrutural.
- `mercado_livre_resumo_h3_centralidades.csv`: ablação da regra de crescimento
  H3, incluindo o perfil de centralidade dos corredores selecionados.
- `mercado_livre_resumo_h3_densidade.csv`: variantes da ablação H3 por
  quartis de densidade.
- `instancias_locais_sem_bks.csv`: resultados nas 20 instâncias locais, sem
  BKS e sem alegação de procedência oficial.
- `obp_classico_execucoes.csv` e `obp_classico_resumo.csv`: 520 execuções
  pareadas no OBP clássico; incluem cinco instâncias Zalando pequenas e 15
  instâncias sintéticas. A distância é o objetivo e não existe BKS disponível.
- `obp_classico_ablation_rede.csv`: comparação pareada das variantes guiadas e
  não guiadas de TS e GA por perfil de rede.
- `tabelas_completas.tex`: tabelas LaTeX de síntese para uso no artigo.

## Limites de interpretação

O inventário deste checkout não contém os arquivos brutos oficiais do Mercado
Livre nem as instâncias Zalando médias/grandes. Os resultados oficiais
disponíveis cobrem 50/50 instâncias e as 50 BKS foram verificadas. O conjunto
local contém 20 arquivos, mas sua procedência não foi confirmada; por isso seus
resultados não são comparados com BKS.

As estratificações por características de rede são descritivas, não evidência
causal nem um classificador validado. Não há PageRank global por instância no
arquivo oficial de métricas; a análise PageRank reporta a centralidade dos
corredores selecionados pela variante H3-Pagerank. O OBP clássico tem objetivo
de distância de percurso, distinto da razão unidades/corredores do desafio
SBPO. Não combine gaps ou valores objetivos desses problemas.

As contagens de métodos que obtêm a melhor razão consideram empates na
precisão de quatro casas decimais registrada nos resultados de origem.

`classical_obp_small_order_selection_baselines.csv` foi mantido fora das
tabelas do OBP clássico de backlog completo porque avalia seleção parcial de
pedidos, um objetivo diferente.

## Reprodução

Executar a Busca Tabu nas instâncias locais e consolidar os arquivos:

```sh
PYTHONPATH=src/selecao_ondas python src/selecao_ondas/rodar_tabu_locais.py \
    dataset results/heuristicas_tabu_local.csv
PYTHONPATH=src/selecao_ondas python src/selecao_ondas/consolidar_analise_completa.py \
    results results/analise_completa
```
