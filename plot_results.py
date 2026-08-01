"""Generate comparison plots from the DHT experiment results."""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from typing import Iterable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


OPERATIONS = ("lookup", "insert", "delete", "join", "leave")
OPERATION_LABELS = {
    "lookup": "Lookup",
    "insert": "Insert",
    "delete": "Delete",
    "join": "Node join",
    "leave": "Node leave",
}
REQUIRED_COLUMNS = {"protocol", "N", "op", "avg_hops", "avg_time_ms"}

ExperimentRow = dict[str, str | int | float | None]


def parse_optional_float(value: str | None) -> float | None:
    """Convert a CSV value to float while preserving missing values."""
    if value is None or not value.strip():
        return None
    return float(value)


def load_rows(csv_path: Path) -> list[ExperimentRow]:
    """Load and validate experiment rows from a CSV file."""
    if not csv_path.is_file():
        raise FileNotFoundError(f"Results file not found: {csv_path}")

    rows: list[ExperimentRow] = []
    with csv_path.open(newline="", encoding="utf-8-sig") as csv_file:
        reader = csv.DictReader(csv_file)
        if reader.fieldnames is None:
            raise ValueError(f"Results file has no header: {csv_path}")

        missing_columns = REQUIRED_COLUMNS.difference(reader.fieldnames)
        if missing_columns:
            missing = ", ".join(sorted(missing_columns))
            raise ValueError(f"Results file is missing required columns: {missing}")

        for line_number, row in enumerate(reader, start=2):
            try:
                protocol = row["protocol"].strip()
                operation = row["op"].strip().lower()
                node_count = int(row["N"])
                avg_hops = parse_optional_float(row.get("avg_hops"))
                avg_time_ms = parse_optional_float(row.get("avg_time_ms"))
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Invalid value in {csv_path} on line {line_number}: {exc}"
                ) from exc

            if not protocol:
                raise ValueError(
                    f"Missing protocol in {csv_path} on line {line_number}."
                )
            if node_count <= 0:
                raise ValueError(
                    f"Node count must be positive in {csv_path} on line {line_number}."
                )

            rows.append(
                {
                    "protocol": protocol,
                    "N": node_count,
                    "op": operation,
                    "avg_hops": avg_hops,
                    "avg_time_ms": avg_time_ms,
                }
            )

    if not rows:
        raise ValueError(f"Results file contains no data rows: {csv_path}")

    return rows


def arithmetic_mean(values: Iterable[float]) -> float:
    """Return the arithmetic mean of a non-empty iterable."""
    collected = list(values)
    if not collected:
        raise ValueError("Cannot calculate the mean of an empty collection.")
    return sum(collected) / len(collected)


def plot_metric(
    rows: list[ExperimentRow],
    operation: str,
    metric: str,
    output_path: Path,
    y_label: str,
    title: str,
) -> bool:
    """Plot one metric for all protocols and node counts."""
    grouped_values: dict[tuple[str, int], list[float]] = defaultdict(list)

    for row in rows:
        if row["op"] != operation:
            continue

        value = row[metric]
        if value is None:
            continue

        grouped_values[(str(row["protocol"]), int(row["N"]))].append(float(value))

    if not grouped_values:
        return False

    protocols = sorted({protocol for protocol, _ in grouped_values})
    figure, axes = plt.subplots()

    for protocol in protocols:
        node_counts = sorted(
            node_count
            for candidate_protocol, node_count in grouped_values
            if candidate_protocol == protocol
        )
        averages = [
            arithmetic_mean(grouped_values[(protocol, node_count)])
            for node_count in node_counts
        ]
        axes.plot(node_counts, averages, marker="o", label=protocol.capitalize())

    axes.set_xlabel("Number of nodes (N)")
    axes.set_ylabel(y_label)
    axes.set_title(title)
    axes.grid(True, alpha=0.3)
    axes.legend()
    figure.tight_layout()
    figure.savefig(output_path, dpi=160, bbox_inches="tight")
    plt.close(figure)
    return True


def generate_plots(rows: list[ExperimentRow], output_directory: Path) -> int:
    """Generate hop-count and execution-time plots for supported operations."""
    output_directory.mkdir(parents=True, exist_ok=True)
    generated_count = 0

    for operation in OPERATIONS:
        operation_label = OPERATION_LABELS[operation]
        plot_definitions = (
            (
                "avg_hops",
                output_directory / f"{operation}_hops.png",
                "Average routing hops",
                f"{operation_label}: average routing hops",
            ),
            (
                "avg_time_ms",
                output_directory / f"{operation}_time.png",
                "Average execution time (ms)",
                f"{operation_label}: average execution time",
            ),
        )

        for metric, output_path, y_label, title in plot_definitions:
            if plot_metric(
                rows,
                operation,
                metric,
                output_path,
                y_label,
                title,
            ):
                print(f"Wrote {output_path}")
                generated_count += 1
            else:
                print(f"Skipped {output_path}: no matching data")

    return generated_count


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Generate Chord and Pastry comparison plots from results.csv."
    )
    parser.add_argument(
        "--csv",
        type=Path,
        required=True,
        help="Path to the experiment results CSV file.",
    )
    parser.add_argument(
        "--out_dir",
        type=Path,
        default=Path("plots"),
        help="Directory in which plots will be written (default: plots).",
    )
    return parser.parse_args()


def main() -> None:
    """Run the plotting command-line application."""
    arguments = parse_arguments()

    try:
        rows = load_rows(arguments.csv)
        generated_count = generate_plots(rows, arguments.out_dir)
    except (FileNotFoundError, OSError, ValueError) as exc:
        raise SystemExit(f"Error: {exc}") from exc

    if generated_count == 0:
        raise SystemExit("Error: no plots were generated from the supplied data.")

    print(f"Generated {generated_count} plot(s) in {arguments.out_dir}")


if __name__ == "__main__":
    main()
