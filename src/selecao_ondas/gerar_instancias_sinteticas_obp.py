"""Generate controlled OBP instances with sparse, dense, or hub-like order graphs."""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path


def _article(article_id: str) -> dict:
    return {"id": article_id, "volume": 10}


def _orders(profile: str, rng: random.Random, n_orders: int) -> list[dict]:
    orders = []
    if profile == "sparse":
        for order_index in range(n_orders):
            orders.append({
                "id": f"order-{order_index}",
                "positions": [
                    f"unique-{order_index}-{position}" for position in range(4)
                ],
            })
    elif profile == "dense":
        core = [f"core-{index}" for index in range(12)]
        for order_index in range(n_orders):
            orders.append({
                "id": f"order-{order_index}",
                "positions": rng.sample(core, 4),
            })
    elif profile == "hub":
        if n_orders % 5:
            raise ValueError("hub profile requires an order count divisible by five")
        leaves_per_hub = n_orders // 5 - 1
        for hub in range(5):
            links = [f"link-{hub}-{leaf}" for leaf in range(leaves_per_hub)]
            orders.append({"id": f"order-{hub}", "positions": links})
            for leaf, link in enumerate(links):
                order_index = 5 + hub * leaves_per_hub + leaf
                orders.append({
                    "id": f"order-{order_index}",
                    "positions": [
                        link,
                        f"private-{order_index}-0",
                        f"private-{order_index}-1",
                        f"private-{order_index}-2",
                    ],
                })
        orders.sort(key=lambda row: int(row["id"].split("-")[1]))
    else:
        raise ValueError(f"unknown synthetic profile: {profile}")
    return orders


def generate_instance(
    output: Path, profile: str, seed: int, n_orders: int = 100
) -> None:
    rng = random.Random(seed)
    orders = _orders(profile, rng, n_orders)
    articles = sorted({
        article
        for order in orders
        for article in order["positions"]
    })
    warehouse_items = []
    for order in orders:
        for position, article in enumerate(order["positions"]):
            warehouse_items.append({
                "id": f"stock-{len(warehouse_items)}",
                "article": article,
                "zone": f"zone-{rng.randrange(4)}",
                "aisle": rng.choice([*range(-5, 0), *range(1, 6)]),
                "row": rng.choice([*range(-50, 0), *range(1, 51)]),
            })

    output.mkdir(parents=True, exist_ok=True)
    payloads = {
        "articles.json": [_article(article) for article in articles],
        "orders.json": orders,
        "warehouse_items.json": warehouse_items,
        "parameters.json": {
            "min_number_requested_items": sum(
                len(order["positions"]) for order in orders
            ),
            "max_orders_per_batch": 10,
            "max_container_volume": 100,
            "first_row": -50,
            "last_row": 50,
            "first_aisle": -5,
            "last_aisle": 5,
        },
    }
    for name, payload in payloads.items():
        (output / name).write_text(json.dumps(payload, separators=(",", ":")))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--replicates", type=int, default=5)
    parser.add_argument("--orders", type=int, default=100)
    args = parser.parse_args()
    if args.replicates < 1 or args.orders < 10:
        parser.error("--replicates must be positive and --orders at least 10")
    for profile in ("sparse", "dense", "hub"):
        for replicate in range(args.replicates):
            generate_instance(
                args.output / f"{profile}-{replicate:02d}",
                profile,
                replicate,
                args.orders,
            )
    print(f"generated {3 * args.replicates} controlled instances in {args.output}")


if __name__ == "__main__":
    main()
