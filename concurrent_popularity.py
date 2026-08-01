"""Run concurrent movie-popularity lookups on a Chord or Pastry overlay."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
from typing import Callable, List, Optional, Sequence, Tuple

from dht.chord import ChordOverlay
from dht.dataset import load_movies_xlsx
from dht.pastry import PastryOverlay


LookupResult = Tuple[Optional[dict], int]
LookupFunction = Callable[[int, str], LookupResult]


def concurrent_popularity(
    lookup_fn: LookupFunction,
    titles: Sequence[str],
    workers: int,
) -> Tuple[List[int], List[object]]:
    """Look up titles concurrently while preserving their original order."""
    if workers <= 0:
        raise ValueError("workers must be a positive integer.")

    def task(index_and_title: Tuple[int, str]) -> Tuple[int, object]:
        index, title = index_and_title
        record, hops = lookup_fn(index, title)
        popularity = record.get("popularity") if record else None
        return int(hops), popularity

    indexed_titles = list(enumerate(titles))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        results = list(executor.map(task, indexed_titles))

    hops = [result[0] for result in results]
    popularities = [result[1] for result in results]
    return hops, popularities


def parse_titles(raw_titles: Optional[str]) -> List[str]:
    """Parse a pipe-separated title list supplied on the command line."""
    if raw_titles is None:
        return []
    return [title.strip() for title in raw_titles.split("|") if title.strip()]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Load movie records into a simulated DHT and perform concurrent "
            "popularity lookups."
        )
    )
    parser.add_argument(
        "--protocol",
        choices=("chord", "pastry"),
        default="chord",
        help="DHT protocol to simulate (default: chord).",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path("dht/data_movies_clean.xlsx"),
        help="Path to the XLSX movie dataset.",
    )
    parser.add_argument("--N", type=int, default=256, help="Number of DHT nodes.")
    parser.add_argument(
        "--K",
        type=int,
        default=10,
        help="Number of random titles to query when --titles is omitted.",
    )
    parser.add_argument(
        "--titles",
        default=None,
        help='Optional pipe-separated titles, for example "Dune|Arrival".',
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=8,
        help="Maximum number of lookup threads.",
    )
    parser.add_argument("--m", type=int, default=16, help="Identifier bits.")
    parser.add_argument(
        "--b",
        type=int,
        default=2,
        help="Pastry routing digit size in bits.",
    )
    parser.add_argument(
        "--L",
        type=int,
        default=16,
        help="Pastry leaf-set capacity.",
    )
    parser.add_argument("--seed", type=int, default=0, help="Random seed.")
    parser.add_argument(
        "--limit",
        type=int,
        default=50_000,
        help="Maximum number of dataset rows to load.",
    )
    return parser


def validate_args(args: argparse.Namespace) -> None:
    if not args.dataset.is_file():
        raise FileNotFoundError(
            f"Dataset not found: {args.dataset}. "
            "Download it and place it at the documented path, or use --dataset."
        )
    if args.N <= 0:
        raise ValueError("N must be a positive integer.")
    if args.K <= 0:
        raise ValueError("K must be a positive integer.")
    if args.workers <= 0:
        raise ValueError("workers must be a positive integer.")
    if args.limit <= 0:
        raise ValueError("limit must be a positive integer.")


def choose_titles(
    available_titles: Sequence[str],
    requested_titles: Sequence[str],
    count: int,
    rng: random.Random,
) -> List[str]:
    """Use explicit titles or choose a reproducible random sample."""
    if requested_titles:
        return list(requested_titles)
    if len(available_titles) < count:
        raise ValueError(
            f"The dataset contains only {len(available_titles)} usable titles, "
            f"so K={count} cannot be sampled."
        )
    return rng.sample(list(available_titles), k=count)


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    try:
        validate_args(args)
        rng = random.Random(args.seed)
        movies = load_movies_xlsx(str(args.dataset), limit=args.limit)
        if not movies:
            raise ValueError("The dataset contains no usable movie records.")

        titles_in_data = [record["title"] for record in movies]
        chosen_titles = choose_titles(
            titles_in_data,
            parse_titles(args.titles),
            args.K,
            rng,
        )
        items = [(record["title"], record) for record in movies]

        if args.protocol == "chord":
            overlay = ChordOverlay(m=args.m, seed=args.seed)
        else:
            overlay = PastryOverlay(
                m=args.m,
                b=args.b,
                L=args.L,
                seed=args.seed,
            )

        overlay.build(args.N)
        overlay.bulk_load(items)

        # Select start nodes before spawning threads so RNG use remains deterministic.
        start_nodes = [overlay.random_node() for _ in chosen_titles]

        def lookup_from_start(index: int, title: str) -> LookupResult:
            return start_nodes[index].lookup(title)

        hops, popularities = concurrent_popularity(
            lookup_from_start,
            chosen_titles,
            args.workers,
        )

        missing_titles = [
            title
            for title, popularity in zip(chosen_titles, popularities)
            if popularity is None
        ]

        print(f"protocol: {args.protocol}")
        print(f"nodes: {args.N}")
        print(f"titles: {chosen_titles}")
        print(f"popularities: {popularities}")
        print(f"hops: {hops}")
        print(f"average hops: {sum(hops) / len(hops):.3f}")
        if missing_titles:
            print(f"titles without a popularity value: {missing_titles}")

    except (FileNotFoundError, OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
