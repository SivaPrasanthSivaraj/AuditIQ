"""Write the one private master CSV and derived runtime packages."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from claimguard.generation.records import MASTER_COLUMNS


def _runtime_claim(row: dict[str, str]) -> dict[str, object]:
    split = row["dataset_split"].lower()
    return {
        "claim_form": {
            "claim_id": row["claim_id"], "employee_id": row["employee_id"], "grade": row["form_grade"],
            "trip_id": row["trip_id"], "business_purpose": row["form_purpose"],
            "travel_start": row["form_travel_start"], "travel_end": row["form_travel_end"],
            "category": row["form_category"], "claimed_amount": row["claimed_amount"],
            "expense_date": row["form_expense_date"], "submitted_at": row["submitted_at"],
            "payment_method_declared": row["payment_method_declared"],
            "self_declaration": row["self_declaration"] == "true",
            "approval_reference": row["form_approval_ref"] or None,
            "group_participant_ids": json.loads(row["form_group_ids_json"]),
            "supporting_evidence": json.loads(row["submitted_evidence_json"]),
        },
        "bill_text_path": f"data/generated/{split}/bills/{row['claim_id']}.txt",
        "bill_pdf_path": f"data/generated/{split}/bills/{row['claim_id']}.pdf",
    }


def _write_jsonl(path: Path, records: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str) + "\n")


def write_outputs(output_root: Path, history: list[dict[str, str]], evaluation: list[dict[str, str]]) -> None:
    private_dir = output_root / "private"
    private_dir.mkdir(parents=True, exist_ok=True)
    master_path = private_dir / "expense_claims.csv"
    prepared: list[dict[str, str]] = []
    for row in history + evaluation:
        clean = {column: row.get(column, "") for column in MASTER_COLUMNS}
        if row["dataset_split"] == "DEV":
            clean["expected_decision"] = row["_dev_decision"]
            clean["expected_rule_id"] = row["_dev_rule"]
            clean["expected_rule_ids_json"] = json.dumps([row["_dev_rule"]], separators=(",", ":"))
            clean["label_reason"] = f"Reviewed against frozen v1 policy; primary rule {row['_dev_rule']}."
            clean["expected_extraction_json"] = row["_visible_json"]
        prepared.append(clean)
    with master_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MASTER_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(prepared)

    assignments_path = output_root / "split_assignments.csv"
    with assignments_path.open("w", encoding="utf-8", newline="") as handle:
        fields = ["claim_id", "case_group_id", "category", "dataset_split"]
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in evaluation:
            writer.writerow({"claim_id": row["claim_id"], "case_group_id": row["case_group_id"], "category": row["form_category"], "dataset_split": row["dataset_split"]})

    for split in ("DEV", "TEST"):
        selected = [row for row in evaluation if row["dataset_split"] == split]
        _write_jsonl(output_root / split.lower() / "claims.jsonl", [_runtime_claim(row) for row in selected])
        if split == "DEV":
            _write_jsonl(
                output_root / "dev" / "labels.jsonl",
                [
                    {
                        "claim_id": row["claim_id"], "expected_decision": row["_dev_decision"],
                        "expected_rule_id": row["_dev_rule"], "expected_extraction": json.loads(row["_visible_json"]),
                    }
                    for row in selected
                ],
            )

