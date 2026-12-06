"""Run matched Tabu Search and GA ablations on the complete Zalando backlog.

The public benchmark repository supplies the DGA/RDGA reference baseline and
the route model. This runner sets its minimum item target to the full demand so
that every order is assigned exactly once.
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
import time
from pathlib import Path

from classical_obp import ClassicalOBP, affinity_score, genetic_search, tabu_search


FIELDS = [
    "dataset",
    "instance",
    "method",
    "seed",
    "feasible",
    "orders",
    "picked_items",
    "batches",
    "picklists",
    "total_distance",
    "improvement_vs_DGA_pct",
    "runtime_s",
    "evaluations",
    "iterations",
    "network_density",
    "mean_degree",
    "isolate_fraction",
    "pagerank_cv",
    "within_batch_affinity",
]


def _reference_baseline(
    instance_path: Path,
    repo_path: Path,
    local: ClassicalOBP,
    seed: int,
    randomized: bool,
):
    sys.path.insert(0, str(repo_path))
    from batching_problem.definitions import Instance
    from distance_greedy_algorithm.solver import greedy_solver

    reference = Instance()
    reference.read(str(instance_path))
    reference.parameters.min_number_requested_items = sum(
        len(order.positions) for order in reference.orders
    )
    random.seed(seed)
    start = time.perf_counter()
    reference.batches = greedy_solver(
        reference, choose_random_order=randomized
    )
    runtime = time.perf_counter() - start
    reference.evaluate(runtime)
    if not reference.stats["feasible"]:
        raise AssertionError(f"official baseline infeasible for {instance_path.name}")
    sequence = [
        local.order_ids[order.id]
        for batch in reference.batches
        for order in batch.orders
    ]
    return reference, sequence, runtime


def _row(
    local: ClassicalOBP,
    affinity,
    dataset: str,
    name: str,
    method: str,
    seed: int,
    solution,
    reference_distance: float,
    runtime: float,
    evaluations: int,
    iterations: int,
    within_batch_affinity: float | None,
) -> dict:
    return {
        "dataset": dataset,
        "instance": name,
        "method": method,
        "seed": seed,
        "feasible": solution.feasible,
        "orders": sum(len(batch.orders) for batch in solution.batches),
        "picked_items": solution.picked_items,
        "batches": len(solution.batches),
        "picklists": sum(len(batch.picklists) for batch in solution.batches),
        "total_distance": round(solution.total_distance, 4),
        "improvement_vs_DGA_pct": round(
            100 * (reference_distance - solution.total_distance) / reference_distance,
            4,
        ),
        "runtime_s": round(runtime, 4),
        "evaluations": evaluations,
        "iterations": iterations,
        "network_density": round(affinity.density, 8),
        "mean_degree": round(affinity.mean_degree, 4),
        "isolate_fraction": round(affinity.isolate_fraction, 6),
        "pagerank_cv": round(affinity.pagerank_cv, 6),
        "within_batch_affinity": (
            round(within_batch_affinity, 6)
            if within_batch_affinity is not None
            else ""
        ),
    }


def run_instance(
    instance_path: Path,
    repo_path: Path,
    dataset: str,
    seeds: int,
) -> list[dict]:
    local = ClassicalOBP(instance_path)
    affinity = local.affinity_graph()
    dga, initial_sequence, dga_time = _reference_baseline(
        instance_path, repo_path, local, 0, randomized=False
    )
    dga_distance = float(dga.stats["objective_value"])
    dga_solution = local.decode(initial_sequence)
    if not dga_solution.feasible:
        raise AssertionError(f"local decoder rejects the DGA order for {instance_path}")
    if abs(dga_solution.total_distance - dga_distance) > 1e-9:
        raise AssertionError(
            f"local DGA route cost mismatch for {instance_path}: "
            f"{dga_solution.total_distance} != {dga_distance}"
        )
    rows = [
        _row(
            local,
            affinity,
            dataset,
            instance_path.name,
            "DGA-full",
            0,
            dga_solution,
            dga_distance,
            dga_time,
            1,
            0,
            affinity_score(dga_solution, affinity),
        )
    ]

    for seed in range(seeds):
        rdga, _, rdga_time = _reference_baseline(
            instance_path, repo_path, local, seed, randomized=True
        )
        rdga_distance = float(rdga.stats["objective_value"])
        rdga_order_ids = [
            order.id for batch in rdga.batches for order in batch.orders
        ]
        rdga_sequence = [local.order_ids[order_id] for order_id in rdga_order_ids]
        rdga_solution = local.decode(rdga_sequence)
        if not rdga_solution.feasible:
            raise AssertionError(f"local decoder rejects the RDGA order for {instance_path}")
        if abs(rdga_solution.total_distance - rdga_distance) > 1e-9:
            raise AssertionError(
                f"local RDGA route cost mismatch for {instance_path}: "
                f"{rdga_solution.total_distance} != {rdga_distance}"
            )
        rows.append(
            _row(
                local,
                affinity,
                dataset,
                instance_path.name,
                "RDGA-full",
                seed,
                rdga_solution,
                dga_distance,
                rdga_time,
                1,
                0,
                affinity_score(rdga_solution, affinity),
            )
        )

        for method, guided in (("TS", False), ("TS-network", True)):
            result = tabu_search(
                local,
                initial_sequence,
                affinity=affinity if guided else None,
                seed=seed,
            )
            rows.append(
                _row(
                    local,
                    affinity,
                    dataset,
                    instance_path.name,
                    method,
                    seed,
                    result.solution,
                    dga_distance,
                    result.runtime_s,
                    result.evaluations,
                    result.iterations,
                    affinity_score(result.solution, affinity),
                )
            )
        for method, guided in (("GA", False), ("GA-network", True)):
            result = genetic_search(
                local,
                initial_sequence,
                affinity=affinity if guided else None,
                seed=seed,
            )
            rows.append(
                _row(
                    local,
                    affinity,
                    dataset,
                    instance_path.name,
                    method,
                    seed,
                    result.solution,
                    dga_distance,
                    result.runtime_s,
                    result.evaluations,
                    result.iterations,
                    affinity_score(result.solution, affinity),
                )
            )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("instances", type=Path)
    parser.add_argument("benchmark_repo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--prefix", action="append")
    parser.add_argument("--seeds", type=int, default=3)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")

    instance_paths = sorted(
        path
        for path in args.instances.iterdir()
        if path.is_dir()
        and any(
            path.name.startswith(prefix)
            for prefix in (args.prefix or ["small"])
        )
    )
    if not instance_paths:
        parser.error("no instances matched --prefix")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS)
        writer.writeheader()
        for path in instance_paths:
            dataset = path.name.split("-", 1)[0]
            rows = run_instance(path, args.benchmark_repo, dataset, args.seeds)
            writer.writerows(rows)
            output.flush()
            print(path.name, len(rows), flush=True)


if __name__ == "__main__":
    main()
