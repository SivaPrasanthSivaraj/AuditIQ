"""Generate the single master CSV and derived unlabelled packages."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from claimguard.generation.company import generate_employees, generate_trips, generate_vendors
from claimguard.generation.export import write_outputs
from claimguard.generation.history import generate_history
from claimguard.generation.rng import ROOT_SEED
from claimguard.generation.scenarios import generate_evaluation
from claimguard.generation.split import assign_split


def generate(project_root: Path, output_root: Path, seed: int, history_count: int, dev_count: int, test_count: int) -> dict[str, int]:
    if (history_count, dev_count, test_count) != (50_000, 110, 40):
        raise ValueError("Phase 1 frozen counts are HISTORY=50000, DEV=110, TEST=40")
    master_path = output_root / "private" / "expense_claims.csv"
    if master_path.exists():
        raise FileExistsError(f"refusing to overwrite existing master CSV: {master_path}")
    employees = generate_employees(seed)
    vendors = generate_vendors(seed)
    trips = generate_trips(seed, employees)
    history = generate_history(seed, employees, trips, vendors, history_count)
    evaluation = generate_evaluation(seed, employees, trips, vendors, history)
    assign_split(evaluation, seed)
    actual_dev = sum(row["dataset_split"] == "DEV" for row in evaluation)
    actual_test = sum(row["dataset_split"] == "TEST" for row in evaluation)
    if (actual_dev, actual_test) != (dev_count, test_count):
        raise AssertionError(f"split mismatch: DEV={actual_dev}, TEST={actual_test}")
    write_outputs(output_root, history, evaluation)
    counts = {
        "employees": len(employees), "vendors": len(vendors), "trips": len(trips),
        "history": len(history), "dev": actual_dev, "test": actual_test,
        "master_rows": len(history) + len(evaluation),
    }
    (output_root / "generation_summary.json").write_text(
        json.dumps({"seed": seed, "counts": counts}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8", newline="\n",
    )
    return counts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=ROOT_SEED)
    parser.add_argument("--history-count", type=int, default=50_000)
    parser.add_argument("--dev-count", type=int, default=110)
    parser.add_argument("--test-count", type=int, default=40)
    parser.add_argument("--output", type=Path, default=Path("data/generated"))
    args = parser.parse_args()
    counts = generate(Path.cwd(), args.output, args.seed, args.history_count, args.dev_count, args.test_count)
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()

