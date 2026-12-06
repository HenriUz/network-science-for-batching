"""Executa a Busca Tabu nas instâncias locais sem BKS confirmado."""
from __future__ import annotations

import argparse
import csv
import time
from pathlib import Path

from heuristicas import Nucleo, busca_tabu
from instancia import avaliar, ler_instancia


FIELDS = [
    "dataset",
    "instancia",
    "metodo",
    "viavel",
    "razao",
    "BKS",
    "gap_pct",
    "corredores",
    "pedidos",
    "unidades",
    "tempo_s",
    "semente",
    "max_iter",
    "tabu_tenure",
    "candidatos",
    "paciencia",
]

PARAMETERS = {
    "semente": 0,
    "max_iter": 20,
    "tabu_tenure": 7,
    "candidatos": 6,
    "paciencia": 8,
}


def run(dataset: Path, output_path: Path) -> None:
    instances = sorted(dataset.glob("instance_*.txt"))
    if not instances:
        raise ValueError(f"nenhuma instância encontrada em {dataset}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS)
        writer.writeheader()
        for path in instances:
            instance = ler_instancia(path)
            started = time.perf_counter()
            solution = busca_tabu(
                Nucleo(instance),
                max_iter=PARAMETERS["max_iter"],
                tabu_tenure=PARAMETERS["tabu_tenure"],
                candidatos=PARAMETERS["candidatos"],
                paciencia=PARAMETERS["paciencia"],
                semente=PARAMETERS["semente"],
            )
            elapsed = time.perf_counter() - started
            feasible = False
            if solution is not None:
                feasible, objective, units = avaliar(
                    instance, solution.pedidos, solution.corredores
                )
                if not feasible or abs(objective - solution.razao) > 1e-9:
                    raise AssertionError(f"solução TS inválida em {path.name}")
            else:
                objective, units = 0.0, 0

            writer.writerow(
                {
                    "dataset": "local",
                    "instancia": path.stem,
                    "metodo": "TS",
                    "viavel": feasible,
                    "razao": round(objective, 4),
                    "BKS": "",
                    "gap_pct": "",
                    "corredores": len(solution.corredores) if solution else 0,
                    "pedidos": len(solution.pedidos) if solution else 0,
                    "unidades": units,
                    "tempo_s": round(elapsed, 4),
                    **PARAMETERS,
                }
            )
            output.flush()
            print(path.name, round(elapsed, 2), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.dataset, args.output)


if __name__ == "__main__":
    main()
