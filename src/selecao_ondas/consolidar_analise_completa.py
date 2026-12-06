"""Consolida resultados oficiais, instâncias locais e OBP clássico separadamente."""
from __future__ import annotations

import argparse
import csv
import math
import statistics
from collections import defaultdict
from pathlib import Path


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


def _write(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fields is None:
        fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _number(row: dict, key: str, default: float = 0.0) -> float:
    value = row.get(key, "")
    return default if value in ("", None) else float(value)


def _instance_key(row: dict[str, str]) -> tuple[str, str]:
    return row["dataset"].upper(), row["instancia"]


def _metric_key(row: dict[str, str]) -> tuple[str, str]:
    dataset, instance = row["instancia"].split("/", 1)
    return dataset.upper(), instance.removeprefix("instance_")


def _official_rows(results: Path) -> list[dict]:
    base = _read(results / "heuristicas_com_tabu_oficiais.csv")
    networks = _read(results / "metricas_redes_oficiais.csv")
    bks_audit = _read(results / "metricas_crescimento/verificacao_bks_oficial.csv")
    ablation = _read(results / "metricas_crescimento/oficial/metricas_por_instancia.csv")

    network_by_key = {_instance_key(row): row for row in networks}
    audit_by_key = {_instance_key(row): row for row in bks_audit}
    result_keys = {_instance_key(row) for row in base}
    if len(result_keys) != 50 or set(network_by_key) != result_keys:
        raise ValueError("os resultados e métricas devem cobrir as mesmas 50 instâncias")
    if set(audit_by_key) != result_keys:
        raise ValueError("a auditoria BKS não cobre exatamente as 50 instâncias")
    if any(
        row["BKS_viavel"] != "True" or row["BKS_confere"] != "True"
        for row in bks_audit
    ):
        raise ValueError("a auditoria contém pelo menos uma BKS inválida")

    methods_per_instance: dict[tuple[str, str], set[str]] = defaultdict(set)
    output = []
    for row in base:
        key = _instance_key(row)
        methods_per_instance[key].add(row["metodo"])
        if abs(float(row["BKS"]) - float(audit_by_key[key]["BKS"])) > 0.0001:
            raise ValueError(f"BKS divergente na instância {key}")
        network = network_by_key[key]
        ratio = float(row["razao"])
        bks = float(row["BKS"])
        density = _number(network, "arestas_GOA") / max(
            1.0,
            _number(network, "O_corredores_vertices")
            * _number(network, "A_vertices"),
        )
        output.append(
            {
                **row,
                "gap_pct": 100 * (bks - ratio) / bks,
                "formulacao": "onda_unica_SBPO",
                "bks_verificada": True,
                "densidade_GOA": density,
                **{
                    f"rede_{name}": value
                    for name, value in network.items()
                    if name not in ("dataset", "instancia", "tempo_s")
                },
            }
        )
    if any(len(methods) != 10 for methods in methods_per_instance.values()):
        raise ValueError("cada instância deve conter os 10 métodos principais")

    for row in ablation:
        key = _metric_key(row)
        if key not in network_by_key or key not in audit_by_key:
            raise ValueError(f"ablação H3 sem métricas oficiais para {key}")
        if abs(float(row["BKS"]) - float(audit_by_key[key]["BKS"])) > 0.0001:
            raise ValueError(f"BKS divergente na ablação H3 da instância {key}")
        network = network_by_key[key]
        ratio = float(row["razao"])
        bks = float(row["BKS"])
        density = _number(network, "arestas_GOA") / max(
            1.0,
            _number(network, "O_corredores_vertices")
            * _number(network, "A_vertices"),
        )
        output.append(
            {
                "dataset": key[0],
                "instancia": key[1],
                "metodo": f"H3-{row['metrica']}",
                "razao": ratio,
                "BKS": bks,
                "gap_pct": 100 * (bks - ratio) / bks,
                "corredores": row["n_corredores"],
                "pedidos": "",
                "unidades": row["unidades"],
                "tempo_s": row["tempo_s"],
                "formulacao": "onda_unica_SBPO",
                "bks_verificada": True,
                "densidade_GOA": density,
                **{
                    f"rede_{name}": value
                    for name, value in network.items()
                    if name not in ("dataset", "instancia", "tempo_s")
                },
                **{
                    f"perfil_{name}": value
                    for name, value in row.items()
                    if name
                    not in (
                        "instancia",
                        "metrica",
                        "viavel",
                        "razao",
                        "unidades",
                        "n_corredores",
                        "tempo_s",
                        "BKS",
                        "gap_pct",
                        "atingiu_BKS",
                    )
                },
            }
        )

    per_instance = defaultdict(int)
    for row in output:
        per_instance[(row["dataset"], row["instancia"])] += 1
    if set(per_instance.values()) != {16}:
        raise ValueError("esperadas 16 linhas (10 métodos + 6 ablações H3) por instância")
    return output


def _density_quartiles(rows: list[dict]) -> dict[tuple[str, str], str]:
    values = {}
    for row in rows:
        values[(row["dataset"], row["instancia"])] = float(row["densidade_GOA"])
    ordered = sorted(values, key=lambda key: (values[key], key))
    n = len(ordered)
    return {
        key: _rank_quartile(index, n)
        for index, key in enumerate(ordered)
    }


def _rank_quartile(index: int, n: int) -> str:
    rank = index + 1
    for quartile in range(1, 4):
        boundary = 1 + (n - 1) * quartile / 4
        if rank <= boundary:
            return f"Q{quartile}"
    return "Q4"


def _method_summary(rows: list[dict], quartiles: dict | None = None) -> list[dict]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    best_by_instance = {}
    for row in rows:
        key = (row["dataset"], row["instancia"])
        best_by_instance[key] = max(
            best_by_instance.get(key, -math.inf), round(float(row["razao"]), 4)
        )
        group_key = (row["metodo"],)
        if quartiles is not None:
            group_key += (quartiles[key],)
        groups[group_key].append(row)

    output = []
    for group_key, group in sorted(groups.items()):
        gaps = [float(row["gap_pct"]) for row in group]
        unique_instances = {(row["dataset"], row["instancia"]) for row in group}
        wins = sum(
            abs(
                float(row["razao"])
                - best_by_instance[(row["dataset"], row["instancia"])]
            )
            <= 0.00005
            for row in group
        )
        output.append(
            {
                **dict(zip(("metodo", "quartil"), group_key)),
                "instancias": len(unique_instances),
                "gap_medio_pct": statistics.mean(gaps),
                "gap_mediano_pct": statistics.median(gaps),
                "BKS_atingida": sum(abs(gap) <= 0.01 for gap in gaps),
                "superou_BKS": sum(gap < -0.01 for gap in gaps),
                "melhor_razao": wins,
                "tempo_medio_s": statistics.mean(
                    _number(row, "tempo_s") for row in group
                ),
            }
        )
    return output


def _method_summary_by_dataset(rows: list[dict]) -> list[dict]:
    output = []
    datasets = sorted({row["dataset"] for row in rows})
    for dataset in datasets:
        for summary in _method_summary(
            [row for row in rows if row["dataset"] == dataset]
        ):
            output.append({"dataset": dataset, **summary})
    return output


def _local_rows(results: Path) -> list[dict]:
    main = _read(results / "heuristicas_com_infomap_local.csv")
    tabu = _read(results / "heuristicas_tabu_local.csv")
    ablation = _read(results / "metricas_crescimento/metricas_por_instancia.csv")
    output = []
    for row in main + tabu:
        output.append(
            {
                "dataset": "local_nao_verificado",
                "instancia": row["instancia"],
                "formulacao": "onda_unica_sem_BKS_confirmada",
                "metodo": row["metodo"],
                "razao": row["razao"],
                "BKS": "",
                "gap_pct": "",
                "corredores": row["corredores"],
                "pedidos": row["pedidos"],
                "unidades": row["unidades"],
                "tempo_s": row["tempo_s"],
                "viavel": row.get("viavel", True),
                **{
                    key: row[key]
                    for key in (
                        "semente",
                        "max_iter",
                        "tabu_tenure",
                        "candidatos",
                        "paciencia",
                    )
                    if key in row
                },
            }
        )
    for row in ablation:
        dataset, instance = row["instancia"].split("/", 1)
        output.append(
            {
                "dataset": "local_nao_verificado",
                "instancia": instance,
                "formulacao": "onda_unica_sem_BKS_confirmada",
                "metodo": f"H3-{row['metrica']}",
                "razao": row["razao"],
                "BKS": "",
                "gap_pct": "",
                "corredores": row["n_corredores"],
                "pedidos": "",
                "unidades": row["unidades"],
                "tempo_s": row["tempo_s"],
                "pagerank_percentil_medio_selecionado":
                    row["pagerank_percentil_medio_selecionado"],
                "pagerank_fracao_top10_selecionada":
                    row["pagerank_fracao_top10_selecionada"],
            }
        )
    counts = defaultdict(int)
    for row in output:
        counts[row["instancia"]] += 1
    if len(counts) != 20 or set(counts.values()) != {16}:
        raise ValueError("o conjunto local deve conter 20 instâncias e 16 métodos por instância")
    return output


def _classical_rows(results: Path) -> list[dict]:
    output = []
    for filename, origin in (
        ("classical_obp_small_all_orders.csv", "Zalando-small-gerado"),
        ("classical_obp_synthetic_network_search.csv", "sintetico-controlado"),
    ):
        for row in _read(results / filename):
            output.append(
                {
                    **row,
                    "origem": origin,
                    "formulacao": "OBP_classico_backlog_completo_com_rota",
                    "BKS": "",
                }
            )
    return output


def _classical_summary(rows: list[dict]) -> list[dict]:
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        groups[(row["dataset"], row["method"])].append(row)
    output = []
    for (profile, method), group in sorted(groups.items()):
        distances = [_number(row, "total_distance") for row in group]
        output.append(
            {
                "perfil": profile,
                "metodo": method,
                "instancias": len({row["instance"] for row in group}),
                "execucoes": len(group),
                "distancia_media": statistics.mean(distances),
                "distancia_dp": statistics.stdev(distances) if len(distances) > 1 else 0,
                "melhoria_media_vs_DGA_pct": statistics.mean(
                    _number(row, "improvement_vs_DGA_pct") for row in group
                ),
                "densidade_media": statistics.mean(
                    _number(row, "network_density") for row in group
                ),
                "pagerank_cv_medio": statistics.mean(
                    _number(row, "pagerank_cv") for row in group
                ),
                "tempo_medio_s": statistics.mean(
                    _number(row, "runtime_s") for row in group
                ),
            }
        )
    return output


def _classical_paired_summary(rows: list[dict]) -> list[dict]:
    output = []
    for profile in sorted({row["dataset"] for row in rows}):
        for baseline, guided in (("TS", "TS-network"), ("GA", "GA-network")):
            baseline_values = {
                (row["instance"], row["seed"]): _number(row, "total_distance")
                for row in rows
                if row["dataset"] == profile and row["method"] == baseline
            }
            guided_values = {
                (row["instance"], row["seed"]): _number(row, "total_distance")
                for row in rows
                if row["dataset"] == profile and row["method"] == guided
            }
            paired = sorted(set(baseline_values) & set(guided_values))
            if not paired:
                continue
            reductions = [
                100
                * (baseline_values[key] - guided_values[key])
                / baseline_values[key]
                for key in paired
            ]
            wins = sum(value > 1e-12 for value in reductions)
            ties = sum(abs(value) <= 1e-12 for value in reductions)
            output.append(
                {
                    "perfil": profile,
                    "baseline": baseline,
                    "guiado_por_rede": guided,
                    "pares": len(paired),
                    "reducao_media_pct": statistics.mean(reductions),
                    "vitorias": wins,
                    "empates": ties,
                    "derrotas": len(paired) - wins - ties,
                }
            )
    return output


def _network_characteristic_summary(rows: list[dict]) -> list[dict]:
    features = (
        ("densidade_GOA", "densidade_GOA"),
        ("densidade_GA", "rede_A_densidade"),
        ("densidade_GO_corredores", "rede_O_corredores_densidade"),
        ("isolados_GA", "rede_A_isolados_frac"),
        ("maior_componente_GA", "rede_A_maior_comp_frac"),
        ("agrupamento_GA", "rede_A_agrupamento"),
        ("modularidade_GA", "rede_A_modularidade"),
    )
    output = []
    for label, field in features:
        if any(row.get(field, "") == "" for row in rows):
            raise ValueError(f"métrica ausente para estratificação: {field}")
        values = {
            (row["dataset"], row["instancia"]): float(row[field])
            for row in rows
        }
        ordered = sorted(values, key=lambda key: (values[key], key))
        quartiles = {
            key: _rank_quartile(index, len(ordered))
            for index, key in enumerate(ordered)
        }
        for summary in _method_summary(rows, quartiles):
            output.append({"metrica_rede": label, **summary})
    return output


def _characteristic_winners(rows: list[dict]) -> list[dict]:
    labels = {
        "densidade_GOA": r"Densidade $G_{OA}$",
        "densidade_GA": r"Densidade $G_A$",
        "densidade_GO_corredores": r"Densidade $G_O$",
        "isolados_GA": r"Isolados em $G_A$",
        "maior_componente_GA": r"Componente gigante $G_A$",
        "agrupamento_GA": r"Agrupamento $G_A$",
        "modularidade_GA": r"Modularidade $G_A$",
    }
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        grouped[(row["metrica_rede"], row["quartil"])].append(row)
    output = []
    for (feature, quartile), group in sorted(grouped.items()):
        best_gap = min(float(row["gap_medio_pct"]) for row in group)
        best_methods = sorted(
            row["metodo"]
            for row in group
            if abs(float(row["gap_medio_pct"]) - best_gap) <= 0.00005
        )
        output.append(
            {
                "caracteristica": labels[feature],
                "metrica_rede": feature,
                "quartil": quartile,
                "instancias": group[0]["instancias"],
                "melhor_metodo": "; ".join(best_methods),
                "gap_medio_pct": best_gap,
            }
        )
    return output


def _latex(official_summary: list[dict], density_summary: list[dict],
           dataset_summary: list[dict], h3_rows: list[dict],
           classical_summary: list[dict], paired_summary: list[dict],
           characteristic_winners: list[dict]) -> str:
    def number(value, digits=2):
        return f"{float(value):.{digits}f}".replace(".", "{,}")

    methods = []
    for row in official_summary:
        methods.append(
            f"{row['metodo']} & {number(row['gap_medio_pct'])} & "
            f"{number(row['gap_mediano_pct'])} & {row['BKS_atingida']}/50 & "
            f"{row['superou_BKS']} & {row['melhor_razao']} & "
            f"{number(row['tempo_medio_s'])} \\\\"
        )
    density = []
    for row in density_summary:
        density.append(
            f"{row['quartil']} & {row['metodo']} & {row['instancias']} & "
            f"{number(row['gap_medio_pct'])} & {row['BKS_atingida']} & "
            f"{row['melhor_razao']} \\\\"
        )
    characteristic_rows = []
    for row in characteristic_winners:
        best_methods = row["melhor_metodo"].replace("_", r"\_")
        characteristic_rows.append(
            f"{row['caracteristica']} & {row['quartil']} & "
            f"{row['instancias']} & {best_methods} & "
            f"{number(row['gap_medio_pct'])} \\\\"
        )
    by_dataset = []
    for row in dataset_summary:
        by_dataset.append(
            f"{row['dataset']} & {row['metodo']} & "
            f"{number(row['gap_medio_pct'])} & "
            f"{number(row['gap_mediano_pct'])} & "
            f"{row['BKS_atingida']}/{row['instancias']} & "
            f"{row['melhor_razao']} & {number(row['tempo_medio_s'])} \\\\"
        )
    centralities = []
    for row in h3_rows:
        centralities.append(
            f"{row['metodo'].removeprefix('H3-')} & "
            f"{number(row['gap_medio_pct'])} & {row['BKS_atingida']}/50 & "
            f"{number(row.get('pagerank_percentil_medio_selecionado', 0))} & "
            f"{number(row.get('pagerank_fracao_top10_selecionada', 0))} \\\\"
        )
    classical = []
    for row in classical_summary:
        classical.append(
            f"{row['perfil']} & {row['metodo']} & "
            f"{number(row['distancia_media'], 1)} & "
            f"{number(row['melhoria_media_vs_DGA_pct'])} & "
            f"{number(row['densidade_media'], 4)} & "
            f"{number(row['pagerank_cv_medio'], 3)} \\\\"
        )
    paired = []
    for row in paired_summary:
        paired.append(
            f"{row['perfil']} & {row['baseline']} vs. {row['guiado_por_rede']} & "
            f"{row['pares']} & {number(row['reducao_media_pct'])} & "
            f"{row['vitorias']}/{row['empates']}/{row['derrotas']} \\\\"
        )
    return r"""\begin{table*}[t]
\centering
\caption{Resultados nas 50 instâncias oficiais do desafio SBPO: gap para a BKS, frequência de igualdade ou superação da referência, vitórias por instância e tempo. A BKS foi validada em 50/50 casos.}
\label{tab:resultados_completos_oficiais}
\scriptsize
\begin{tabular}{lrrrrrr}
\hline
\textbf{Método} & \textbf{Gap médio (\%)} & \textbf{Gap mediano (\%)} & \textbf{BKS} & \textbf{Superou BKS} & \textbf{Melhor razão} & \textbf{Tempo (s)} \\ \hline
""" + "\n".join(methods) + r"""
\hline
\end{tabular}
\end{table*}

\begin{table*}[t]
\centering
\caption{Método com menor gap médio em cada quartil das características estruturais. Os quartis são descritivos; empates são listados.}
\label{tab:melhor_metodo_caracteristicas}
\scriptsize
\begin{tabular}{llrlr}
\hline
\textbf{Característica} & \textbf{Quartil} & \textbf{n} & \textbf{Método(s)} & \textbf{Gap médio (\%)} \\ \hline
""" + "\n".join(characteristic_rows) + r"""
\hline
\end{tabular}
\end{table*}

\begin{table*}[t]
\centering
\caption{Desempenho por quartis da densidade do grafo bipartido pedido--corredor $G_{OA}$. Q1 contém as instâncias mais esparsas. Resultados descritivos, sem interpretação causal.}
\label{tab:resultados_por_densidade}
\scriptsize
\begin{tabular}{llrrrr}
\hline
\textbf{Quartil} & \textbf{Método} & \textbf{Instâncias} & \textbf{Gap médio (\%)} & \textbf{BKS} & \textbf{Melhor razão} \\ \hline
""" + "\n".join(density) + r"""
\hline
\end{tabular}
\end{table*}

\begin{table*}[t]
\centering
\caption{Resultados oficiais separados pelos conjuntos A, B e X.}
\label{tab:resultados_por_conjunto}
\scriptsize
\begin{tabular}{llrrrrr}
\hline
\textbf{Conjunto} & \textbf{Método} & \textbf{Gap médio (\%)} & \textbf{Gap mediano (\%)} & \textbf{BKS} & \textbf{Melhor razão} & \textbf{Tempo (s)} \\ \hline
""" + "\n".join(by_dataset) + r"""
\hline
\end{tabular}
\end{table*}

\begin{table}[t]
\centering
\caption{Ablação oficial da regra de priorização da H3. O perfil PageRank descreve os corredores selecionados, não uma classificação de instâncias por PageRank global.}
\label{tab:ablation_h3_centralidades}
\scriptsize
\begin{tabular}{lrrrr}
\hline
\textbf{Critério H3} & \textbf{Gap médio (\%)} & \textbf{BKS} & \textbf{Percentil médio PageRank} & \textbf{Fração top 10\%} \\ \hline
""" + "\n".join(centralities) + r"""
\hline
\end{tabular}
\end{table}

\begin{table*}[t]
\centering
\caption{OBP clássico de backlog completo no benchmark Zalando pequeno e em instâncias sintéticas. O objetivo é distância de percurso, sem BKS; não comparar esses valores com o gap SBPO.}
\label{tab:obp_classico_completo}
\scriptsize
\begin{tabular}{llrrrr}
\hline
\textbf{Perfil} & \textbf{Método} & \textbf{Distância média} & \textbf{Melhoria vs DGA (\%)} & \textbf{Densidade média} & \textbf{CV PageRank médio} \\ \hline
""" + "\n".join(classical) + r"""
\hline
\end{tabular}
\end{table*}

\begin{table*}[t]
\centering
\caption{Efeito pareado da orientação por rede no OBP clássico. Redução positiva significa menor distância para a variante guiada.}
\label{tab:obp_classico_ablation}
\scriptsize
\begin{tabular}{llrrr}
\hline
\textbf{Perfil} & \textbf{Comparação} & \textbf{Pares} & \textbf{Redução média (\%)} & \textbf{Vitórias/empates/derrotas} \\ \hline
""" + "\n".join(paired) + r"""
\hline
\end{tabular}
\end{table*}
"""


def consolidate(results: Path, output: Path) -> None:
    official = _official_rows(results)
    quartiles = _density_quartiles(official)
    primary = [row for row in official if not row["metodo"].startswith("H3-")]
    h3_variants = [row for row in official if row["metodo"].startswith("H3-")]
    summary = _method_summary(primary)
    dataset_summary = _method_summary_by_dataset(primary)
    density_summary = _method_summary(primary, quartiles)
    network_summary = _network_characteristic_summary(official)
    characteristic_winners = _characteristic_winners(network_summary)
    h3_summary = [
        row for row in _method_summary(h3_variants)
    ]
    h3_density_summary = _method_summary(h3_variants, quartiles)
    h3_profiles = defaultdict(list)
    for row in official:
        if row["metodo"].startswith("H3-"):
            h3_profiles[row["metodo"]].append(row)
    for row in h3_summary:
        group = h3_profiles[row["metodo"]]
        for metric in (
            "pagerank_percentil_medio_selecionado",
            "pagerank_fracao_top10_selecionada",
            "grau_percentil_medio_selecionado",
            "forca_percentil_medio_selecionado",
        ):
            vals = [
                _number(item, f"perfil_{metric}")
                for item in group
                if item.get(f"perfil_{metric}", "") != ""
            ]
            row[metric] = statistics.mean(vals) if vals else ""

    local = _local_rows(results)
    classical = _classical_rows(results)
    classical_summary = _classical_summary(classical)
    paired_summary = _classical_paired_summary(classical)
    _write(output / "mercado_livre_por_instancia.csv", official)
    _write(output / "mercado_livre_resumo_metodos.csv", summary)
    _write(output / "mercado_livre_resumo_por_conjunto.csv", dataset_summary)
    _write(output / "mercado_livre_resumo_densidade.csv", density_summary)
    _write(output / "mercado_livre_resumo_caracteristicas.csv", network_summary)
    _write(output / "mercado_livre_vencedores_caracteristicas.csv", characteristic_winners)
    _write(output / "mercado_livre_resumo_h3_centralidades.csv", h3_summary)
    _write(output / "mercado_livre_resumo_h3_densidade.csv", h3_density_summary)
    _write(output / "instancias_locais_sem_bks.csv", local)
    _write(output / "obp_classico_execucoes.csv", classical)
    _write(output / "obp_classico_resumo.csv", classical_summary)
    _write(output / "obp_classico_ablation_rede.csv", paired_summary)
    (output / "tabelas_completas.tex").write_text(
        _latex(
            summary,
            density_summary,
            dataset_summary,
            h3_summary,
            classical_summary,
            paired_summary,
            characteristic_winners,
        ),
        encoding="utf-8",
    )
    print(
        f"50 instâncias oficiais ({len(official)} linhas); "
        f"20 locais ({len(local)} linhas); "
        f"{len(classical)} execuções OBP clássico"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    consolidate(args.results, args.output)


if __name__ == "__main__":
    main()
