"""Shared helpers for flattening linked synthetic records."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from claimguard.generation.records import Employee, Trip, Vendor, empty_master_row


def json_text(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def money(value: Decimal | int | float | str) -> str:
    return str(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def iso(value: object | None) -> str:
    return value.isoformat() if value is not None else ""


def linked_row(employee: Employee, trip: Trip, vendor: Vendor) -> dict[str, str]:
    row = empty_master_row()
    row.update(
        {
            "employee_id": employee.employee_id,
            "employee_name": employee.name,
            "employee_grade": employee.grade.value,
            "base_city": employee.base_city,
            "manager_id": employee.manager_id or "",
            "trip_id": trip.trip_id,
            "trip_kind": trip.kind,
            "trip_origin": trip.origin,
            "trip_destination": trip.destination,
            "trip_start": iso(trip.start),
            "trip_end": iso(trip.end),
            "trip_purpose": trip.purpose,
            "trip_approval_status": trip.approval_status,
            "trip_approved_at": iso(trip.approved_at),
            "trip_participant_ids_json": json_text(list(trip.participant_ids)),
            "form_grade": employee.grade.value,
            "form_travel_start": iso(trip.start),
            "form_travel_end": iso(trip.end),
            "form_purpose": trip.purpose,
            "form_approval_ref": trip.trip_id if trip.approval_status == "APPROVED" else "",
            "form_group_ids_json": json_text(list(trip.participant_ids)),
            "vendor_id": vendor.vendor_id,
            "vendor_name_canonical": vendor.name,
            "vendor_city": vendor.city,
            "vendor_category": vendor.category.value,
            "vendor_test_gstin": vendor.test_gstin or "",
            "vendor_name_bill": vendor.name,
            "gstin": vendor.test_gstin or "",
            "currency": "INR",
        }
    )
    return row

