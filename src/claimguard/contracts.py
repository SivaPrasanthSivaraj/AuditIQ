"""Typed interfaces frozen for ClaimGuard Phase 1.

These models describe runtime-visible inputs and policy configuration. Generator-only
metadata is deliberately kept in :mod:`claimguard.generation.records`.
"""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Category(StrEnum):
    FOOD = "FOOD"
    CAB = "CAB"
    HOTEL = "HOTEL"
    TRAIN = "TRAIN"


class Grade(StrEnum):
    G1 = "G1"
    G2 = "G2"
    G3 = "G3"


class DatasetSplit(StrEnum):
    HISTORY = "HISTORY"
    DEV = "DEV"
    TEST = "TEST"


class Decision(StrEnum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    NEEDS_MORE_INFO = "NEEDS_MORE_INFO"


class PaymentMethod(StrEnum):
    CASH = "CASH"
    CARD = "CARD"
    UPI = "UPI"
    COMPANY = "COMPANY"


class EvidenceStatus(StrEnum):
    SUFFICIENT = "SUFFICIENT"
    INSUFFICIENT = "INSUFFICIENT"
    CONTRADICTORY = "CONTRADICTORY"
    NOT_APPLICABLE = "NOT_APPLICABLE"


Money = Annotated[Decimal, Field(gt=Decimal("0"), max_digits=12, decimal_places=2)]


class SubmittedEvidence(StrictModel):
    type: Literal["PAYMENT_RECEIPT", "BOOKING_CONFIRMATION", "MANAGER_NOTE"]
    reference: str
    payer_name: str | None = None
    amount: Decimal | None = None
    paid_at: datetime | None = None
    vendor_name: str | None = None
    source: Literal["EMPLOYEE_ATTACHMENT"] = "EMPLOYEE_ATTACHMENT"


class ClaimForm(StrictModel):
    claim_id: str
    employee_id: str
    grade: Grade
    trip_id: str
    business_purpose: str
    travel_start: date
    travel_end: date
    category: Category
    claimed_amount: Money
    expense_date: date
    submitted_at: datetime
    payment_method_declared: PaymentMethod
    self_declaration: bool
    approval_reference: str | None = None
    group_participant_ids: list[str] = Field(default_factory=list)
    supporting_evidence: list[SubmittedEvidence] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_dates(self) -> "ClaimForm":
        if self.travel_end < self.travel_start:
            raise ValueError("travel_end must not precede travel_start")
        if self.submitted_at.utcoffset() is None:
            raise ValueError("submitted_at must include a UTC offset")
        return self


class LineItem(StrictModel):
    description: str
    amount: Decimal


class FoodDetails(StrictModel):
    category: Literal[Category.FOOD] = Category.FOOD
    meal_type: Literal["BREAKFAST", "LUNCH", "DINNER"] | None = None


class CabDetails(StrictModel):
    category: Literal[Category.CAB] = Category.CAB
    ride_id: str | None = None
    provider_type: Literal["APP", "LOCAL"]
    rider_name: str | None = None
    pickup: str | None = None
    drop: str | None = None
    pickup_city: str | None = None
    drop_city: str | None = None
    distance_km: Decimal | None = None
    ride_time: time | None = None


class HotelDetails(StrictModel):
    category: Literal[Category.HOTEL] = Category.HOTEL
    guest_names: list[str] = Field(default_factory=list)
    booking_reference: str | None = None
    check_in: date | None = None
    check_out: date | None = None
    room_total_incl_tax: Decimal | None = None
    personal_charges: Decimal = Decimal("0.00")

    @model_validator(mode="after")
    def validate_stay(self) -> "HotelDetails":
        if self.check_in and self.check_out and self.check_out <= self.check_in:
            raise ValueError("hotel check_out must be after check_in")
        return self


class TrainDetails(StrictModel):
    category: Literal[Category.TRAIN] = Category.TRAIN
    passenger_names: list[str] = Field(default_factory=list)
    booking_reference: str | None = None
    origin: str | None = None
    destination: str | None = None
    journey_date: date | None = None
    travel_class: Literal["2S", "SL", "CC", "3E", "3A", "2A", "EC", "1A"] | None = None
    booking_status: Literal["CONFIRMED", "CANCELLED", "WAITLISTED"] | None = None
    refunded_amount: Decimal | None = None


CategoryDetails = Annotated[
    FoodDetails | CabDetails | HotelDetails | TrainDetails,
    Field(discriminator="category"),
]


class FieldEvidence(StrictModel):
    page: int = Field(ge=1)
    quote: str


class BillExtraction(StrictModel):
    vendor_name: str | None = None
    invoice_number: str | None = None
    bill_date: date | None = None
    bill_time: time | None = None
    category: Category | None = None
    bill_city: str | None = None
    customer_name: str | None = None
    gstin: str | None = None
    currency: str | None = None
    subtotal: Decimal | None = None
    tax_amount: Decimal | None = None
    total_amount: Decimal | None = None
    payment_method: PaymentMethod | None = None
    line_items: list[LineItem] = Field(default_factory=list)
    category_details: CategoryDetails | None = None
    field_evidence: dict[str, FieldEvidence] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)

    @field_validator("currency")
    @classmethod
    def uppercase_currency(cls, value: str | None) -> str | None:
        return value.upper() if value else None


class FailureAction(StrictModel):
    decision: Decision


class RuleDefinition(StrictModel):
    id: str = Field(pattern=r"^R\d{2}$")
    title: str
    description: str
    version: str
    effective_from: date
    categories: list[Category] | Literal["ALL"]
    priority: int = Field(ge=0)
    handler: str
    params: dict[str, object] = Field(default_factory=dict)
    failure_actions: dict[str, Decision] = Field(default_factory=dict)
    enabled: bool = True
    mandatory: bool = True


class PolicyDefinition(StrictModel):
    version: str
    effective_from: date
    timezone: Literal["Asia/Kolkata"]
    currency: Literal["INR"]
    reject_priority: list[str]
    needs_info_priority: list[str]
    rules: list[RuleDefinition]

    @model_validator(mode="after")
    def validate_policy(self) -> "PolicyDefinition":
        ids = [rule.id for rule in self.rules]
        if len(ids) != len(set(ids)):
            raise ValueError("policy rule IDs must be unique")
        if "R00" not in ids:
            raise ValueError("policy must define the approval rule R00")
        known = set(ids)
        for listed in (*self.reject_priority, *self.needs_info_priority):
            if listed not in known:
                raise ValueError(f"priority list references undefined rule {listed}")
        for rule in self.rules:
            if rule.version != self.version or rule.effective_from != self.effective_from:
                raise ValueError(f"{rule.id} version/effective date differs from policy")
        return self

