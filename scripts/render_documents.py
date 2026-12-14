"""Render evaluation TXT/PDF documents from the master CSV."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from claimguard.generation.documents import render_rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--master", type=Path, default=Path("data/generated/private/expense_claims.csv"))
    parser.add_argument("--output", type=Path, default=Path("data/generated"))
    args = parser.parse_args()
    with args.master.open("r", encoding="utf-8", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row["dataset_split"] in {"DEV", "TEST"}]
    render_rows(rows, Path.cwd(), args.output)
    print(json.dumps({"rendered_claims": len(rows), "text_files": len(rows), "pdf_files": len(rows)}, sort_keys=True))


if __name__ == "__main__":
    main()

