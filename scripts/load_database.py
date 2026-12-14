"""Bulk-load the HISTORY split into PostgreSQL with COPY.

The loader reads only source/history fields. It never reads expected labels,
scenario metadata, DEV rows, or TEST rows. The entire load is one transaction;
an error or Ctrl+C rolls it back.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Iterable, Iterator

from psycopg.types.json import Jsonb

from claimguard.db.canonical import canonical_bill_key
from claimguard.db.connection import transaction


def _unique(rows: list[dict[str, str]], key: str) -> list[dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        result.setdefault(row[key], row)
    return list(result.values())


def _copy_rows(connection, table: str, columns: tuple[str, ...], values: Iterable[tuple[object, ...]]) -> int:
    count = 0
    column_sql = ", ".join(columns)
    with connection.cursor() as cursor:
        with cursor.copy(f"COPY {table} ({column_sql}) FROM STDIN") as copy:
            for row in values:
                copy.write_row(row)
                count += 1
    print(json.dumps({"copied_table": table, "rows": count}, sort_keys=True), flush=True)
    return count


def _claim_form(row: dict[str, str]) -> dict[str, object]:
    return {
        "claim_id": row["claim_id"], "employee_id": row["employee_id"], "grade": row["form_grade"],
        "trip_id": row["trip_id"], "business_purpose": row["form_purpose"],
        "travel_start": row["form_travel_start"], "travel_end": row["form_travel_end"],
        "category": row["form_category"], "claimed_amount": row["claimed_amount"],
        "expense_date": row["form_expense_date"], "submitted_at": row["submitted_at"],
        "payment_method_declared": row["payment_method_declared"],
        "self_declaration": row["self_declaration"] == "true",
        "approval_reference": row["form_approval_ref"] or None,
        "group_participant_ids": json.loads(row["form_group_ids_json"]),
        "supporting_evidence": [],
    }


def _extraction(row: dict[str, str]) -> dict[str, object]:
    return {
        "vendor_name": row["vendor_name_bill"] or None,
        "invoice_number": row["invoice_number"] or None,
        "bill_date": row["bill_date"] or None,
        "bill_time": row["bill_time"] or None,
        "category": row["bill_category"] or None,
        "bill_city": row["bill_city"] or None,
        "customer_name": row["customer_name"] or None,
        "gstin": row["gstin"] or None,
        "currency": row["currency"] or None,
        "subtotal": row["subtotal"] or None,
        "tax_amount": row["tax_amount"] or None,
        "total_amount": row["total_amount"] or None,
        "payment_method": row["bill_payment_method"] or None,
        "line_items": json.loads(row["line_items_json"]),
        "category_details": json.loads(row["category_details_json"]),
        "field_evidence": {},
        "warnings": [],
    }


def _event_rows(rows: list[dict[str, str]]) -> Iterator[tuple[object, ...]]:
    for row in rows:
        for event in json.loads(row["history_events_json"]):
            yield row["claim_id"], event["status"], event["effective_at"], event["amount"], "SYNTHETIC_HISTORY"


def _accepted_rows(rows: list[dict[str, str]]) -> Iterator[tuple[object, ...]]:
    for row in rows:
        if row["history_status"] not in {"APPROVED", "REIMBURSED"}:
            continue
        key = canonical_bill_key(
            row["vendor_name_bill"], row["invoice_number"],
            date.fromisoformat(row["bill_date"]), Decimal(row["total_amount"]),
        )
        if key is None:
            raise ValueError(f"accepted HISTORY claim lacks canonical bill key: {row['claim_id']}")
        yield key, row["claim_id"], None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--master", type=Path, default=Path("data/generated/private/expense_claims.csv"))
    parser.add_argument("--split", choices=["HISTORY"], default="HISTORY")
    args = parser.parse_args()

    print(json.dumps({"stage": "reading_master"}, sort_keys=True), flush=True)
    with args.master.open("r", encoding="utf-8", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row["dataset_split"] == "HISTORY"]
    if len(rows) != 50_000:
        raise ValueError(f"expected exactly 50000 HISTORY rows, received {len(rows)}")
    employees = _unique(rows, "employee_id")
    trips = _unique(rows, "trip_id")
    vendors = _unique(rows, "vendor_id")
    participants = sorted(
        {
            (row["trip_id"], participant)
            for row in trips
            for participant in json.loads(row["trip_participant_ids_json"])
        }
    )

    with transaction() as connection:
        existing = connection.execute("SELECT count(*) AS count FROM claims").fetchone()["count"]
        if existing:
            raise RuntimeError(
                f"database already contains {existing} claims; refusing a non-idempotent COPY load. "
                "Use a fresh database or verify the existing load instead."
            )
        connection.execute("SET CONSTRAINTS ALL DEFERRED")
        _copy_rows(
            connection, "employees", ("employee_id", "employee_name", "grade", "base_city", "manager_id"),
            ((r["employee_id"], r["employee_name"], r["employee_grade"], r["base_city"], r["manager_id"] or None) for r in employees),
        )
        _copy_rows(
            connection, "vendors", ("vendor_id", "vendor_name", "city", "category", "test_gstin"),
            ((r["vendor_id"], r["vendor_name_canonical"], r["vendor_city"], r["vendor_category"], r["vendor_test_gstin"] or None) for r in vendors),
        )
        _copy_rows(
            connection, "trips",
            ("trip_id", "employee_id", "trip_kind", "origin", "destination", "travel_start", "travel_end", "business_purpose", "approval_status", "approved_at"),
            ((r["trip_id"], r["employee_id"], r["trip_kind"], r["trip_origin"], r["trip_destination"], r["trip_start"], r["trip_end"], r["trip_purpose"], r["trip_approval_status"], r["trip_approved_at"] or None) for r in trips),
        )
        _copy_rows(connection, "trip_participants", ("trip_id", "employee_id"), participants)
        _copy_rows(
            connection, "claims",
            ("claim_id", "employee_id", "trip_id", "vendor_id", "category", "expense_date", "claimed_amount", "submitted_at", "claim_form", "policy_version"),
            ((r["claim_id"], r["employee_id"], r["trip_id"], r["vendor_id"], r["form_category"], r["form_expense_date"], r["claimed_amount"], r["submitted_at"], Jsonb(_claim_form(r)), r["policy_version"]) for r in rows),
        )
        _copy_rows(
            connection, "bills",
            ("claim_id", "vendor_name", "normalized_vendor", "invoice_number", "normalized_invoice", "bill_date", "amount", "category", "gstin", "raw_extraction", "validated_extraction"),
            ((r["claim_id"], r["vendor_name_bill"], r["vendor_name_bill"].upper(), r["invoice_number"], r["invoice_number"].upper(), r["bill_date"], r["total_amount"], r["bill_category"], r["gstin"] or None, Jsonb(_extraction(r)), Jsonb(_extraction(r))) for r in rows),
        )
        event_count = _copy_rows(
            connection, "claim_status_events",
            ("claim_id", "status", "effective_at", "amount", "source"),
            _event_rows(rows),
        )
        accepted_count = _copy_rows(
            connection, "accepted_bill_registry",
            ("canonical_key", "claim_id", "document_sha256"),
            _accepted_rows(rows),
        )

    print(
        json.dumps(
            {
                "loaded_history": len(rows), "employees": len(employees), "trips": len(trips),
                "vendors": len(vendors), "status_events": event_count,
                "accepted_bill_keys": accepted_count, "committed": True,
            },
            sort_keys=True,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
