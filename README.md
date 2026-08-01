# Chord and Pastry DHT Simulator

A Python simulation and experimental comparison of two structured Distributed Hash Table (DHT) protocols: **Chord** and **Pastry**.

The project implements key-based storage and routing, node membership changes, deterministic experiments, concurrent movie-popularity lookups, automated correctness tests, and result visualization.

## Highlights

- Chord routing with successor/predecessor links and finger tables
- Pastry prefix-based routing with routing tables and leaf sets
- `insert`, `lookup`, `update`, and `delete` operations
- Node `join` and `leave` with data preservation
- Routing-hop, execution-time, and maintenance measurements
- Concurrent popularity lookups with `ThreadPoolExecutor`
- Deterministic experiment workloads through fixed random seeds
- Seven automated tests and a 5,000-item join/leave stress test
- Reproducible CSV results and ten generated plots

## Repository structure

```text
.
├── dht/
│   ├── __init__.py
│   ├── chord.py
│   ├── dataset.py
│   ├── hash_utils.py
│   ├── pastry.py
│   └── ring_math.py
├── docs/
│   └── project-report.pdf
├── plots/
│   ├── delete_hops.png
│   ├── delete_time.png
│   ├── insert_hops.png
│   ├── insert_time.png
│   ├── join_hops.png
│   ├── join_time.png
│   ├── leave_hops.png
│   ├── leave_time.png
│   ├── lookup_hops.png
│   └── lookup_time.png
├── tests/
│   └── test_dht.py
├── concurrent_popularity.py
├── plot_results.py
├── requirements.txt
├── results.csv
├── run_experiments.py
└── sanity_pastry_join_leave.py
```

The movie dataset is intentionally excluded from version control and must be added locally before running dataset-based scripts.

## Requirements

- Python 3.10 or newer
- `matplotlib`
- `openpyxl`

Install the dependencies from the project root:

```bash
python -m pip install -r requirements.txt
```

Using a virtual environment is recommended:

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Linux or macOS:

```bash
source .venv/bin/activate
```

## Dataset setup

The experiments use the **Movies Metadata Cleaned Dataset (1900–2025)** from Kaggle:

https://www.kaggle.com/datasets/mustafasayed1181/movies-metadata-cleaned-dataset-19002025

The dataset is not included in this repository because the local XLSX file is approximately 110 MB. Download the dataset, identify its cleaned Excel workbook, rename it if necessary, and place it at:

```text
dht/data_movies_clean.xlsx
```

The scripts expect a worksheet containing a `title` column. Movie titles are used as DHT keys, while the remaining row attributes are stored as values. Follow the attribution and usage terms shown on the dataset page.

## Run the automated tests

```bash
python -m unittest discover -s tests -v
```

Expected summary:

```text
Ran 7 tests

OK
```

The tests cover:

- Chord ring links and responsible-node routing
- Chord and Pastry CRUD operations
- Data preservation after joins and leaves
- Pastry routing termination and consistency in small networks
- Duplicate prevention in Pastry leaf sets

## Run the Pastry stress test

```bash
python sanity_pastry_join_leave.py
```

The default stress test loads 5,000 items, performs 10 joins and 10 leaves, and verifies that all items remain available.

## Reproduce the experiments

Place the dataset at the expected path, then run:

```bash
python run_experiments.py --dataset "dht/data_movies_clean.xlsx" --Ns "64,128,256,512" --M 5000 --ops 2000 --reps 3 --m 16 --b 2 --L 16 --seed 0 --out_csv results.csv
```

The experiment evaluates both protocols at 64, 128, 256, and 512 nodes. It loads 5,000 movie titles and measures build, lookup, insert, delete, update, join, and leave behavior.

The non-time workload and routing metrics are deterministic for the same parameters and seed. Execution times can vary with the machine, operating system, and current system load.

## Generate the plots

```bash
python plot_results.py --csv results.csv --out_dir plots
```

This produces routing-hop and execution-time plots for:

- Lookup
- Insert
- Delete
- Node join
- Node leave

## Run concurrent popularity lookups

Chord:

```bash
python concurrent_popularity.py --protocol chord --dataset "dht/data_movies_clean.xlsx" --N 256 --K 10 --workers 8 --m 16 --seed 0 --limit 50000
```

Pastry:

```bash
python concurrent_popularity.py --protocol pastry --dataset "dht/data_movies_clean.xlsx" --N 256 --K 10 --workers 8 --m 16 --b 2 --L 16 --seed 0 --limit 50000
```

The same seed selects the same movie titles for both protocols, enabling a reproducible routing comparison.

## Results

The final measurements are stored in [`results.csv`](results.csv). The lookup results show the expected gradual increase in routing hops as the overlay grows, with Pastry requiring fewer hops in the tested configurations.

| Nodes | Chord lookup hops | Pastry lookup hops |
|---:|---:|---:|
| 64 | 3.7297 | 1.9397 |
| 128 | 4.2902 | 2.3188 |
| 256 | 4.8637 | 2.7348 |
| 512 | 5.3227 | 3.1180 |

![Lookup routing-hop comparison](plots/lookup_hops.png)

The complete `plots/` directory also includes timing figures. Pastry join and leave times are comparatively high in this simulator because membership changes rebuild routing state centrally and rebalance stored data.

## Simulation scope and limitations

This project is a **single-process simulator**. Peers are Python objects, and a hop represents one logical routing transition between simulated nodes.

For simplicity and correctness, membership changes use centralized reconstruction of routing structures:

- Chord rebuilds ring links and finger tables.
- Pastry rebuilds routing tables and leaf sets and rebalances stored data.

This design makes functional and routing comparisons reproducible, but join/leave execution times should not be interpreted as measurements of a production distributed deployment. The simulator also does not model networking latency, message loss, asynchronous stabilization, replication, or node failures during an operation.

## Documentation

The academic report contains the design decisions, experimental methodology, result discussion, and execution instructions:

- [`docs/project-report.pdf`](docs/project-report.pdf)

## Academic context

Developed for the University of Patras course **Decentralized Data Technologies and Algorithms**.

Contributors:

- Andreas Kerkidis
- Rafael Kyriakou
- Pantelis Petrou
- Rafael Kitromilidis
