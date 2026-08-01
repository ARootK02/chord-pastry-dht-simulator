from __future__ import annotations

import argparse
import random
from typing import Sequence

from dht.pastry import PastryOverlay


def count_failed_lookups(
    overlay: PastryOverlay,
    titles: Sequence[str],
) -> int:
    """Return the number of titles that cannot be retrieved."""
    failures = 0
    for title in titles:
        record, _ = overlay.random_node().lookup(title)
        if record is None:
            failures += 1
    return failures


def run_stress_test(
    *,
    nodes: int = 64,
    items: int = 5_000,
    joins: int = 10,
    leaves: int = 10,
    seed: int = 1,
) -> None:
    """Verify that Pastry preserves loaded data through membership changes."""
    if nodes <= 0:
        raise ValueError("nodes must be a positive integer.")
    if items <= 0:
        raise ValueError("items must be a positive integer.")
    if joins < 0 or leaves < 0:
        raise ValueError("joins and leaves cannot be negative.")
    if leaves >= nodes + joins:
        raise ValueError("leaves must leave at least one node in the overlay.")

    rng = random.Random(seed)
    overlay = PastryOverlay(m=16, b=2, L=16, seed=seed)
    overlay.build(nodes)

    titles = [f"title-{index}" for index in range(items)]
    for title in titles:
        overlay.random_node().insert(
            title,
            {"title": title, "popularity": rng.random()},
        )

    initial_failures = count_failed_lookups(overlay, titles)
    print(f"Initial failed lookups: {initial_failures}")
    if initial_failures:
        raise RuntimeError(
            f"Pastry lost {initial_failures} items before membership changes."
        )

    for _ in range(joins):
        overlay.join_metrics()

    join_failures = count_failed_lookups(overlay, titles)
    print(f"Failed lookups after {joins} joins: {join_failures}")
    if join_failures:
        raise RuntimeError(f"Pastry lost {join_failures} items after joins.")

    for _ in range(leaves):
        overlay.leave_metrics()

    leave_failures = count_failed_lookups(overlay, titles)
    print(f"Failed lookups after {leaves} leaves: {leave_failures}")
    if leave_failures:
        raise RuntimeError(f"Pastry lost {leave_failures} items after leaves.")

    print(
        "Stress test passed: "
        f"{items} items remained available across {joins} joins and {leaves} leaves."
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Stress-test Pastry data availability across node joins and leaves."
        )
    )
    parser.add_argument("--nodes", type=int, default=64)
    parser.add_argument("--items", type=int, default=5_000)
    parser.add_argument("--joins", type=int, default=10)
    parser.add_argument("--leaves", type=int, default=10)
    parser.add_argument("--seed", type=int, default=1)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    run_stress_test(
        nodes=args.nodes,
        items=args.items,
        joins=args.joins,
        leaves=args.leaves,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
