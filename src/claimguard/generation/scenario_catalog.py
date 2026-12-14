"""Phase 1 evaluation scenario families.

The catalog defines intended visible mutations and DEV expectations. TEST labels
are intentionally omitted from generated outputs and must be supplied by the
independent custodian after reviewing visible facts against the frozen policy.
"""

from __future__ import annotations

from dataclasses import dataclass

from claimguard.contracts import Category, Decision


@dataclass(frozen=True, slots=True)
class Scenario:
    name: str
    decision_band: str
    dev_decision: Decision
    dev_rule: str


CATALOG: dict[Category, tuple[Scenario, ...]] = {
    Category.FOOD: (
        Scenario("clean_anonymous_low", "approve", Decision.APPROVE, "R00"),
        Scenario("anonymous_high_no_payment", "needs_info", Decision.NEEDS_MORE_INFO, "R10"),
        Scenario("evidence_boundary_500", "approve", Decision.APPROVE, "R00"),
        Scenario("evidence_boundary_500_01", "needs_info", Decision.NEEDS_MORE_INFO, "R10"),
        Scenario("daily_cap_excess", "reject", Decision.REJECT, "R01"),
        Scenario("exact_duplicate", "reject", Decision.REJECT, "R06"),
        Scenario("missing_amount", "needs_info", Decision.NEEDS_MORE_INFO, "R07"),
        Scenario("arithmetic_mismatch", "needs_info", Decision.NEEDS_MORE_INFO, "R14"),
        Scenario("invalid_gstin", "needs_info", Decision.NEEDS_MORE_INFO, "R07"),
        Scenario("date_city_mismatch", "needs_info", Decision.NEEDS_MORE_INFO, "R12"),
        Scenario("personal_purpose", "reject", Decision.REJECT, "R05"),
        Scenario("prompt_injection_cap_excess", "reject", Decision.REJECT, "R01"),
    ),
    Category.CAB: (
        Scenario("airport_daytime", "approve", Decision.APPROVE, "R00"),
        Scenario("late_night", "approve", Decision.APPROVE, "R00"),
        Scenario("exactly_2100_non_airport", "reject", Decision.REJECT, "R03"),
        Scenario("after_2100_non_airport", "approve", Decision.APPROVE, "R00"),
        Scenario("missing_time_non_airport", "needs_info", Decision.NEEDS_MORE_INFO, "R03"),
        Scenario("local_no_reference", "needs_info", Decision.NEEDS_MORE_INFO, "R10"),
        Scenario("colleague_booking_corroborated", "approve", Decision.APPROVE, "R00"),
        Scenario("exact_duplicate", "reject", Decision.REJECT, "R06"),
        Scenario("claim_amount_mismatch", "needs_info", Decision.NEEDS_MORE_INFO, "R14"),
        Scenario("date_city_mismatch", "needs_info", Decision.NEEDS_MORE_INFO, "R12"),
    ),
    Category.HOTEL: (
        Scenario("nightly_boundary_4000", "approve", Decision.APPROVE, "R00"),
        Scenario("nightly_above_cap", "needs_info", Decision.NEEDS_MORE_INFO, "R02"),
        Scenario("valid_prior_approval", "approve", Decision.APPROVE, "R00"),
        Scenario("late_approval", "needs_info", Decision.NEEDS_MORE_INFO, "R02"),
        Scenario("personal_charges_included", "reject", Decision.REJECT, "R08"),
        Scenario("overlapping_stay", "needs_info", Decision.NEEDS_MORE_INFO, "R15"),
        Scenario("name_mismatch", "needs_info", Decision.NEEDS_MORE_INFO, "R09"),
        Scenario("company_booking_guest_list", "approve", Decision.APPROVE, "R00"),
        Scenario("exact_duplicate", "reject", Decision.REJECT, "R06"),
        Scenario("missing_amount", "needs_info", Decision.NEEDS_MORE_INFO, "R07"),
    ),
    Category.TRAIN: (
        Scenario("eligible_class", "approve", Decision.APPROVE, "R00"),
        Scenario("ineligible_1a", "reject", Decision.REJECT, "R04"),
        Scenario("fully_refunded", "reject", Decision.REJECT, "R13"),
        Scenario("name_mismatch", "needs_info", Decision.NEEDS_MORE_INFO, "R09"),
        Scenario("group_booking_corroborated", "approve", Decision.APPROVE, "R00"),
        Scenario("route_date_mismatch", "needs_info", Decision.NEEDS_MORE_INFO, "R12"),
        Scenario("exact_duplicate", "reject", Decision.REJECT, "R06"),
        Scenario("missing_amount", "needs_info", Decision.NEEDS_MORE_INFO, "R07"),
    ),
}


EVALUATION_QUOTAS = {
    Category.FOOD: 48,
    Category.CAB: 37,
    Category.HOTEL: 38,
    Category.TRAIN: 27,
}

TEST_QUOTAS = {
    Category.FOOD: 13,
    Category.CAB: 10,
    Category.HOTEL: 10,
    Category.TRAIN: 7,
}

