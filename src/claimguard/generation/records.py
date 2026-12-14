"""Generator-only records and the single master CSV schema."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from claimguard.contracts import Category, Grade


@dataclass(frozen=True, slots=True)
class Employee:
    employee_id: str
    name: str
    grade: Grade
    base_city: str
    manager_id: str | None


@dataclass(frozen=True, slots=True)
class Vendor:
    vendor_id: str
    name: str
    city: str
    category: Category
    test_gstin: str | None
    invoice_prefix: str


@dataclass(frozen=True, slots=True)
class Trip:
    trip_id: str
    employee_id: str
    kind: str
    origin: str
    destination: str
    start: date
    end: date
    purpose: str
    approval_status: str
    approved_at: datetime | None
    participant_ids: tuple[str, ...]


MASTER_COLUMNS = [
    "claim_id", "dataset_split", "case_group_id", "scenario_type", "seed", "policy_version",
    "employee_id", "employee_name", "employee_grade", "base_city", "manager_id",
    "trip_id", "trip_kind", "trip_origin", "trip_destination", "trip_start", "trip_end",
    "trip_purpose", "trip_approval_status", "trip_approved_at", "trip_participant_ids_json",
    "form_grade", "form_travel_start", "form_travel_end", "form_purpose", "form_category",
    "form_expense_date", "claimed_amount", "submitted_at", "payment_method_declared",
    "self_declaration", "form_approval_ref", "form_group_ids_json",
    "vendor_id", "vendor_name_canonical", "vendor_city", "vendor_category", "vendor_test_gstin",
    "vendor_name_bill", "invoice_number", "bill_date", "bill_time", "bill_city", "bill_category",
    "customer_name", "gstin", "currency", "subtotal", "tax_amount", "total_amount",
    "bill_payment_method", "category_details_json", "line_items_json", "submitted_evidence_json",
    "trusted_approvals_json", "history_status", "status_effective_at", "history_events_json",
    "template_id", "document_truth_json", "render_overrides_json", "document_filename",
    "source_bill_id", "expected_decision", "expected_rule_id", "expected_rule_ids_json",
    "label_reason", "expected_extraction_json",
]


FORBIDDEN_RUNTIME_FIELDS = {
    "case_group_id", "scenario_type", "seed", "policy_version", "source_bill_id",
    "expected_decision", "expected_rule_id", "expected_rule_ids_json", "label_reason",
    "expected_extraction_json", "document_truth_json", "render_overrides_json",
}


def empty_master_row() -> dict[str, str]:
    return {column: "" for column in MASTER_COLUMNS}

