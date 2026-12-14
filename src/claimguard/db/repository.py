"""Parameterized cross-claim reads and atomic decision writes."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from psycopg import Connection
from psycopg.errors import UniqueViolation

from claimguard.contracts import BillExtraction, ClaimForm, Decision
from claimguard.db.canonical import canonical_bill_key
from claimguard.domain import (
    DecisionResult,
    DuplicateEvidence,
    HistoryEvidence,
    TrustedApproval,
    TrustedEmployee,
    TrustedTrip,
)


QUERY_DIR = Path(__file__).parents[3] / "sql" / "queries"


def _query(name: str) -> str:
    return (QUERY_DIR / name).read_text(encoding="utf-8")


class ClaimRepository:
    def __init__(self, connection: Connection):
        self.connection = connection

    def lock_employee_day(self, employee_id: str, expense_date: date) -> None:
        lock_material = f"{employee_id}:{expense_date.isoformat()}"
        lock_key = int.from_bytes(hashlib.sha256(lock_material.encode()).digest()[:8], "big", signed=True)
        self.connection.execute("SELECT pg_advisory_xact_lock(%s)", (lock_key,))

    def existing_decision(self, claim_id: str) -> DecisionResult | None:
        row = self.connection.execute(
            """
            SELECT d.decision, d.primary_rule_id, d.reason, d.policy_version,
                   d.rule_results, d.missing_evidence, b.validated_extraction
            FROM decisions d
            JOIN bills b ON b.claim_id = d.claim_id
            WHERE d.claim_id = %s
            """,
            (claim_id,),
        ).fetchone()
        if not row:
            return None
        rule_results = row["rule_results"]
        ownership = next((item for item in rule_results if item["rule_id"] == "R09"), None)
        ownership_status = "SUFFICIENT"
        if ownership and ownership["status"] == "UNKNOWN":
            ownership_status = "INSUFFICIENT"
        elif ownership and ownership["status"] == "FAIL":
            ownership_status = "CONTRADICTORY"
        return DecisionResult.model_validate(
            {
                "claim_id": claim_id,
                "decision": row["decision"],
                "primary_rule_id": row["primary_rule_id"],
                "reason": row["reason"],
                "policy_version": row["policy_version"],
                "ownership_status": ownership_status,
                "rule_results": rule_results,
                "missing_evidence": row["missing_evidence"],
                "extraction_warnings": row["validated_extraction"].get("warnings", []),
            }
        )

    def employee(self, employee_id: str) -> TrustedEmployee | None:
        row = self.connection.execute(
            "SELECT employee_id, employee_name, grade, base_city, manager_id FROM employees WHERE employee_id = %s",
            (employee_id,),
        ).fetchone()
        return TrustedEmployee.model_validate(row) if row else None

    def trip(self, trip_id: str) -> TrustedTrip | None:
        row = self.connection.execute(
            """
            SELECT t.trip_id, t.employee_id, t.trip_kind, t.origin, t.destination,
                   t.travel_start AS start, t.travel_end AS end, t.business_purpose AS purpose,
                   t.approval_status, t.approved_at,
                   COALESCE(array_agg(tp.employee_id) FILTER (WHERE tp.employee_id IS NOT NULL), ARRAY[]::text[]) AS participant_ids
            FROM trips t
            LEFT JOIN trip_participants tp ON tp.trip_id = t.trip_id
            WHERE t.trip_id = %s
            GROUP BY t.trip_id
            """,
            (trip_id,),
        ).fetchone()
        return TrustedTrip.model_validate(row) if row else None

    def approvals(self, employee_id: str, trip_id: str, as_of: datetime) -> list[TrustedApproval]:
        rows = self.connection.execute(
            """
            SELECT approval_id, approval_type, trip_id, employee_id, approved_by,
                   status, approved_at, approved_limit
            FROM trusted_approvals
            WHERE employee_id = %s AND trip_id = %s AND approved_at <= %s
            ORDER BY approved_at, approval_id
            """,
            (employee_id, trip_id, as_of),
        ).fetchall()
        return [TrustedApproval.model_validate(row) for row in rows]

    def history(self, claim: ClaimForm, bill: BillExtraction, document_sha256: str | None = None) -> HistoryEvidence:
        food = self.connection.execute(
            _query("daily_food_total.sql"),
            {"employee_id": claim.employee_id, "expense_date": claim.expense_date, "as_of": claim.submitted_at, "claim_id": claim.claim_id},
        ).fetchone()
        key = canonical_bill_key(bill.vendor_name, bill.invoice_number, bill.bill_date, bill.total_amount)
        exact_claim_id = None
        if key or document_sha256:
            duplicate = self.connection.execute(
                _query("exact_duplicate.sql"),
                {"canonical_key": key or "0" * 64, "document_sha256": document_sha256},
            ).fetchone()
            exact_claim_id = duplicate["claim_id"] if duplicate else None
        overlaps: list[str] = []
        details = bill.category_details
        if claim.category.value == "HOTEL" and getattr(details, "check_in", None) and getattr(details, "check_out", None):
            rows = self.connection.execute(
                _query("hotel_overlap.sql"),
                {
                    "employee_id": claim.employee_id, "claim_id": claim.claim_id, "as_of": claim.submitted_at,
                    "check_in": details.check_in, "check_out": details.check_out,
                },
            ).fetchall()
            overlaps = [row["claim_id"] for row in rows]
        return HistoryEvidence(
            available=True,
            prior_food_total=Decimal(food["prior_total"]),
            prior_food_claim_ids=list(food["evidence_claim_ids"]),
            duplicates=DuplicateEvidence(exact_accepted_claim_id=exact_claim_id, overlapping_hotel_claim_ids=overlaps),
        )

    def persist_claim_and_decision(
        self,
        claim: ClaimForm,
        bill: BillExtraction,
        result: DecisionResult,
        vendor_id: str | None,
        document_sha256: str | None,
    ) -> None:
        claim_json = claim.model_dump(mode="json")
        bill_json = bill.model_dump(mode="json")
        self.connection.execute(
            """
            INSERT INTO claims (claim_id, employee_id, trip_id, vendor_id, category, expense_date,
                                claimed_amount, submitted_at, claim_form, policy_version)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s)
            ON CONFLICT (claim_id) DO NOTHING
            """,
            (claim.claim_id, claim.employee_id, claim.trip_id, vendor_id, claim.category.value, claim.expense_date,
             claim.claimed_amount, claim.submitted_at, json.dumps(claim_json), result.policy_version),
        )
        self.connection.execute(
            """
            INSERT INTO bills (claim_id, vendor_name, normalized_vendor, invoice_number, normalized_invoice,
                               bill_date, amount, category, gstin, document_sha256, raw_extraction, validated_extraction)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb)
            ON CONFLICT (claim_id) DO NOTHING
            """,
            (claim.claim_id, bill.vendor_name, (bill.vendor_name or "").upper(), bill.invoice_number,
             (bill.invoice_number or "").upper(), bill.bill_date, bill.total_amount,
             bill.category.value if bill.category else None, bill.gstin, document_sha256,
             json.dumps(bill_json), json.dumps(bill_json)),
        )
        self.connection.execute(
            """
            INSERT INTO decisions (claim_id, decision, primary_rule_id, reason, policy_version, rule_results, missing_evidence)
            VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb)
            ON CONFLICT (claim_id) DO UPDATE SET
                decision = EXCLUDED.decision, primary_rule_id = EXCLUDED.primary_rule_id,
                reason = EXCLUDED.reason, policy_version = EXCLUDED.policy_version,
                rule_results = EXCLUDED.rule_results, missing_evidence = EXCLUDED.missing_evidence,
                decided_at = CURRENT_TIMESTAMP
            """,
            (claim.claim_id, result.decision.value, result.primary_rule_id, result.reason, result.policy_version,
             json.dumps([item.model_dump(mode="json") for item in result.rule_results]), json.dumps(result.missing_evidence)),
        )
        status = {Decision.APPROVE: "APPROVED", Decision.REJECT: "REJECTED", Decision.NEEDS_MORE_INFO: "NEEDS_MORE_INFO"}[result.decision]
        self.connection.execute(
            "INSERT INTO claim_status_events (claim_id, status, effective_at, amount) VALUES (%s,%s,%s,%s)",
            (claim.claim_id, status, claim.submitted_at, claim.claimed_amount),
        )
        self.connection.execute(
            "INSERT INTO audit_records (claim_id, event_type, policy_version, payload) VALUES (%s,'DECISION',%s,%s::jsonb)",
            (claim.claim_id, result.policy_version, json.dumps(result.model_dump(mode="json"))),
        )
        if result.decision == Decision.APPROVE:
            key = canonical_bill_key(bill.vendor_name, bill.invoice_number, bill.bill_date, bill.total_amount)
            if key is None:
                raise ValueError("APPROVE requires a complete canonical bill key")
            self.connection.execute(
                "INSERT INTO accepted_bill_registry (canonical_key, claim_id, document_sha256) VALUES (%s,%s,%s)",
                (key, claim.claim_id, document_sha256),
            )
