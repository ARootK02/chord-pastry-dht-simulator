from __future__ import annotations

import argparse
import csv
import random
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Set, Tuple

from dht.chord import ChordOverlay
from dht.dataset import load_movies_xlsx
from dht.pastry import PastryOverlay


DATA_OPS = ("lookup", "insert", "delete", "update")
EVAL_OPS = ("build", "lookup", "insert", "delete", "update", "join", "leave")


def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def experiment_seed(base_seed: int, network_size: int, repetition: int, stream: int) -> int:
    """Create an independent deterministic seed for one experiment stream."""
    return base_seed + network_size * 100_000 + repetition * 100 + stream


def deterministic_choice(values: Set[str], rng: random.Random) -> str:
    """Select from a set without depending on Python's process-specific set order."""
    ordered_values = sorted(values)
    return ordered_values[rng.randrange(len(ordered_values))]


def sample_items(
    movies: Sequence[Dict],
    sample_size: int,
    rng: random.Random,
) -> List[Tuple[str, dict]]:
    count = min(sample_size, len(movies))
    selected = rng.sample(list(movies), k=count)
    return [(record["title"], record) for record in selected]


def run_data_ops(
    overlay,
    keys: Sequence[str],
    rng: random.Random,
    operation_count: int,
) -> Dict[str, Tuple[float, float]]:
    """Run CRUD operations and return average routing hops and elapsed time."""
    if operation_count < 0:
        raise ValueError("Το πλήθος λειτουργιών δεν μπορεί να είναι αρνητικό.")
    if operation_count > 0 and not keys:
        raise ValueError("Δεν υπάρχουν κλειδιά για την εκτέλεση των λειτουργιών.")

    results: Dict[str, Tuple[float, float]] = {}

    for operation in DATA_OPS:
        existing = set(keys)
        hops_list: List[int] = []
        time_list: List[float] = []

        max_operations = operation_count
        if operation == "delete":
            max_operations = min(operation_count, len(existing))

        for _ in range(max_operations):
            start_node = overlay.random_node()

            if operation == "lookup":
                title = deterministic_choice(existing, rng)
                started_at = time.perf_counter()
                _, hops = start_node.lookup(title)
                elapsed_ms = (time.perf_counter() - started_at) * 1000.0

            elif operation == "insert":
                title = f"new-{rng.randint(1, 10**9)}"
                while title in existing:
                    title = f"new-{rng.randint(1, 10**9)}"

                record = {"title": title, "popularity": rng.random()}
                started_at = time.perf_counter()
                hops = start_node.insert(title, record)
                elapsed_ms = (time.perf_counter() - started_at) * 1000.0
                existing.add(title)

            elif operation == "delete":
                title = deterministic_choice(existing, rng)
                started_at = time.perf_counter()
                hops = start_node.delete(title)
                elapsed_ms = (time.perf_counter() - started_at) * 1000.0
                existing.remove(title)

            else:  # update
                title = deterministic_choice(existing, rng)
                record = {
                    "title": title,
                    "popularity": rng.random(),
                    "updated": True,
                }
                started_at = time.perf_counter()
                hops = start_node.update(title, record)
                elapsed_ms = (time.perf_counter() - started_at) * 1000.0

            hops_list.append(hops)
            time_list.append(elapsed_ms)

        results[operation] = (mean(hops_list), mean(time_list))

    return results


def parse_network_sizes(raw_sizes: str) -> List[int]:
    sizes = [int(value.strip()) for value in raw_sizes.split(",") if value.strip()]
    if not sizes:
        raise ValueError("Πρέπει να δοθεί τουλάχιστον ένα μέγεθος δικτύου.")
    if any(size <= 0 for size in sizes):
        raise ValueError("Τα μεγέθη δικτύου πρέπει να είναι θετικοί ακέραιοι.")
    return sizes


def add_data_results(
    protocol: str,
    network_size: int,
    operation_results: Dict[str, Tuple[float, float]],
    accumulated_hops: Dict[Tuple[str, int, str], List[float]],
    accumulated_times: Dict[Tuple[str, int, str], List[float]],
) -> None:
    for operation, (average_hops, average_time) in operation_results.items():
        accumulated_hops[(protocol, network_size, operation)].append(average_hops)
        accumulated_times[(protocol, network_size, operation)].append(average_time)


def add_membership_result(
    protocol: str,
    network_size: int,
    operation: str,
    metrics: Tuple[int, int, int, float],
    accumulated_hops: Dict[Tuple[str, int, str], List[float]],
    accumulated_times: Dict[Tuple[str, int, str], List[float]],
    accumulated_routing_hops: Dict[Tuple[str, int, str], List[float]],
    accumulated_maintenance: Dict[Tuple[str, int, str], List[float]],
) -> None:
    routing_hops, maintenance_messages, _total_messages, elapsed_ms = metrics
    key = (protocol, network_size, operation)

    accumulated_hops[key].append(float(routing_hops))
    accumulated_routing_hops[key].append(float(routing_hops))
    accumulated_maintenance[key].append(float(maintenance_messages))
    accumulated_times[key].append(float(elapsed_ms))


def write_results(
    output_path: Path,
    network_sizes: Iterable[int],
    accumulated_hops: Dict[Tuple[str, int, str], List[float]],
    accumulated_times: Dict[Tuple[str, int, str], List[float]],
    accumulated_routing_hops: Dict[Tuple[str, int, str], List[float]],
    accumulated_maintenance: Dict[Tuple[str, int, str], List[float]],
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(
            output_file,
            fieldnames=[
                "protocol",
                "N",
                "op",
                "avg_hops",
                "avg_time_ms",
                "avg_routing_hops",
                "avg_maint_msgs",
            ],
        )
        writer.writeheader()

        for protocol in ("chord", "pastry"):
            for network_size in network_sizes:
                for operation in EVAL_OPS:
                    key = (protocol, network_size, operation)
                    writer.writerow(
                        {
                            "protocol": protocol,
                            "N": network_size,
                            "op": operation,
                            "avg_hops": mean(accumulated_hops.get(key, [])),
                            "avg_time_ms": mean(accumulated_times.get(key, [])),
                            "avg_routing_hops": mean(
                                accumulated_routing_hops.get(key, [])
                            ),
                            "avg_maint_msgs": mean(
                                accumulated_maintenance.get(key, [])
                            ),
                        }
                    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Πειραματική σύγκριση των Chord και Pastry DHT overlays."
    )
    parser.add_argument("--dataset", default="dht/data_movies_clean.xlsx")
    parser.add_argument("--Ns", default="64,128,256,512")
    parser.add_argument("--M", type=int, default=5000)
    parser.add_argument("--ops", type=int, default=2000)
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--m", type=int, default=16)
    parser.add_argument("--b", type=int, default=2)
    parser.add_argument("--L", type=int, default=16)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out_csv", default="results.csv")
    args = parser.parse_args()

    if args.M <= 0:
        parser.error("Το M πρέπει να είναι θετικός ακέραιος.")
    if args.ops < 0:
        parser.error("Το ops δεν μπορεί να είναι αρνητικό.")
    if args.reps <= 0:
        parser.error("Το reps πρέπει να είναι θετικός ακέραιος.")
    if args.m <= 0 or args.b <= 0 or args.L <= 0:
        parser.error("Τα m, b και L πρέπει να είναι θετικοί ακέραιοι.")

    try:
        network_sizes = parse_network_sizes(args.Ns)
    except ValueError as error:
        parser.error(str(error))

    movies = load_movies_xlsx(args.dataset, limit=max(args.M, 10_000))
    if not movies:
        parser.error("Το dataset δεν περιέχει έγκυρες εγγραφές ταινιών.")

    accumulated_hops: Dict[Tuple[str, int, str], List[float]] = defaultdict(list)
    accumulated_times: Dict[Tuple[str, int, str], List[float]] = defaultdict(list)
    accumulated_routing_hops: Dict[Tuple[str, int, str], List[float]] = defaultdict(list)
    accumulated_maintenance: Dict[Tuple[str, int, str], List[float]] = defaultdict(list)

    for network_size in network_sizes:
        for repetition in range(args.reps):
            sample_rng = random.Random(
                experiment_seed(args.seed, network_size, repetition, 1)
            )
            operation_seed = experiment_seed(
                args.seed, network_size, repetition, 2
            )
            items = sample_items(movies, args.M, sample_rng)
            keys = [title for title, _ in items]

            chord = ChordOverlay(
                m=args.m,
                seed=experiment_seed(args.seed, network_size, repetition, 10),
            )
            started_at = time.perf_counter()
            chord.build(network_size)
            accumulated_times[("chord", network_size, "build")].append(
                (time.perf_counter() - started_at) * 1000.0
            )
            chord.bulk_load(items)
            add_data_results(
                "chord",
                network_size,
                run_data_ops(
                    chord,
                    keys,
                    random.Random(operation_seed),
                    args.ops,
                ),
                accumulated_hops,
                accumulated_times,
            )

            chord_membership = ChordOverlay(
                m=args.m,
                seed=experiment_seed(args.seed, network_size, repetition, 30),
            )
            chord_membership.build(network_size)
            chord_membership.bulk_load(items)
            add_membership_result(
                "chord",
                network_size,
                "join",
                chord_membership.join_metrics(),
                accumulated_hops,
                accumulated_times,
                accumulated_routing_hops,
                accumulated_maintenance,
            )
            add_membership_result(
                "chord",
                network_size,
                "leave",
                chord_membership.leave_metrics(),
                accumulated_hops,
                accumulated_times,
                accumulated_routing_hops,
                accumulated_maintenance,
            )

            pastry = PastryOverlay(
                m=args.m,
                b=args.b,
                L=args.L,
                seed=experiment_seed(args.seed, network_size, repetition, 20),
            )
            started_at = time.perf_counter()
            pastry.build(network_size)
            accumulated_times[("pastry", network_size, "build")].append(
                (time.perf_counter() - started_at) * 1000.0
            )
            pastry.bulk_load(items)
            add_data_results(
                "pastry",
                network_size,
                run_data_ops(
                    pastry,
                    keys,
                    random.Random(operation_seed),
                    args.ops,
                ),
                accumulated_hops,
                accumulated_times,
            )

            pastry_membership = PastryOverlay(
                m=args.m,
                b=args.b,
                L=args.L,
                seed=experiment_seed(args.seed, network_size, repetition, 40),
            )
            pastry_membership.build(network_size)
            pastry_membership.bulk_load(items)
            add_membership_result(
                "pastry",
                network_size,
                "join",
                pastry_membership.join_metrics(),
                accumulated_hops,
                accumulated_times,
                accumulated_routing_hops,
                accumulated_maintenance,
            )
            add_membership_result(
                "pastry",
                network_size,
                "leave",
                pastry_membership.leave_metrics(),
                accumulated_hops,
                accumulated_times,
                accumulated_routing_hops,
                accumulated_maintenance,
            )

    output_path = Path(args.out_csv)
    write_results(
        output_path,
        network_sizes,
        accumulated_hops,
        accumulated_times,
        accumulated_routing_hops,
        accumulated_maintenance,
    )
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
