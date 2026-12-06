"""Full-backlog batching with the Zalando benchmark's public route-cost model.

Benchmark reference: https://github.com/zalandoresearch/batching-benchmarks
"""
from __future__ import annotations

import json
import math
import random
import time
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path


@dataclass(frozen=True)
class WarehouseItem:
    id: str
    article: str
    zone: str
    aisle: int
    row: int
    volume: float


@dataclass(frozen=True)
class Order:
    id: str
    positions: tuple[str, ...]


@dataclass
class Batch:
    orders: list[int]
    picklists: list[list[WarehouseItem]]


@dataclass
class Solution:
    order_sequence: list[int]
    batches: list[Batch]
    total_distance: float
    picked_items: int
    feasible: bool


@dataclass
class SearchResult:
    solution: Solution
    evaluations: int
    iterations: int
    runtime_s: float


class ClassicalOBP:
    """Decoder/evaluator for complete assignment under the benchmark constraints."""

    def __init__(self, path: str | Path):
        path = Path(path)
        with (path / "parameters.json").open() as f:
            self.parameters = json.load(f)
        with (path / "orders.json").open() as f:
            raw_orders = json.load(f)
        with (path / "articles.json").open() as f:
            raw_articles = json.load(f)
        with (path / "warehouse_items.json").open() as f:
            raw_items = json.load(f)

        self.orders = [
            Order(row["id"], tuple(row["positions"])) for row in raw_orders
        ]
        self.order_ids = {order.id: i for i, order in enumerate(self.orders)}
        if len(self.order_ids) != len(self.orders):
            raise ValueError("order identifiers must be unique")
        article_volumes = {row["id"]: float(row["volume"]) for row in raw_articles}
        self.items = [
            WarehouseItem(
                row["id"],
                row["article"],
                row["zone"],
                int(row["aisle"]),
                int(row["row"]),
                article_volumes[row["article"]],
            )
            for row in raw_items
        ]
        self.items_by_article: dict[str, list[WarehouseItem]] = defaultdict(list)
        for item in self.items:
            self.items_by_article[item.article].append(item)
        for stock in self.items_by_article.values():
            stock.sort(key=lambda item: (item.zone, item.aisle, item.row, item.id))
        self.zones = sorted({item.zone for item in self.items})

        self.max_orders = int(self.parameters["max_orders_per_batch"])
        self.max_volume = float(self.parameters["max_container_volume"])
        self.min_items = int(self.parameters["min_number_requested_items"])
        self.total_demand = sum(len(order.positions) for order in self.orders)
        if not self.orders or self.max_orders < 1 or self.max_volume <= 0:
            raise ValueError("invalid instance dimensions or batching limits")
        requested_by_article: dict[str, int] = defaultdict(int)
        for order in self.orders:
            for article in order.positions:
                requested_by_article[article] += 1
        if any(
            requested > len(self.items_by_article.get(article, []))
            for article, requested in requested_by_article.items()
        ):
            raise ValueError("warehouse stock cannot cover the complete order backlog")

    def distance(self, first: WarehouseItem | None, second: WarehouseItem) -> float:
        if first is None:
            row, aisle, zone = 0, 0, second.zone
        else:
            row, aisle, zone = first.row, first.aisle, first.zone
            if zone != second.zone:
                return math.inf

        if aisle == second.aisle and first is not None:
            return abs(row - second.row)

        row_distance = abs(row) + abs(second.row)
        first_row = int(self.parameters["first_row"])
        last_row = int(self.parameters["last_row"])
        if min(row, second.row) < 0 < max(row, second.row):
            pass
        elif min(row, second.row) < 0:
            row_distance = min(row_distance, 2 * abs(first_row) - row_distance)
        else:
            row_distance = min(row_distance, 2 * last_row - row_distance)
        return row_distance + abs(aisle - second.aisle)

    def _allocate_order(
        self,
        order: Order,
        stock: dict[str, list[WarehouseItem]],
        selected_by_zone: dict[str, list[WarehouseItem]],
    ) -> list[WarehouseItem] | None:
        selected: list[WarehouseItem] = []
        for article in order.positions:
            available = stock.get(article, [])
            if not available:
                return None

            def cost(item: WarehouseItem) -> tuple[float, str]:
                neighbors = selected_by_zone[item.zone]
                return (
                    min(self.distance(previous, item) for previous in neighbors),
                    item.id,
                )

            item = min(available, key=cost)
            available.remove(item)
            selected.append(item)
            selected_by_zone[item.zone].append(item)
        return selected

    def _pack_picklists(self, items: list[WarehouseItem]) -> list[list[WarehouseItem]]:
        by_zone: dict[str, list[WarehouseItem]] = defaultdict(list)
        for item in items:
            by_zone[item.zone].append(item)

        picklists: list[list[WarehouseItem]] = []
        for zone in sorted(by_zone):
            current: list[WarehouseItem] = []
            volume = 0.0
            for item in sorted(by_zone[zone], key=lambda value: (value.aisle, value.row)):
                if current and volume + item.volume > self.max_volume:
                    picklists.append(current)
                    current, volume = [], 0.0
                current.append(item)
                volume += item.volume
            if current:
                picklists.append(current)
        return picklists

    def _route_cost(self, picklist: list[WarehouseItem]) -> float:
        if not picklist:
            return 0.0
        return (
            self.distance(None, picklist[0])
            + self.distance(picklist[-1], _conveyor(picklist[-1].zone))
            + sum(
                self.distance(picklist[i], picklist[i + 1])
                for i in range(len(picklist) - 1)
            )
        )

    def decode(self, order_sequence: list[int]) -> Solution:
        if len(order_sequence) != len(self.orders) or set(order_sequence) != set(
            range(len(self.orders))
        ):
            raise ValueError("order sequence must be a permutation of all orders")

        stock = {article: list(items) for article, items in self.items_by_article.items()}
        batches: list[Batch] = []
        selected_orders: list[int] = []
        selected_items: list[WarehouseItem] = []
        selected_by_zone: dict[str, list[WarehouseItem]] = defaultdict(list)
        for zone in self.zones:
            selected_by_zone[zone].append(_conveyor(zone))
        picked_count = 0

        def finish_batch() -> None:
            nonlocal selected_orders, selected_items, selected_by_zone
            if selected_orders:
                batches.append(
                    Batch(
                        selected_orders,
                        self._pack_picklists(selected_items),
                    )
                )
            selected_orders = []
            selected_items = []
            selected_by_zone = defaultdict(list)

        for order_index in order_sequence:
            if len(selected_orders) == self.max_orders:
                finish_batch()
                for zone in self.zones:
                    selected_by_zone[zone].append(_conveyor(zone))
            allocated = self._allocate_order(
                self.orders[order_index], stock, selected_by_zone
            )
            if allocated is None:
                return Solution(order_sequence, batches, math.inf, picked_count, False)
            selected_orders.append(order_index)
            selected_items.extend(allocated)
            picked_count += len(allocated)
        finish_batch()

        distance = sum(
            self._route_cost(picklist)
            for batch in batches
            for picklist in batch.picklists
        )
        feasible = self._check_feasible(batches, picked_count)
        return Solution(order_sequence, batches, distance, picked_count, feasible)

    def _check_feasible(self, batches: list[Batch], picked_count: int) -> bool:
        if picked_count < self.min_items or picked_count != self.total_demand:
            return False
        assigned_orders = [order for batch in batches for order in batch.orders]
        if sorted(assigned_orders) != list(range(len(self.orders))):
            return False
        if any(len(batch.orders) > self.max_orders for batch in batches):
            return False
        assigned_items = [
            item for batch in batches for picklist in batch.picklists for item in picklist
        ]
        if len(assigned_items) != self.total_demand:
            return False
        if len({item.id for item in assigned_items}) != len(assigned_items):
            return False
        if any(
            sum(item.volume for item in picklist) > self.max_volume
            or len({item.zone for item in picklist}) > 1
            for batch in batches
            for picklist in batch.picklists
        ):
            return False
        expected = sorted(
            article
            for order in self.orders
            for article in order.positions
        )
        actual = sorted(item.article for item in assigned_items)
        return expected == actual

    def affinity_graph(self) -> "OrderAffinity":
        orders_by_article: dict[str, list[int]] = defaultdict(list)
        for order_index, order in enumerate(self.orders):
            for article in set(order.positions):
                orders_by_article[article].append(order_index)

        edge_weights: dict[tuple[int, int], float] = defaultdict(float)
        for adjacent_orders in orders_by_article.values():
            frequency = len(adjacent_orders)
            if frequency < 2:
                continue
            weight = 1.0 / math.log1p(frequency)
            for first, second in combinations(adjacent_orders, 2):
                edge_weights[(first, second)] += weight
        adjacency: list[list[tuple[int, float]]] = [
            [] for _ in self.orders
        ]
        for (first, second), weight in edge_weights.items():
            adjacency[first].append((second, weight))
            adjacency[second].append((first, weight))
        for neighbors in adjacency:
            neighbors.sort(key=lambda pair: (-pair[1], pair[0]))

        pagerank = _pagerank(adjacency)
        node_count = len(self.orders)
        edge_count = len(edge_weights)
        degrees = [len(neighbors) for neighbors in adjacency]
        mean = sum(pagerank) / node_count
        variance = sum((value - mean) ** 2 for value in pagerank) / node_count
        return OrderAffinity(
            adjacency=adjacency,
            pagerank=pagerank,
            density=(2 * edge_count / (node_count * (node_count - 1)))
            if node_count > 1 else 0.0,
            mean_degree=sum(degrees) / node_count,
            isolate_fraction=sum(degree == 0 for degree in degrees) / node_count,
            pagerank_cv=math.sqrt(variance) / mean if mean else 0.0,
        )


def _conveyor(zone: str) -> WarehouseItem:
    return WarehouseItem("conveyor", "", zone, 0, 0, 0.0)


def _pagerank(adjacency: list[list[tuple[int, float]]]) -> list[float]:
    node_count = len(adjacency)
    if node_count == 0:
        return []
    scores = [1 / node_count] * node_count
    damping = 0.85
    for _ in range(100):
        dangling = sum(
            scores[node] for node, neighbors in enumerate(adjacency) if not neighbors
        ) / node_count
        updated = [
            (1 - damping) / node_count + damping * dangling
            for _ in range(node_count)
        ]
        for node, neighbors in enumerate(adjacency):
            total_weight = sum(weight for _, weight in neighbors)
            if total_weight:
                contribution = damping * scores[node] / total_weight
                for neighbor, weight in neighbors:
                    updated[neighbor] += contribution * weight
        if max(abs(a - b) for a, b in zip(scores, updated)) < 1e-12:
            scores = updated
            break
        scores = updated
    return scores


@dataclass
class OrderAffinity:
    adjacency: list[list[tuple[int, float]]]
    pagerank: list[float]
    density: float
    mean_degree: float
    isolate_fraction: float
    pagerank_cv: float

    def network_neighbor(
        self, order_index: int, excluded_batch: set[int], rng: random.Random
    ) -> int | None:
        candidates = [
            (index, weight)
            for index, weight in self.adjacency[order_index][:30]
            if index not in excluded_batch
        ]
        if not candidates:
            return None
        total = sum(weight for _, weight in candidates)
        pick = rng.random() * total
        for index, weight in candidates:
            pick -= weight
            if pick <= 0:
                return index
        return candidates[-1][0]


def _swap_positions(
    sequence: list[int],
    rng: random.Random,
    max_orders: int,
    affinity: OrderAffinity | None,
) -> tuple[list[int], tuple[int, int]]:
    length = len(sequence)
    first = rng.randrange(length)
    first_batch_start = (first // max_orders) * max_orders
    first_batch_end = min(first_batch_start + max_orders, length)

    second: int | None = None
    if affinity is not None:
        batch_orders = set(sequence[first_batch_start:first_batch_end])
        neighbor = affinity.network_neighbor(sequence[first], batch_orders, rng)
        if neighbor is not None:
            second = sequence.index(neighbor)
    if second is None:
        choices = [index for index in range(length) if index != first]
        second = rng.choice(choices)

    if first == second:
        return sequence[:], (sequence[first], sequence[second])
    neighbor = sequence[second]
    result = sequence[:]
    result[first], result[second] = result[second], result[first]
    return result, (sequence[first], neighbor)


def tabu_search(
    instance: ClassicalOBP,
    initial_sequence: list[int],
    affinity: OrderAffinity | None = None,
    seed: int = 0,
    iterations: int = 15,
    candidates_per_iteration: int = 8,
    tabu_tenure: int = 5,
) -> SearchResult:
    if min(iterations, candidates_per_iteration, tabu_tenure) < 1:
        raise ValueError("search limits must be positive")
    rng = random.Random(seed)
    start = time.perf_counter()
    current = instance.decode(initial_sequence)
    if not current.feasible:
        raise ValueError("initial full-backlog solution is infeasible")
    best = current
    evaluations = 1
    tabu_until: dict[tuple[int, int], int] = {}
    completed = 0

    for iteration in range(iterations):
        neighbors: dict[tuple[int, ...], tuple[Solution, tuple[int, int]]] = {}
        current_sequence = current.order_sequence
        for _ in range(candidates_per_iteration):
            candidate_sequence, move = _swap_positions(
                current_sequence, rng, instance.max_orders, affinity
            )
            key = tuple(candidate_sequence)
            if key not in neighbors and key != tuple(current_sequence):
                neighbors[key] = (instance.decode(candidate_sequence), move)
                evaluations += 1
        admissible = []
        for key, (solution, move) in neighbors.items():
            if not solution.feasible:
                continue
            pair = tuple(sorted(move))
            if tabu_until.get(pair, -1) > iteration and solution.total_distance >= best.total_distance:
                continue
            admissible.append((solution, move))
        if not admissible:
            break
        current, move = min(admissible, key=lambda pair: pair[0].total_distance)
        tabu_until[tuple(sorted(move))] = iteration + tabu_tenure
        if current.total_distance < best.total_distance:
            best = current
        completed += 1

    return SearchResult(
        best, evaluations, completed, time.perf_counter() - start
    )


def _order_crossover(first: list[int], second: list[int], rng: random.Random) -> list[int]:
    length = len(first)
    left, right = sorted(rng.sample(range(length), 2))
    child: list[int | None] = [None] * length
    child[left:right + 1] = first[left:right + 1]
    used = set(first[left:right + 1])
    fill = [gene for gene in second[right + 1:] + second[:right + 1] if gene not in used]
    positions = list(range(right + 1, length)) + list(range(0, left))
    for position, gene in zip(positions, fill):
        child[position] = gene
    return [int(gene) for gene in child]


def genetic_search(
    instance: ClassicalOBP,
    initial_sequence: list[int],
    affinity: OrderAffinity | None = None,
    seed: int = 0,
    population_size: int = 12,
    generations: int = 10,
    tournament_size: int = 3,
) -> SearchResult:
    if population_size < 4 or generations < 1 or tournament_size < 2:
        raise ValueError("invalid genetic algorithm limits")
    rng = random.Random(seed)
    start = time.perf_counter()
    population = [initial_sequence[:]]
    for _ in range(population_size - 1):
        permutation = initial_sequence[:]
        rng.shuffle(permutation)
        population.append(permutation)
    cache: dict[tuple[int, ...], Solution] = {}

    def evaluate(sequence: list[int]) -> Solution:
        key = tuple(sequence)
        if key not in cache:
            cache[key] = instance.decode(sequence)
        return cache[key]

    ranked = sorted(
        ((evaluate(sequence), sequence) for sequence in population),
        key=lambda pair: pair[0].total_distance,
    )
    best = ranked[0][0]
    for _ in range(generations):
        next_population = [sequence[:] for _, sequence in ranked[:2]]
        while len(next_population) < population_size:
            parent_a = min(
                rng.sample(ranked, tournament_size),
                key=lambda pair: pair[0].total_distance,
            )[1]
            parent_b = min(
                rng.sample(ranked, tournament_size),
                key=lambda pair: pair[0].total_distance,
            )[1]
            child = _order_crossover(parent_a, parent_b, rng)
            child, _ = _swap_positions(
                child, rng, instance.max_orders, affinity
            )
            next_population.append(child)
        population = next_population
        ranked = sorted(
            ((evaluate(sequence), sequence) for sequence in population),
            key=lambda pair: pair[0].total_distance,
        )
        if ranked[0][0].total_distance < best.total_distance:
            best = ranked[0][0]

    return SearchResult(
        best, len(cache), generations, time.perf_counter() - start
    )


def affinity_score(solution: Solution, affinity: OrderAffinity) -> float:
    """Fraction of total graph weight whose endpoints share a batch."""
    batch_of = {}
    for batch_index, batch in enumerate(solution.batches):
        for order in batch.orders:
            batch_of[order] = batch_index
    same_batch = total = 0.0
    for source, neighbors in enumerate(affinity.adjacency):
        for target, weight in neighbors:
            if target > source:
                total += weight
                if batch_of.get(source) == batch_of.get(target):
                    same_batch += weight
    return same_batch / total if total else 0.0
