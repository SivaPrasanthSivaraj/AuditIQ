"""Merge independently reviewed TEST labels into the private master.

This command intentionally emits counts only. It is a custodian operation and
must not be part of normal generation, application startup, or prediction.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path

from claimguard.generation.records import MASTER_COLUMNS


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--master", type=Path, default=Path("data/generated/private/expense_claims.csv"))
    parser.add_argument("--labels", type=Path, default=Path("data/generated/private/test_labels.jsonl"))
    args = parser.parse_args()
    labels: dict[str, dict[str, object]] = {}
    with args.labels.open("r", encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            claim_id = record["claim_id"]
            if claim_id in labels:
                raise ValueError("duplicate TEST label ID")
            labels[claim_id] = record
    with args.master.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    test_ids = {row["claim_id"] for row in rows if row["dataset_split"] == "TEST"}
    if set(labels) != test_ids or len(test_ids) != 40:
        raise ValueError("custodian labels must match exactly the 40 sealed TEST IDs")
    for row in rows:
        if row["dataset_split"] != "TEST":
            continue
        label = labels[row["claim_id"]]
        row["expected_decision"] = str(label["expected_decision"])
        row["expected_rule_id"] = str(label["expected_rule_id"])
        row["expected_rule_ids_json"] = json.dumps(label.get("expected_rule_ids", [label["expected_rule_id"]]), separators=(",", ":"))
        row["label_reason"] = str(label["label_reason"])
        row["expected_extraction_json"] = json.dumps(label["expected_extraction"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    temporary = args.master.with_suffix(".csv.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MASTER_COLUMNS, lineterminator="\n")
        writer.writeheader(); writer.writerows(rows)
    os.replace(temporary, args.master)
    print(json.dumps({"merged_test_labels": len(labels)}, sort_keys=True))


if __name__ == "__main__":
    main()

