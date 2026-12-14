from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from claimguard.contracts import (
    BillExtraction,
    CabDetails,
    CategoryDetails,
    ClaimForm,
    FoodDetails,
    HotelDetails,
    TrainDetails,
)


def valid_form() -> dict[str, object]:
    return {
        "claim_id": "CLM-TEST", "employee_id": "EMP-TEST", "grade": "G2", "trip_id": "TRP-TEST",
        "business_purpose": "Synthetic client meeting", "travel_start": "2026-10-12", "travel_end": "2026-10-15",
        "category": "FOOD", "claimed_amount": "400.00", "expense_date": "2026-10-13",
        "submitted_at": "2026-10-16T09:00:00+05:30", "payment_method_declared": "CASH",
        "self_declaration": True, "approval_reference": None, "group_participant_ids": [], "supporting_evidence": [],
    }


def test_claim_form_parses_decimal_and_offset_timestamp() -> None:
    form = ClaimForm.model_validate(valid_form())
    assert form.claimed_amount == Decimal("400.00")
    assert form.submitted_at.utcoffset() == timedelta(hours=5, minutes=30)


def test_claim_form_rejects_reverse_travel_dates() -> None:
    payload = valid_form(); payload["travel_end"] = "2026-10-11"
    with pytest.raises(ValidationError, match="travel_end"):
        ClaimForm.model_validate(payload)


def test_claim_form_rejects_naive_timestamp_and_unknown_fields() -> None:
    payload = valid_form(); payload["submitted_at"] = "2026-10-16T09:00:00"
    with pytest.raises(ValidationError, match="UTC offset"):
        ClaimForm.model_validate(payload)
    payload = valid_form(); payload["scenario_type"] = "leak"
    with pytest.raises(ValidationError, match="Extra inputs"):
        ClaimForm.model_validate(payload)


@pytest.mark.parametrize(
    ("payload", "expected_type"),
    [
        ({"category": "FOOD", "meal_type": "LUNCH"}, FoodDetails),
        ({"category": "CAB", "provider_type": "APP", "ride_time": "21:01"}, CabDetails),
        ({"category": "HOTEL", "guest_names": ["Synthetic Person"], "check_in": "2026-10-12", "check_out": "2026-10-13"}, HotelDetails),
        ({"category": "TRAIN", "passenger_names": ["Synthetic Person"], "travel_class": "3A"}, TrainDetails),
    ],
)
def test_category_details_discriminated_union(payload: dict[str, object], expected_type: type) -> None:
    result = TypeAdapter(CategoryDetails).validate_python(payload)
    assert isinstance(result, expected_type)


def test_bill_extraction_preserves_missing_fields_and_uppercases_currency() -> None:
    bill = BillExtraction.model_validate({"currency": "inr", "category": "FOOD", "category_details": {"category": "FOOD"}})
    assert bill.currency == "INR"
    assert bill.total_amount is None
    assert bill.gstin is None


def test_hotel_checkout_must_follow_checkin() -> None:
    with pytest.raises(ValidationError, match="check_out"):
        HotelDetails.model_validate({"check_in": date(2026, 1, 2), "check_out": date(2026, 1, 2)})

