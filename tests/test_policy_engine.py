from datetime import date, datetime, time, timezone, timedelta
from decimal import Decimal
from pathlib import Path

from claimguard.contracts import (
    BillExtraction,
    CabDetails,
    ClaimForm,
    FoodDetails,
    HotelDetails,
    LineItem,
    TrainDetails,
)
from claimguard.domain import (
    DuplicateEvidence,
    EvaluationContext,
    HistoryEvidence,
    TrustedEmployee,
    TrustedTrip,
)
from claimguard.policy_engine import PolicyEngine


ROOT = Path(__file__).parents[1]
IST = timezone(timedelta(hours=5, minutes=30))


def context(category: str, amount: str, details, *, bill_time=None, prior="0.00", duplicate=None) -> EvaluationContext:
    claim = ClaimForm.model_validate(
        {
            "claim_id": "CLM-P2", "employee_id": "EMP-P2", "grade": "G2", "trip_id": "TRP-P2",
            "business_purpose": "Client meeting", "travel_start": "2026-10-12", "travel_end": "2026-10-15",
            "category": category, "claimed_amount": amount, "expense_date": "2026-10-13",
            "submitted_at": "2026-10-16T09:00:00+05:30", "payment_method_declared": "CARD",
            "self_declaration": True, "approval_reference": "TRP-P2", "group_participant_ids": [], "supporting_evidence": [],
        }
    )
    bill = BillExtraction(
        vendor_name="Synthetic Vendor", invoice_number="INV-P2", bill_date=date(2026, 10, 13),
        bill_time=bill_time, category=category, bill_city="Bengaluru", customer_name="Aarav Test",
        currency="INR", subtotal=Decimal(amount) - Decimal("10.00"), tax_amount=Decimal("10.00"),
        total_amount=Decimal(amount), line_items=[LineItem(description="Eligible cost", amount=Decimal(amount) - Decimal("10.00"))],
        category_details=details,
    )
    employee = TrustedEmployee(employee_id="EMP-P2", employee_name="Aarav Test", grade="G2", base_city="Chennai")
    trip = TrustedTrip(
        trip_id="TRP-P2", employee_id="EMP-P2", trip_kind="BUSINESS_TRIP", origin="Chennai",
        destination="Bengaluru", start=date(2026, 10, 12), end=date(2026, 10, 15), purpose="Client meeting",
        approval_status="APPROVED", approved_at=datetime(2026, 10, 10, 10, tzinfo=IST), participant_ids=["EMP-P2"],
    )
    history = HistoryEvidence(
        available=True, prior_food_total=Decimal(prior),
        prior_food_claim_ids=["CLM-OLD"] if Decimal(prior) else [],
        duplicates=DuplicateEvidence(exact_accepted_claim_id=duplicate),
    )
    return EvaluationContext(claim=claim, bill=bill, employee=employee, trip=trip, history=history)


def engine() -> PolicyEngine:
    return PolicyEngine(ROOT / "policies" / "v1.yaml")


def test_food_daily_limit_boundary_and_excess() -> None:
    approved = engine().evaluate(context("FOOD", "250.00", FoodDetails(meal_type="LUNCH"), prior="550.00"))
    assert approved.decision == "APPROVE"
    rejected = engine().evaluate(context("FOOD", "251.00", FoodDetails(meal_type="LUNCH"), prior="550.00"))
    assert rejected.decision == "REJECT"
    assert rejected.primary_rule_id == "R01"


def test_cab_exactly_2100_is_not_late() -> None:
    result = engine().evaluate(
        context("CAB", "400.00", CabDetails(provider_type="APP", ride_id="RID-P2", rider_name="Aarav Test", pickup="Client office", drop="Hotel", ride_time=time(21, 0)), bill_time=time(21, 0))
    )
    assert result.decision == "REJECT"
    assert result.primary_rule_id == "R03"


def test_hotel_above_cap_without_prior_approval_needs_info() -> None:
    result = engine().evaluate(
        context("HOTEL", "4000.01", HotelDetails(guest_names=["Aarav Test"], check_in=date(2026, 10, 12), check_out=date(2026, 10, 13), room_total_incl_tax=Decimal("4000.01")))
    )
    assert result.decision == "NEEDS_MORE_INFO"
    assert result.primary_rule_id == "R02"


def test_train_1a_is_rejected() -> None:
    result = engine().evaluate(
        context("TRAIN", "3000.00", TrainDetails(passenger_names=["Aarav Test"], origin="Chennai", destination="Bengaluru", journey_date=date(2026, 10, 13), travel_class="1A", booking_status="CONFIRMED", refunded_amount=Decimal("0.00")))
    )
    assert result.decision == "REJECT"
    assert result.primary_rule_id == "R04"


def test_exact_duplicate_rejection_dominates_clarification() -> None:
    candidate = context("FOOD", "350.00", FoodDetails(meal_type="LUNCH"), duplicate="CLM-ACCEPTED")
    candidate.bill.gstin = "INVALID"
    result = engine().evaluate(candidate)
    assert result.decision == "REJECT"
    assert result.primary_rule_id == "R06"

