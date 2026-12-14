"""Generate linked, policy-conditioned historical claim attempts."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal

from claimguard.contracts import Category, Grade
from claimguard.generation.common import iso, json_text, linked_row, money
from claimguard.generation.company import IST
from claimguard.generation.records import Employee, Trip, Vendor
from claimguard.generation.rng import opaque_id, stream_rng


HISTORY_QUOTAS = {
    Category.FOOD: 22_500,
    Category.CAB: 12_500,
    Category.HOTEL: 10_000,
    Category.TRAIN: 5_000,
}

ELIGIBLE_CLASSES = {
    Grade.G1: ("SL", "2S", "CC"),
    Grade.G2: ("SL", "2S", "CC", "3A", "3E"),
    Grade.G3: ("SL", "2S", "CC", "3A", "3E", "2A", "EC"),
}


def _final_status(rng, trip: Trip, compliant: bool, missing: bool = False) -> str:
    if trip.approval_status == "DENIED" or not compliant:
        return "REJECTED"
    if trip.approval_status == "PENDING" or missing:
        return "PENDING"
    roll = rng.random()
    if roll < 0.74:
        return "REIMBURSED"
    if roll < 0.94:
        return "APPROVED"
    if roll < 0.98:
        return "PENDING"
    return "REJECTED"


def _events(status: str, submitted_at: datetime, amount: str) -> tuple[str, str]:
    events = [{"status": "SUBMITTED", "effective_at": submitted_at.isoformat(), "amount": amount}]
    effective = submitted_at + timedelta(hours=2)
    if status == "REIMBURSED":
        events.append({"status": "APPROVED", "effective_at": effective.isoformat(), "amount": amount})
        effective += timedelta(days=2)
        events.append({"status": "REIMBURSED", "effective_at": effective.isoformat(), "amount": amount})
    else:
        events.append({"status": status, "effective_at": effective.isoformat(), "amount": amount})
    return effective.isoformat(), json_text(events)


def _pick_trip(rng, trips: list[Trip], category: Category) -> Trip:
    while True:
        trip = trips[rng.randrange(len(trips))]
        if category in {Category.HOTEL, Category.TRAIN} and (trip.kind == "LOCAL" or trip.end <= trip.start):
            continue
        return trip


def generate_history(
    root_seed: int,
    employees: list[Employee],
    trips: list[Trip],
    vendors: list[Vendor],
    count: int = 50_000,
) -> list[dict[str, str]]:
    if count != sum(HISTORY_QUOTAS.values()):
        raise ValueError("Phase 1 history count must be exactly 50,000")
    rng = stream_rng(root_seed, "history")
    employee_by_id = {item.employee_id: item for item in employees}
    vendors_by_category = {category: [item for item in vendors if item.category == category] for category in Category}
    rows: list[dict[str, str]] = []
    accepted_food_total: dict[tuple[str, str], Decimal] = defaultdict(lambda: Decimal("0.00"))
    anchor_food_key: tuple[str, str] | None = None

    global_index = 0
    for category, quota in HISTORY_QUOTAS.items():
        for local_index in range(quota):
            if local_index == 0:
                trip = next(
                    item for item in trips
                    if item.approval_status == "APPROVED"
                    and (category not in {Category.HOTEL, Category.TRAIN} or (item.kind != "LOCAL" and item.end > item.start))
                )
            else:
                trip = _pick_trip(rng, trips, category)
            employee = employee_by_id[trip.employee_id]
            vendor = rng.choice(vendors_by_category[category])
            row = linked_row(employee, trip, vendor)
            service_span = max(0, (trip.end - trip.start).days)
            expense_date = trip.start + timedelta(days=rng.randint(0, service_span))
            payment = rng.choice(("CASH", "CARD", "UPI"))
            invoice = f"{vendor.invoice_prefix}-{global_index:08d}"
            source_bill_id = opaque_id("bill", root_seed, global_index)
            compliant = True
            missing = False
            details: dict[str, object]

            if category == Category.FOOD:
                paise = 55_000 if local_index == 0 else rng.randint(10_000, 65_000)
                total = Decimal(paise) / 100
                meal_type = rng.choice(("BREAKFAST", "LUNCH", "DINNER"))
                details = {"category": "FOOD", "meal_type": meal_type}
            elif category == Category.CAB:
                paise = rng.randint(15_000, 90_000)
                total = Decimal(paise) / 100
                airport = rng.random() < 0.42
                late = rng.random() < 0.50
                ride_time = time(rng.randint(21, 23), rng.randint(1, 59)) if late else time(rng.randint(6, 20), rng.randint(0, 59))
                compliant = airport or late
                missing = rng.random() < 0.01
                details = {
                    "category": "CAB", "provider_type": "APP" if rng.random() < 0.85 else "LOCAL",
                    "ride_id": None if missing else f"RID-{global_index:08d}", "rider_name": employee.name if rng.random() < 0.55 else None,
                    "pickup": "Airport terminal" if airport else "Client office", "drop": "Client office" if airport else "Hotel",
                    "pickup_city": trip.destination, "drop_city": trip.destination, "distance_km": str(rng.randint(3, 35)),
                    "ride_time": None if missing else ride_time.isoformat(timespec="minutes"),
                }
            elif category == Category.HOTEL:
                nights = rng.randint(1, max(1, min(5, (trip.end - trip.start).days)))
                nightly_paise = rng.randint(150_000, 400_000)
                if local_index % 97 == 0:
                    nightly_paise = 450_000
                    missing = True
                total = Decimal(nightly_paise * nights) / 100
                compliant = nightly_paise <= 400_000
                details = {
                    "category": "HOTEL", "guest_names": [employee.name], "booking_reference": f"HT-{global_index:08d}",
                    "check_in": trip.start.isoformat(), "check_out": (trip.start + timedelta(days=nights)).isoformat(),
                    "room_total_incl_tax": money(total), "personal_charges": "0.00",
                }
            else:
                eligible = ELIGIBLE_CLASSES[employee.grade]
                travel_class = rng.choice(eligible)
                if local_index % 89 == 0:
                    travel_class = "1A"
                    compliant = False
                class_base = {"2S": 25_000, "SL": 50_000, "CC": 80_000, "3E": 110_000, "3A": 145_000, "2A": 240_000, "EC": 280_000, "1A": 350_000}
                paise = class_base[travel_class] + rng.randint(0, 45_000)
                total = Decimal(paise) / 100
                details = {
                    "category": "TRAIN", "passenger_names": [employee.name], "booking_reference": f"TR-{global_index:08d}",
                    "origin": trip.origin, "destination": trip.destination, "journey_date": expense_date.isoformat(),
                    "travel_class": travel_class, "booking_status": "CONFIRMED", "refunded_amount": "0.00",
                }

            subtotal = (total / Decimal("1.05")).quantize(Decimal("0.01"))
            tax = total - subtotal
            submitted_at = datetime.combine(expense_date + timedelta(days=1), time(9, 30), IST)
            status = _final_status(rng, trip, compliant, missing)
            if local_index == 0:
                status = "REIMBURSED"
                compliant = True
                missing = False
            if category == Category.FOOD and status in {"APPROVED", "REIMBURSED"}:
                key = (employee.employee_id, expense_date.isoformat())
                if local_index == 0:
                    anchor_food_key = key
                if (local_index > 0 and key == anchor_food_key) or accepted_food_total[key] + total > Decimal("800.00"):
                    status = "REJECTED"
                    compliant = False
                else:
                    accepted_food_total[key] += total
            amount = money(total)
            status_effective_at, history_events = _events(status, submitted_at, amount)
            row.update(
                {
                    "claim_id": opaque_id("claim", root_seed, global_index), "dataset_split": "HISTORY",
                    "case_group_id": "", "scenario_type": "", "seed": str(root_seed), "policy_version": "1.0",
                    "form_category": category.value, "form_expense_date": expense_date.isoformat(), "claimed_amount": amount,
                    "submitted_at": submitted_at.isoformat(), "payment_method_declared": payment, "self_declaration": "true",
                    "invoice_number": invoice, "bill_date": expense_date.isoformat(),
                    "bill_time": details.get("ride_time", "") or (time(13, 0).isoformat(timespec="minutes") if category == Category.FOOD else ""),
                    "bill_city": trip.destination, "bill_category": category.value,
                    "customer_name": employee.name if category in {Category.HOTEL, Category.TRAIN} else "",
                    "subtotal": money(subtotal), "tax_amount": money(tax), "total_amount": amount,
                    "bill_payment_method": payment, "category_details_json": json_text(details),
                    "line_items_json": json_text([{"description": category.value.title(), "amount": money(subtotal)}]),
                    "submitted_evidence_json": "[]", "trusted_approvals_json": "[]",
                    "history_status": status, "status_effective_at": status_effective_at, "history_events_json": history_events,
                    "source_bill_id": source_bill_id,
                }
            )
            rows.append(row)
            global_index += 1
    return rows
