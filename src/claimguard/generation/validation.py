"""Phase 1 dataset and leakage validations."""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from pypdf import PdfReader

from claimguard.contracts import ClaimForm
from claimguard.generation.records import FORBIDDEN_RUNTIME_FIELDS


EXPECTED_SPLITS = {"HISTORY": 50_000, "DEV": 110, "TEST": 40}
EXPECTED_HISTORY_CATEGORIES = {"FOOD": 22_500, "CAB": 12_500, "HOTEL": 10_000, "TRAIN": 5_000}
EXPECTED_EVAL_CATEGORIES = {"FOOD": 48, "CAB": 37, "HOTEL": 38, "TRAIN": 27}


def _iter_keys(value: object):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from _iter_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from _iter_keys(child)


def _validate_stability(rows: list[dict[str, str]], id_field: str, stable_fields: list[str]) -> None:
    seen: dict[str, tuple[str, ...]] = {}
    for row in rows:
        identifier = row[id_field]
        current = tuple(row[field] for field in stable_fields)
        previous = seen.setdefault(identifier, current)
        if previous != current:
            raise AssertionError(f"unstable {id_field} record: {identifier}")


def validate_dataset(project_root: Path, output_root: Path) -> dict[str, object]:
    master = output_root / "private" / "expense_claims.csv"
    with master.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 50_150:
        raise AssertionError(f"master row count is {len(rows)}, expected 50150")
    if len({row["claim_id"] for row in rows}) != len(rows):
        raise AssertionError("claim IDs are not unique")
    split_counts = Counter(row["dataset_split"] for row in rows)
    if dict(split_counts) != EXPECTED_SPLITS:
        raise AssertionError(f"split counts mismatch: {split_counts}")
    history = [row for row in rows if row["dataset_split"] == "HISTORY"]
    evaluation = [row for row in rows if row["dataset_split"] in {"DEV", "TEST"}]
    history_categories = Counter(row["form_category"] for row in history)
    eval_categories = Counter(row["form_category"] for row in evaluation)
    if dict(history_categories) != EXPECTED_HISTORY_CATEGORIES:
        raise AssertionError(f"history categories mismatch: {history_categories}")
    if dict(eval_categories) != EXPECTED_EVAL_CATEGORIES:
        raise AssertionError(f"evaluation categories mismatch: {eval_categories}")
    _validate_stability(rows, "employee_id", ["employee_name", "employee_grade", "base_city", "manager_id"])
    _validate_stability(rows, "vendor_id", ["vendor_name_canonical", "vendor_city", "vendor_category", "vendor_test_gstin"])
    _validate_stability(rows, "trip_id", ["employee_id", "trip_kind", "trip_origin", "trip_destination", "trip_start", "trip_end", "trip_purpose", "trip_approval_status", "trip_approved_at", "trip_participant_ids_json"])
    if any(row["history_status"] for row in evaluation):
        raise AssertionError("evaluation rows contain history status")
    for row in history:
        events = json.loads(row["history_events_json"])
        times = [datetime.fromisoformat(event["effective_at"]) for event in events]
        if times != sorted(times) or times[0] < datetime.fromisoformat(row["submitted_at"]):
            raise AssertionError("history event chronology is invalid")
    accepted_keys: set[tuple[str, str, str, str]] = set()
    food_totals: dict[tuple[str, str], Decimal] = defaultdict(lambda: Decimal("0.00"))
    for row in history:
        if row["history_status"] not in {"APPROVED", "REIMBURSED"}:
            continue
        duplicate_key = (row["vendor_name_canonical"].casefold(), row["invoice_number"].casefold(), row["bill_date"], row["total_amount"])
        if duplicate_key in accepted_keys:
            raise AssertionError("accepted duplicate key in HISTORY")
        accepted_keys.add(duplicate_key)
        if row["form_category"] == "FOOD":
            key = (row["employee_id"], row["bill_date"])
            food_totals[key] += Decimal(row["total_amount"])
            if food_totals[key] > Decimal("800.00"):
                raise AssertionError("accepted HISTORY food daily total exceeds INR 800")
    dev_groups = {row["case_group_id"] for row in evaluation if row["dataset_split"] == "DEV"}
    test_groups = {row["case_group_id"] for row in evaluation if row["dataset_split"] == "TEST"}
    if dev_groups & test_groups:
        raise AssertionError("case group crosses DEV/TEST")
    for split in ("dev", "test"):
        claims_path = output_root / split / "claims.jsonl"
        records = [json.loads(line) for line in claims_path.read_text(encoding="utf-8").splitlines()]
        expected = 110 if split == "dev" else 40
        if len(records) != expected:
            raise AssertionError(f"{split} runtime export count mismatch")
        for record in records:
            leaked = set(_iter_keys(record)) & FORBIDDEN_RUNTIME_FIELDS
            if leaked:
                raise AssertionError(f"forbidden runtime fields: {sorted(leaked)}")
            ClaimForm.model_validate(record["claim_form"])
    test_labels = output_root / "private" / "test_labels.jsonl"
    if not test_labels.exists() or sum(1 for _ in test_labels.open("r", encoding="utf-8")) != 40:
        raise AssertionError("independent custodian TEST label file must contain exactly 40 rows")
    if sum(bool(row["expected_decision"] and row["expected_rule_id"]) for row in rows if row["dataset_split"] == "TEST") != 40:
        raise AssertionError("private master does not contain all custodian TEST labels")
    text_files = list(output_root.glob("*/bills/*.txt"))
    pdf_files = list(output_root.glob("*/bills/*.pdf"))
    if len(text_files) != 150 or len(pdf_files) != 150:
        raise AssertionError(f"document counts mismatch: txt={len(text_files)} pdf={len(pdf_files)}")
    samples = pdf_files[::max(1, len(pdf_files) // 12)]
    for path in samples:
        extracted = "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
        if "SYNTHETIC - NOT VALID FOR REIMBURSEMENT" not in extracted:
            raise AssertionError(f"synthetic marker not extractable from {path}")
    return {
        "master_rows": len(rows), "splits": dict(split_counts),
        "history_categories": dict(history_categories), "evaluation_categories": dict(eval_categories),
        "text_documents": len(text_files), "pdf_documents": len(pdf_files),
        "test_label_rows": 40, "group_overlap": 0,
    }

