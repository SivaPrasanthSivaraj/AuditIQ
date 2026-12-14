"""Whitelisted deterministic handlers for policy v1.

Each handler consumes only typed visible/trusted context. No handler executes
YAML content, performs SQL, calls an LLM, or reads evaluator labels.
"""

from __future__ import annotations

from datetime import time
from decimal import Decimal
from typing import Callable

from claimguard.contracts import (
    CabDetails,
    Category,
    Decision,
    HotelDetails,
    TrainDetails,
)
from claimguard.domain import EvaluationContext, RuleResult, RuleStatus
from claimguard.extraction.normalization import normalized_token, valid_gstin


Handler = Callable[[EvaluationContext, dict[str, object]], RuleResult]


def _na(rule_id: str) -> RuleResult:
    return RuleResult(rule_id=rule_id, status=RuleStatus.NOT_APPLICABLE, reason="Rule is not applicable to this claim category.")


def _pass(rule_id: str, reason: str, **kwargs) -> RuleResult:
    return RuleResult(rule_id=rule_id, status=RuleStatus.PASS, reason=reason, **kwargs)


def _fail(rule_id: str, decision: Decision, reason: str, **kwargs) -> RuleResult:
    status = RuleStatus.FAIL if decision == Decision.REJECT else RuleStatus.UNKNOWN
    return RuleResult(rule_id=rule_id, status=status, decision=decision, reason=reason, **kwargs)


def cumulative_daily_cap(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    if context.claim.category != Category.FOOD:
        return _na("R01")
    limit = Decimal(str(params["limit"]))
    if not context.history.available:
        return _fail("R01", Decision.NEEDS_MORE_INFO, "Historical meal balance is unavailable.", missing_evidence=["historical meal balance"])
    if context.bill.total_amount is None or context.history.prior_food_total is None:
        return _fail("R01", Decision.NEEDS_MORE_INFO, "Current or prior meal amount is unresolved.", missing_evidence=["unambiguous meal amount"])
    actual = context.history.prior_food_total + context.bill.total_amount
    evidence = context.history.prior_food_claim_ids
    if actual > limit:
        return _fail("R01", Decision.REJECT, f"Prior accepted meals plus this claim total INR {actual:.2f}, exceeding INR {limit:.2f}.", actual=f"{actual:.2f}", limit=f"{limit:.2f}", evidence_claim_ids=evidence)
    return _pass("R01", f"Daily accepted meal total including this claim is INR {actual:.2f}, within INR {limit:.2f}.", actual=f"{actual:.2f}", limit=f"{limit:.2f}", evidence_claim_ids=evidence)


def hotel_nightly_cap(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    if context.claim.category != Category.HOTEL:
        return _na("R02")
    details = context.bill.category_details
    if not isinstance(details, HotelDetails) or not details.check_in or not details.check_out:
        return _fail("R02", Decision.NEEDS_MORE_INFO, "Hotel stay dates are required to calculate nights.", missing_evidence=["hotel check-in and check-out"])
    nights = (details.check_out - details.check_in).days
    room_total = details.room_total_incl_tax or context.bill.total_amount
    if nights <= 0 or room_total is None:
        return _fail("R02", Decision.NEEDS_MORE_INFO, "Hotel nights or room-only total is unresolved.", missing_evidence=["valid stay dates", "room-only total including tax"])
    nightly = (room_total / nights).quantize(Decimal("0.01"))
    limit = Decimal(str(params["nightly_limit"]))
    if nightly <= limit:
        return _pass("R02", f"Hotel nightly room cost is INR {nightly:.2f}, within INR {limit:.2f}.", actual=f"{nightly:.2f}", limit=f"{limit:.2f}")
    relevant = [approval for approval in context.approvals if approval.approval_type == "HOTEL_OVER_LIMIT" and approval.trip_id == context.claim.trip_id and approval.employee_id == context.claim.employee_id]
    denied = any(approval.status == "DENIED" for approval in relevant)
    if denied:
        return _fail("R02", Decision.REJECT, "The trusted hotel over-limit approval was denied.", actual=f"{nightly:.2f}", limit=f"{limit:.2f}")
    valid = any(
        approval.status == "APPROVED" and approval.approved_at.date() < details.check_in
        and approval.approved_limit is not None and approval.approved_limit >= nightly
        for approval in relevant
    )
    if valid:
        return _pass("R02", f"Prior trusted approval covers the INR {nightly:.2f} nightly rate.", actual=f"{nightly:.2f}", limit=f"{limit:.2f}")
    return _fail("R02", Decision.NEEDS_MORE_INFO, f"Nightly room cost INR {nightly:.2f} exceeds INR {limit:.2f} without a covering prior approval.", actual=f"{nightly:.2f}", limit=f"{limit:.2f}", missing_evidence=["trusted prior hotel over-limit approval"])


def cab_eligibility(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    if context.claim.category != Category.CAB:
        return _na("R03")
    details = context.bill.category_details
    ride_time = context.bill.bill_time
    pickup = drop = ""
    if isinstance(details, CabDetails):
        ride_time = details.ride_time or ride_time
        pickup = details.pickup or ""
        drop = details.drop or ""
    airport = "AIRPORT" in f"{pickup} {drop}".upper()
    if airport:
        return _pass("R03", "The documented route is airport-related.")
    if ride_time is None:
        return _fail("R03", Decision.NEEDS_MORE_INFO, "Non-airport cab start time is missing.", missing_evidence=["cab start time"])
    threshold = time.fromisoformat(str(params["late_after"]))
    if ride_time > threshold:
        return _pass("R03", f"Cab service started at {ride_time.strftime('%H:%M')}, strictly after 21:00.")
    return _fail("R03", Decision.REJECT, f"Non-airport cab service started at {ride_time.strftime('%H:%M')}, not strictly after 21:00.", actual=ride_time.strftime("%H:%M"), limit=threshold.strftime("%H:%M"))


def train_class_eligibility(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    if context.claim.category != Category.TRAIN:
        return _na("R04")
    details = context.bill.category_details
    if context.employee is None or not isinstance(details, TrainDetails) or not details.travel_class:
        return _fail("R04", Decision.NEEDS_MORE_INFO, "Trusted employee grade or train class is missing.", missing_evidence=["trusted employee grade", "travel class"])
    allowed = {str(value) for value in params[context.employee.grade.value]}
    if details.travel_class in allowed:
        return _pass("R04", f"Class {details.travel_class} is permitted for grade {context.employee.grade.value}.")
    return _fail("R04", Decision.REJECT, f"Class {details.travel_class} is not permitted for grade {context.employee.grade.value}.", actual=details.travel_class, limit=", ".join(sorted(allowed)))


def business_context(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    trip = context.trip
    purpose = context.claim.business_purpose.strip().lower()
    if any(word in purpose for word in ("personal", "holiday", "vacation")):
        return _fail("R05", Decision.REJECT, "The declared purpose is explicitly personal.")
    if trip is None or trip.employee_id != context.claim.employee_id:
        return _fail("R05", Decision.NEEDS_MORE_INFO, "Trusted trip or local authorisation is unavailable or mismatched.", missing_evidence=["matching trusted business authorisation"])
    if trip.approval_status == "DENIED":
        return _fail("R05", Decision.REJECT, "The trusted business authorisation was denied.")
    if trip.approval_status != "APPROVED":
        return _fail("R05", Decision.NEEDS_MORE_INFO, "The trusted business authorisation is not approved.", missing_evidence=["approved business authorisation"])
    return _pass("R05", "A matching trusted business authorisation is approved.")


def exact_duplicate(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    duplicate = context.history.duplicates
    claim_id = duplicate.exact_accepted_claim_id or duplicate.identical_document_claim_id
    if claim_id:
        return _fail("R06", Decision.REJECT, f"The bill matches previously accepted claim {claim_id}.", evidence_claim_ids=[claim_id])
    return _pass("R06", "No previously accepted exact bill match was found.")


def required_fields(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    bill = context.bill
    missing: list[str] = []
    if not bill.vendor_name: missing.append("vendor name")
    if not bill.bill_date: missing.append("bill/service date")
    if bill.total_amount is None: missing.append("unambiguous total amount")
    if bill.category is None: missing.append("bill category")
    if not bill.currency: missing.append("currency")
    if context.employee is None: missing.append("trusted employee identity")
    if missing:
        return _fail("R07", Decision.NEEDS_MORE_INFO, "Required bill or trusted fields are missing.", missing_evidence=missing)
    if bill.currency != str(params["currency"]):
        return _fail("R07", Decision.NEEDS_MORE_INFO, f"Currency {bill.currency} is unsupported.", actual=bill.currency, limit=str(params["currency"]), missing_evidence=["INR-denominated bill"])
    if bill.total_amount <= 0:
        return _fail("R07", Decision.NEEDS_MORE_INFO, "Bill total must be positive.")
    if bill.gstin and not valid_gstin(bill.gstin):
        return _fail("R07", Decision.NEEDS_MORE_INFO, "The displayed GSTIN has invalid syntax.", missing_evidence=["corrected GSTIN or bill"])
    return _pass("R07", "Required common fields are present and syntactically valid.")


def personal_charges(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    details = context.bill.category_details
    personal = details.personal_charges if isinstance(details, HotelDetails) else Decimal("0.00")
    prohibited_item = any(any(word in item.description.lower() for word in ("minibar", "alcohol", "personal shopping")) for item in context.bill.line_items)
    if personal > 0 or prohibited_item:
        return _fail("R08", Decision.REJECT, "The claimed bill includes an explicitly identified personal charge.", actual=f"{personal:.2f}")
    return _pass("R08", "No explicitly identified personal charges are included.")


def ownership(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    bill = context.bill
    employee = context.employee
    if employee is None:
        return _fail("R09", Decision.NEEDS_MORE_INFO, "Trusted employee identity is unavailable.", missing_evidence=["trusted employee identity"])
    displayed_names: list[str] = []
    if bill.customer_name:
        displayed_names.append(bill.customer_name)
    if isinstance(bill.category_details, HotelDetails):
        displayed_names.extend(bill.category_details.guest_names)
    if isinstance(bill.category_details, TrainDetails):
        displayed_names.extend(bill.category_details.passenger_names)
    if isinstance(bill.category_details, CabDetails) and bill.category_details.rider_name:
        displayed_names.append(bill.category_details.rider_name)
    displayed = {normalized_token(name) for name in displayed_names if normalized_token(name)}
    expected = normalized_token(employee.employee_name)
    if not displayed:
        if context.claim.category in {Category.HOTEL, Category.TRAIN}:
            return _fail("R09", Decision.NEEDS_MORE_INFO, "Traveller name or corroborating booking is missing.", missing_evidence=["traveller/guest identity"])
        return _pass("R09", "No contradictory named owner is displayed; anonymous-receipt evidence is evaluated under R10.")
    if expected in displayed:
        return _pass("R09", "Displayed traveller identity matches the trusted employee name.")
    participant_ids = set(context.claim.group_participant_ids)
    if (
        context.trip is not None
        and participant_ids
        and participant_ids <= set(context.trip.participant_ids)
        and context.claim.supporting_evidence
    ):
        return _pass("R09", "Trusted group membership and claimant-linked evidence corroborate the booking.")
    return _fail("R09", Decision.NEEDS_MORE_INFO, "Displayed ownership does not match the trusted employee without corroboration.", missing_evidence=["claimant-linked booking or authorised group evidence"])


def anonymous_evidence_threshold(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    if context.claim.category not in {Category.FOOD, Category.CAB}:
        return _na("R10")
    bill = context.bill
    details = bill.category_details
    named = bool(bill.customer_name or (isinstance(details, CabDetails) and details.rider_name))
    if named:
        return _pass("R10", "The receipt is named; ownership is evaluated under R09.")
    if bill.total_amount is None:
        return _fail("R10", Decision.NEEDS_MORE_INFO, "Receipt value is unresolved.", missing_evidence=["unambiguous total amount"])
    has_corroboration = bool(context.claim.supporting_evidence)
    if isinstance(details, CabDetails) and details.provider_type == "LOCAL" and not (details.ride_id or bill.invoice_number) and not has_corroboration:
        return _fail("R10", Decision.NEEDS_MORE_INFO, "Local cab receipt has no reference or corroborating evidence.", missing_evidence=["payment receipt or authorised exception"])
    limit = Decimal(str(params["inclusive_limit"]))
    if bill.total_amount <= limit and context.claim.self_declaration:
        return _pass("R10", f"Anonymous receipt is INR {bill.total_amount:.2f}, within the INR {limit:.2f} declaration threshold.", actual=f"{bill.total_amount:.2f}", limit=f"{limit:.2f}")
    if has_corroboration:
        return _pass("R10", "Claimant-linked supporting evidence accompanies the anonymous receipt.")
    return _fail("R10", Decision.NEEDS_MORE_INFO, f"Anonymous receipt exceeds INR {limit:.2f} without claimant-linked evidence.", actual=f"{bill.total_amount:.2f}", limit=f"{limit:.2f}", missing_evidence=["claimant-linked payment or booking evidence"])


def group_claim(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    group = context.claim.group_participant_ids
    if len(group) <= 1:
        return _na("R11")
    if context.trip is None:
        return _fail("R11", Decision.NEEDS_MORE_INFO, "Trusted group authorisation is unavailable.", missing_evidence=["trusted trip participants"])
    unauthorised = sorted(set(group) - set(context.trip.participant_ids))
    if unauthorised:
        return _fail("R11", Decision.REJECT, "The claim includes participant IDs absent from the trusted authorisation.")
    if not context.claim.supporting_evidence:
        return _fail("R11", Decision.NEEDS_MORE_INFO, "Group payer evidence is missing.", missing_evidence=["claimant payment evidence"])
    return _pass("R11", "Group participants are authorised and claimant payment evidence is present.")


def trip_alignment(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    trip = context.trip
    bill = context.bill
    if trip is None:
        return _fail("R12", Decision.NEEDS_MORE_INFO, "Trusted trip context is unavailable.", missing_evidence=["trusted trip context"])
    service_date = bill.bill_date
    if isinstance(bill.category_details, TrainDetails):
        service_date = bill.category_details.journey_date or service_date
        route_matches = {normalized_token(bill.category_details.origin), normalized_token(bill.category_details.destination)} == {normalized_token(trip.origin), normalized_token(trip.destination)}
        if bill.category_details.origin and bill.category_details.destination and not route_matches:
            return _fail("R12", Decision.NEEDS_MORE_INFO, "Train route does not match the authorised trip route.", missing_evidence=["route reconciliation"])
    if isinstance(bill.category_details, HotelDetails) and bill.category_details.check_in and bill.category_details.check_out:
        if bill.category_details.check_in < trip.start or bill.category_details.check_out > trip.end:
            return _fail("R12", Decision.NEEDS_MORE_INFO, "Hotel stay is outside the authorised trip interval.", missing_evidence=["stay/trip date reconciliation"])
        return _pass("R12", "Hotel stay interval fits the authorised trip.")
    if service_date is None or not (trip.start <= service_date <= trip.end):
        return _fail("R12", Decision.NEEDS_MORE_INFO, "Service date is missing or outside the authorised interval.", missing_evidence=["service-date reconciliation"])
    if context.claim.category in {Category.FOOD, Category.CAB} and bill.bill_city and normalized_token(bill.bill_city) != normalized_token(trip.destination):
        return _fail("R12", Decision.NEEDS_MORE_INFO, "Service city does not match the authorised destination.", missing_evidence=["service-city reconciliation"])
    return _pass("R12", "Service date, city, stay, or route fits the trusted authorisation.")


def refund_net_amount(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    if context.claim.category not in {Category.TRAIN, Category.CAB, Category.HOTEL}:
        return _na("R13")
    details = context.bill.category_details
    if isinstance(details, TrainDetails):
        refund = details.refunded_amount or Decimal("0.00")
        if details.booking_status == "CANCELLED" and context.bill.total_amount is not None and refund >= context.bill.total_amount:
            return _fail("R13", Decision.REJECT, "The cancelled train cost was fully refunded.", actual=f"{refund:.2f}")
        if refund > 0 and context.bill.total_amount is not None and context.claim.claimed_amount > context.bill.total_amount - refund:
            return _fail("R13", Decision.REJECT, "Claimed amount exceeds the documented cost net of refund.", actual=f"{context.claim.claimed_amount:.2f}", limit=f"{context.bill.total_amount - refund:.2f}")
    return _pass("R13", "No documented refund or cancellation makes the claimed cost ineligible.")


def arithmetic_reconciliation(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    bill = context.bill
    tolerance = Decimal(str(params["tolerance"]))
    if bill.total_amount is None:
        return _fail("R14", Decision.NEEDS_MORE_INFO, "Bill total is unavailable for reconciliation.", missing_evidence=["unambiguous total"])
    if bill.subtotal is not None and bill.tax_amount is not None and abs((bill.subtotal + bill.tax_amount) - bill.total_amount) > tolerance:
        return _fail("R14", Decision.NEEDS_MORE_INFO, "Visible subtotal and tax do not reconcile to the visible total.", actual=f"{bill.subtotal + bill.tax_amount:.2f}", limit=f"{bill.total_amount:.2f}")
    if abs(context.claim.claimed_amount - bill.total_amount) > tolerance:
        return _fail("R14", Decision.NEEDS_MORE_INFO, "Claimed amount does not equal the documented bill total.", actual=f"{context.claim.claimed_amount:.2f}", limit=f"{bill.total_amount:.2f}")
    return _pass("R14", "Visible arithmetic and claimed amount reconcile within INR 0.01.")


def near_duplicate_review(context: EvaluationContext, params: dict[str, object]) -> RuleResult:
    evidence = context.history.duplicates
    candidates = list(dict.fromkeys(evidence.near_duplicate_claim_ids + evidence.overlapping_hotel_claim_ids))
    if candidates:
        return _fail("R15", Decision.NEEDS_MORE_INFO, "A near-duplicate or overlapping hotel stay requires review.", evidence_claim_ids=candidates, missing_evidence=["duplicate/overlap resolution"])
    return _pass("R15", "No unresolved near-duplicate or hotel overlap candidate was supplied.")


HANDLERS: dict[str, Handler] = {
    "cumulative_daily_cap": cumulative_daily_cap,
    "hotel_nightly_cap": hotel_nightly_cap,
    "cab_eligibility": cab_eligibility,
    "train_class_eligibility": train_class_eligibility,
    "business_context": business_context,
    "exact_duplicate": exact_duplicate,
    "required_fields": required_fields,
    "personal_charges": personal_charges,
    "ownership": ownership,
    "anonymous_evidence_threshold": anonymous_evidence_threshold,
    "group_claim": group_claim,
    "trip_alignment": trip_alignment,
    "refund_net_amount": refund_net_amount,
    "arithmetic_reconciliation": arithmetic_reconciliation,
    "near_duplicate_review": near_duplicate_review,
}

