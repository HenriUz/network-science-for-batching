"""Complementos determinísticos da análise de robustez da rede de pedidos.

Execute a partir da raiz do repositório com:
    python3 src/robustness_complements.py

Os resultados são gravados em ``results/robustez_complementos``. Para evitar
sobrescritas, o programa interrompe se essa pasta já contiver arquivos.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import json
import math
import statistics
import time
from pathlib import Path
from typing import Any, Iterable

import igraph as ig
import matplotlib.pyplot as plt
import numpy as np

from methods.similarity import common_aisles
from process.dataset import Problem
from process.graph import Graph


ROOT = Path(__file__).resolve().parents[1]
DATASET_DIR = ROOT / "dataset"
DEFAULT_OUTPUT_DIR = ROOT / "results" / "robustez_complementos"
FRACTIONS = (0.05, 0.10, 0.15, 0.20, 0.25, 0.30)
SEEDS = tuple(range(2025, 2055))


def removal_count(node_count: int, fraction: float) -> int:
    """Retorna o mesmo arredondamento Python usado pela análise de ataque."""
    return max(0, int(round(node_count * fraction)))


def summarize_robustness(
    graph: ig.Graph,
    original_node_count: int,
    remaining_weight: float,
    original_weight: float,
) -> dict[str, float | int]:
    """Calcula S(f), W(f) e K(f) para o grafo corrente."""
    component_sizes = graph.connected_components().sizes() if graph.vcount() else []
    gcc_size = max(component_sizes, default=0)
    return {
        "gcc_size": gcc_size,
        "S": gcc_size / original_node_count if original_node_count else 0.0,
        "W": remaining_weight / original_weight if original_weight > 0 else 0.0,
        "K": len(component_sizes),
    }


def _remove_original_vertices(
    graph: ig.Graph,
    vertices_to_remove: list[int],
    previously_removed: list[int],
) -> list[int]:
    """Mapeia IDs originais para os índices atuais e remove-os em lote.

    igraph renumera os vértices após cada remoção. Como a ordem relativa dos
    vértices restantes é preservada, subtrair os IDs já removidos menores
    produz os índices atuais correspondentes.
    """
    original_ids = sorted(vertices_to_remove)
    current_ids = [
        vertex_id - bisect.bisect_left(previously_removed, vertex_id)
        for vertex_id in original_ids
    ]
    graph.delete_vertices(current_ids)
    return sorted((*previously_removed, *original_ids))


def _weight_removed_in_batch(
    sources: np.ndarray,
    targets: np.ndarray,
    weights: np.ndarray,
    newly_removed_mask: np.ndarray,
    previously_removed_mask: np.ndarray,
) -> float:
    """Soma cada aresta que se tornou incidente a removidos exatamente uma vez."""
    touches_new = newly_removed_mask[sources] | newly_removed_mask[targets]
    touches_old = previously_removed_mask[sources] | previously_removed_mask[targets]
    return float(np.sum(weights[touches_new & ~touches_old], dtype=np.float64))


def metrics_for_removal_order(
    graph: ig.Graph,
    removal_order: Iterable[int],
    fractions: tuple[float, ...] = FRACTIONS,
) -> list[dict[str, float | int]]:
    """Avalia remoções prefixadas, atualizando o grafo sem reconstruí-lo por fração."""
    node_count = graph.vcount()
    edges = np.asarray(graph.get_edgelist(), dtype=np.int32).reshape((-1, 2))
    sources = edges[:, 0]
    targets = edges[:, 1]
    weights = np.asarray(graph.es["weight"], dtype=np.float64)
    original_weight = float(np.sum(weights, dtype=np.float64))
    remaining_weight = original_weight

    order = list(removal_order)
    working_graph = graph.copy()
    removed_mask = np.zeros(node_count, dtype=bool)
    removed_original_ids: list[int] = []
    previous_count = 0
    results: list[dict[str, float | int]] = []

    for fraction in fractions:
        target_count = removal_count(node_count, fraction)
        next_vertices = order[previous_count:target_count]
        if next_vertices:
            new_mask = np.zeros(node_count, dtype=bool)
            new_mask[next_vertices] = True
            remaining_weight -= _weight_removed_in_batch(
                sources,
                targets,
                weights,
                new_mask,
                removed_mask,
            )
            removed_original_ids = _remove_original_vertices(
                working_graph,
                next_vertices,
                removed_original_ids,
            )
            removed_mask |= new_mask

        metrics = summarize_robustness(
            working_graph,
            node_count,
            remaining_weight,
            original_weight,
        )
        metrics["fraction"] = fraction
        metrics["removed_orders"] = target_count
        results.append(metrics)
        previous_count = target_count

    return results


def targeted_order(graph: ig.Graph) -> list[int]:
    """Ordena uma vez pela força no grafo original; empates mantêm índice crescente."""
    strengths = graph.strength(weights="weight")
    return sorted(range(graph.vcount()), key=lambda vertex: strengths[vertex], reverse=True)


def random_orders(node_count: int) -> dict[int, list[int]]:
    """Cria permutações reproduzíveis; cada prefixo representa uma falha aleatória."""
    return {
        seed: np.random.default_rng(seed).permutation(node_count).tolist()
        for seed in SEEDS
    }


def sample_mean_std(values: list[float]) -> tuple[float, float]:
    """Calcula média e desvio padrão amostral."""
    if not values:
        return math.nan, math.nan
    return statistics.mean(values), statistics.stdev(values) if len(values) > 1 else 0.0


def molloy_reed_metrics(graph: ig.Graph) -> dict[str, Any]:
    """Calcula momentos do grau e os limiares de Molloy-Reed e Erdős-Rényi."""
    degrees = np.asarray(graph.degree(), dtype=np.float64)
    mean_degree = float(np.mean(degrees)) if degrees.size else 0.0
    mean_degree_squared = float(np.mean(np.square(degrees))) if degrees.size else 0.0
    kappa = mean_degree_squared / mean_degree if mean_degree > 0 else math.nan
    fc: float | str = (
        1.0 - 1.0 / (kappa - 1.0)
        if math.isfinite(kappa) and kappa > 2.0
        else "sem componente gigante"
    )
    fc_er: float | str = (
        1.0 - 1.0 / mean_degree if mean_degree > 0 else "indefinido (grau médio zero)"
    )
    return {
        "mean_degree": mean_degree,
        "mean_degree_squared": mean_degree_squared,
        "kappa": kappa,
        "fc": fc,
        "fc_er": fc_er,
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Grava uma tabela CSV com cabeçalho determinístico."""
    if not rows:
        raise ValueError(f"Não há linhas para gravar em {path}")
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _rounded_count_rows(
    instance_paths: list[Path], node_counts: dict[str, int]
) -> list[dict[str, Any]]:
    rows = []
    for path in instance_paths:
        instance = path.stem
        node_count = node_counts[instance]
        rows.append(
            {
                "instance": instance,
                "N": node_count,
                **{
                    f"removed_f_{fraction:.2f}": removal_count(node_count, fraction)
                    for fraction in FRACTIONS
                },
            }
        )
    return rows


def _aggregate_rows(
    attack_rows: list[dict[str, Any]],
    random_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    aggregate: list[dict[str, Any]] = []
    for fraction in FRACTIONS:
        attack_at_fraction = [row for row in attack_rows if row["fraction"] == fraction]
        random_at_fraction = [row for row in random_rows if row["fraction"] == fraction]
        row: dict[str, Any] = {"fraction": fraction}
        for metric in ("S", "W", "K"):
            attack_values = [float(result[metric]) for result in attack_at_fraction]
            random_instance_means = [
                float(result[f"{metric}_mean"]) for result in random_at_fraction
            ]
            random_seed_stds = [
                float(result[f"{metric}_std"]) for result in random_at_fraction
            ]
            row.update(
                {
                    f"attack_{metric}_mean": statistics.mean(attack_values),
                    f"attack_{metric}_median": statistics.median(attack_values),
                    f"attack_{metric}_std_instances": (
                        statistics.stdev(attack_values) if len(attack_values) > 1 else 0.0
                    ),
                    f"random_{metric}_mean": statistics.mean(random_instance_means),
                    f"random_{metric}_median": statistics.median(random_instance_means),
                    f"random_{metric}_std_instances": (
                        statistics.stdev(random_instance_means)
                        if len(random_instance_means) > 1
                        else 0.0
                    ),
                    f"random_{metric}_mean_seed_std": statistics.mean(random_seed_stds),
                }
            )
        aggregate.append(row)
    return aggregate


def _format_decimal(value: float, digits: int = 3) -> str:
    if not math.isfinite(value):
        return r"\text{n/d}"
    return f"{value:.{digits}f}".replace(".", "{,}")


def _format_fc(value: Any) -> str:
    if isinstance(value, str):
        return rf"\text{{{value}}}"
    return _format_decimal(float(value), 5)


def _write_plot(aggregate_rows: list[dict[str, Any]], destination: Path) -> None:
    """Plota médias entre instâncias e faixas de um desvio padrão entre instâncias."""
    fractions = np.asarray([row["fraction"] * 100 for row in aggregate_rows])
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), constrained_layout=True)
    colors = {"attack": "#B23A48", "random": "#2D7FB8"}

    for axis, metric, title in zip(axes, ("S", "W"), ("S(f): maior componente", "W(f): peso preservado")):
        for scenario, name in (("attack", "Ataque"), ("random", "Aleatório")):
            means = np.asarray([row[f"{scenario}_{metric}_mean"] for row in aggregate_rows])
            stds = np.asarray(
                [row[f"{scenario}_{metric}_std_instances"] for row in aggregate_rows]
            )
            color = colors[scenario]
            axis.plot(
                fractions,
                means,
                marker="o",
                linewidth=2,
                color=color,
                label=f"{name}: média entre instâncias",
            )
            axis.fill_between(
                fractions,
                means - stds,
                means + stds,
                color=color,
                alpha=0.16,
                label=f"{name}: ±1 dp entre instâncias",
            )
        axis.set(
            xlabel="Pedidos removidos, f (%)",
            ylabel=metric,
            title=title,
            xticks=fractions,
        )
        axis.grid(True, linestyle="--", alpha=0.35)
        axis.legend(fontsize=8)

    fig.suptitle(
        "Ataque por força ponderada × remoção aleatória\n"
        "Referência aleatória: média de 30 seeds por instância; "
        "faixas: ±1 desvio padrão entre instâncias"
    )
    fig.savefig(destination, dpi=180, bbox_inches="tight")
    plt.close(fig)


def _latex_escape_instance(instance: str) -> str:
    return instance.replace("_", r"\_")


def _write_latex(
    destination: Path,
    network_rows: list[dict[str, Any]],
    aggregate_rows: list[dict[str, Any]],
) -> None:
    """Escreve pseudocódigos e tabelas prontos para inclusão no artigo."""
    tex: list[str] = [
        "% Pacotes necessários no preâmbulo: \\usepackage{algorithm}",
        "% e \\usepackage{algpseudocode}.",
        "% Pseudocódigo de ataque derivado de:",
        "% src/notebooks/robustez_da_rede.ipynb:remove_nodes_by_strength "
        "e compute_robustness_metrics.",
        r"\begin{algorithm}",
        r"\caption{Remoção direcionada por força ponderada}",
        r"\begin{algorithmic}[1]",
        r"\Require Grafo original $G=(V,E)$, pesos $p_{ij}$, frações $F$",
        r"\State $N \gets |V|$; calcule $s_i \gets \sum_j p_{ij}$ para todo $i\in V$",
        r"\State $w_0 \gets \sum_{\{i,j\}\in E}p_{ij}$",
        r"\State $L \gets$ ordenação estável de $V$ por $s_i$ decrescente",
        r"\Comment{empate: menor índice do pedido primeiro}",
        r"\ForAll{$f\in F$}",
        r"\State $n_f \gets \max(0,\operatorname{int}(\operatorname{round}_{Python}(Nf)))$",
        r"\Comment{arredondamento ao inteiro mais próximo; empate em .5 para par}",
        r"\State $G_f \gets$ cópia de $G$",
        r"\State Remova de $G_f$ os primeiros $n_f$ vértices de $L$, em lote",
        r"\State $S(f)\gets |GCC(G_f)|/N$; $W(f)\gets \sum_{e\in E(G_f)}p_e/w_0$",
        r"\State $K(f)\gets$ número de componentes de $G_f$, incluindo vértices isolados",
        r"\Comment{para grafo vazio, $S(f)=W(f)=K(f)=0$}",
        r"\EndFor",
        r"\end{algorithmic}",
        r"\end{algorithm}",
        "",
        "% A sequência aleatória de cada seed é uma permutação prefixada.",
        "% Seeds fixas: 2025--2054; gerador numpy.random.default_rng.",
        r"\begin{algorithm}",
        r"\caption{Referência de remoção aleatória}",
        r"\begin{algorithmic}[1]",
        r"\Require Grafo original $G=(V,E)$, frações $F$, seeds $R=\{2025,\ldots,2054\}$",
        r"\State $N\gets |V|$; $w_0 \gets \sum_{\{i,j\}\in E}p_{ij}$",
        r"\ForAll{$r\in R$}",
        r"\State Gere $\pi_r$, permutação uniforme de $V$, com a seed $r$",
        r"\State Use a mesma permutação para formar prefixos aninhados nas frações",
        r"\ForAll{$f\in F$}",
        r"\State $n_f \gets \max(0,\operatorname{int}(\operatorname{round}_{Python}(|V|f)))$",
        r"\State $G_{r,f} \gets$ cópia de $G$; remova os primeiros $n_f$ vértices de $\pi_r$",
        r"\State $S_r(f)\gets |GCC(G_{r,f})|/|V|$; $W_r(f)\gets \sum_{e\in E(G_{r,f})}p_e/w_0$",
        r"\State $K_r(f)\gets$ número de componentes, incluindo vértices isolados",
        r"\EndFor",
        r"\EndFor",
        r"\State Para cada instância e $f$, reporte média e desvio padrão entre as 30 seeds",
        r"\end{algorithmic}",
        r"\end{algorithm}",
        "",
        r"\begin{table}[t]",
        r"\centering",
        r"\caption{Momentos da distribuição de graus e limiares de percolação}",
        r"\resizebox{\columnwidth}{!}{%",
        r"\begin{tabular}{lrrrrr}",
        r"\hline",
        r"Instância & $\langle k\rangle$ & $\langle k^2\rangle$ & $\kappa$ & $f_c$ & $f_c^{ER}$ \\",
        r"\hline",
    ]
    for row in network_rows:
        tex.append(
            f"{_latex_escape_instance(row['instance'])} & "
            f"{_format_decimal(float(row['mean_degree']))} & "
            f"{_format_decimal(float(row['mean_degree_squared']))} & "
            f"{_format_decimal(float(row['kappa']))} & "
            f"{_format_fc(row['fc'])} & {_format_fc(row['fc_er'])} \\\\"
        )
    tex.extend(
        [
            r"\hline",
            r"\end{tabular}%",
            r"}",
            r"\end{table}",
            "",
            r"\begin{table}[t]",
            r"\centering",
            r"\caption{Ataque direcionado e remoção aleatória entre instâncias}",
            r"\resizebox{\columnwidth}{!}{%",
            r"\begin{tabular}{rrrrr}",
            r"\hline",
            r"$f$ & $S(f)$ ataque & $S(f)$ aleatório & $W(f)$ ataque & $W(f)$ aleatório \\",
            r" & \multicolumn{4}{c}{Média (mediana; desvio padrão)} \\",
            r"\hline",
        ]
    )
    for row in aggregate_rows:
        fraction = f"{row['fraction'] * 100:.0f}".replace(".", "{,}")

        def summary_cell(scenario: str, metric: str) -> str:
            return (
                f"{_format_decimal(row[f'{scenario}_{metric}_mean'])} "
                f"({_format_decimal(row[f'{scenario}_{metric}_median'])}; "
                f"{_format_decimal(row[f'{scenario}_{metric}_std_instances'])})"
            )

        tex.append(
            f"{fraction}\\% & "
            f"{summary_cell('attack', 'S')} & "
            f"{summary_cell('random', 'S')} & "
            f"{summary_cell('attack', 'W')} & "
            f"{summary_cell('random', 'W')} \\\\"
        )
    tex.extend(
        [
            r"\hline",
            r"\end{tabular}%",
            r"}",
            r"\vspace{1mm}",
            r"\parbox{\columnwidth}{\footnotesize As faixas de variabilidade são desvios padrão entre instâncias. Para remoção aleatória, cada valor por instância é a média de 30 seeds fixas (2025--2054); o desvio padrão por seed está nos CSVs.}",
            r"\end{table}",
            "",
        ]
    )

    last = aggregate_rows[-1]
    result_paragraph = (
        "Na remoção de 30\\% dos pedidos, a média entre instâncias de "
        f"$S(f)$ foi {_format_decimal(last['attack_S_mean'])} "
        f"(ataque) e {_format_decimal(last['random_S_mean'])} (aleatória); "
        f"para $W(f)$, foi {_format_decimal(last['attack_W_mean'])} "
        f"(ataque) e {_format_decimal(last['random_W_mean'])} (aleatória). "
        "As estatísticas aleatórias são médias por instância sobre 30 seeds."
    )
    tex.extend([r"\paragraph{Resultados.} " + result_paragraph, ""])
    destination.write_text("\n".join(tex), encoding="utf-8")


def run(output_dir: Path) -> dict[str, Any]:
    """Executa Molloy--Reed, ataque, referência aleatória e agregações."""
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(
            f"A pasta de saída já contém arquivos; nada foi sobrescrito: {output_dir}"
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    instance_paths = sorted(DATASET_DIR.glob("instance_*.txt"))
    if not instance_paths:
        raise FileNotFoundError(f"Nenhuma instância encontrada em {DATASET_DIR}")

    network_rows: list[dict[str, Any]] = []
    attack_rows: list[dict[str, Any]] = []
    random_rows: list[dict[str, Any]] = []
    node_counts: dict[str, int] = {}
    runtime_rows: list[dict[str, Any]] = []
    started_at = time.perf_counter()

    for instance_path in instance_paths:
        instance_started = time.perf_counter()
        problem = Problem(str(instance_path))
        graph = Graph(problem, common_aisles).g
        build_seconds = time.perf_counter() - instance_started
        instance = instance_path.stem
        node_count = graph.vcount()
        node_counts[instance] = node_count

        network_row = {"instance": instance, **molloy_reed_metrics(graph)}
        network_rows.append(network_row)

        attack_started = time.perf_counter()
        attack_results = metrics_for_removal_order(graph, targeted_order(graph))
        for result in attack_results:
            attack_rows.append({"instance": instance, **result})
        attack_seconds = time.perf_counter() - attack_started

        random_started = time.perf_counter()
        seed_results = {metric: [] for metric in ("S", "W", "K")}
        for seed, order in random_orders(node_count).items():
            for result in metrics_for_removal_order(graph, order):
                for metric in ("S", "W", "K"):
                    seed_results[metric].append((result["fraction"], seed, result[metric]))

        for fraction in FRACTIONS:
            row: dict[str, Any] = {
                "instance": instance,
                "fraction": fraction,
                "removed_orders": removal_count(node_count, fraction),
                "seed_count": len(SEEDS),
                "seeds": ";".join(map(str, SEEDS)),
            }
            for metric in ("S", "W", "K"):
                values = [
                    float(value)
                    for value_fraction, _, value in seed_results[metric]
                    if value_fraction == fraction
                ]
                row[f"{metric}_mean"], row[f"{metric}_std"] = sample_mean_std(values)
            random_rows.append(row)
        random_seconds = time.perf_counter() - random_started

        runtime_rows.append(
            {
                "instance": instance,
                "nodes": node_count,
                "edges": graph.ecount(),
                "graph_build_seconds": round(build_seconds, 3),
                "attack_seconds": round(attack_seconds, 3),
                "random_reference_seconds": round(random_seconds, 3),
            }
        )
        print(
            f"{instance}: N={node_count:,}, E={graph.ecount():,}; "
            f"construção={build_seconds:.1f}s, ataque={attack_seconds:.1f}s, "
            f"aleatório (30 seeds)={random_seconds:.1f}s",
            flush=True,
        )

    aggregate_rows = _aggregate_rows(attack_rows, random_rows)
    write_csv(output_dir / "molloy_reed_by_instance.csv", network_rows)
    write_csv(output_dir / "attack_by_instance.csv", attack_rows)
    write_csv(output_dir / "random_reference_by_instance.csv", random_rows)
    write_csv(output_dir / "aggregate_by_fraction.csv", aggregate_rows)
    write_csv(
        output_dir / "removed_orders_by_instance.csv",
        _rounded_count_rows(instance_paths, node_counts),
    )
    write_csv(output_dir / "runtime_by_instance.csv", runtime_rows)
    _write_plot(aggregate_rows, output_dir / "attack_vs_random.png")
    _write_latex(
        output_dir / "robustez_complementos.tex",
        network_rows,
        aggregate_rows,
    )

    total_seconds = time.perf_counter() - started_at
    metadata = {
        "fractions": list(FRACTIONS),
        "random_seeds": list(SEEDS),
        "random_generator": "numpy.random.default_rng(seed).permutation(N)",
        "removal_count": "max(0, int(round(N * f))); Python ties-to-even",
        "ranking": "static original weighted strength, descending; stable ties by vertex index",
        "random_prefixes": "one random permutation per seed, nested prefixes for fractions",
        "within_instance_std": "sample standard deviation (ddof=1) across seeds",
        "between_instance_std": "sample standard deviation across instance-level values",
        "total_seconds": round(total_seconds, 3),
        "instances": runtime_rows,
    }
    (output_dir / "run_metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Tempo total: {total_seconds:.1f}s; resultados em {output_dir}", flush=True)
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Pasta nova para todos os resultados (não sobrescreve conteúdo existente).",
    )
    args = parser.parse_args()
    run(args.output_dir.resolve())


if __name__ == "__main__":
    main()
