"""Trusted context and deterministic decision contracts for Phase 2."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import Field, model_validator

from claimguard.contracts import (
    BillExtraction,
    ClaimForm,
    Decision,
    EvidenceStatus,
    Grade,
    StrictModel,
)


class RuleStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class TrustedEmployee(StrictModel):
    employee_id: str
    employee_name: str
    grade: Grade
    base_city: str
    manager_id: str | None = None


class TrustedTrip(StrictModel):
    trip_id: str
    employee_id: str
    trip_kind: str
    origin: str
    destination: str
    start: date
    end: date
    purpose: str
    approval_status: str
    approved_at: datetime | None = None
    participant_ids: list[str] = Field(default_factory=list)


class TrustedApproval(StrictModel):
    approval_id: str
    approval_type: str
    trip_id: str
    employee_id: str
    approved_by: str | None = None
    status: str
    approved_at: datetime
    approved_limit: Decimal | None = None


class DuplicateEvidence(StrictModel):
    exact_accepted_claim_id: str | None = None
    identical_document_claim_id: str | None = None
    near_duplicate_claim_ids: list[str] = Field(default_factory=list)
    overlapping_hotel_claim_ids: list[str] = Field(default_factory=list)


class HistoryEvidence(StrictModel):
    available: bool = True
    prior_food_total: Decimal | None = Decimal("0.00")
    prior_food_claim_ids: list[str] = Field(default_factory=list)
    duplicates: DuplicateEvidence = Field(default_factory=DuplicateEvidence)

    @model_validator(mode="after")
    def unavailable_has_no_balance(self) -> "HistoryEvidence":
        if not self.available and self.prior_food_total is not None:
            raise ValueError("unavailable history must not supply a food balance")
        return self


class EvaluationContext(StrictModel):
    claim: ClaimForm
    bill: BillExtraction
    employee: TrustedEmployee | None = None
    trip: TrustedTrip | None = None
    approvals: list[TrustedApproval] = Field(default_factory=list)
    history: HistoryEvidence = Field(default_factory=HistoryEvidence)


class RuleResult(StrictModel):
    rule_id: str
    status: RuleStatus
    decision: Decision | None = None
    reason: str
    actual: str | None = None
    limit: str | None = None
    evidence_claim_ids: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)


class PolicyPassage(StrictModel):
    rule_id: str
    title: str
    text: str
    rank: float | None = None


class DecisionResult(StrictModel):
    claim_id: str
    decision: Decision
    primary_rule_id: str
    reason: str
    policy_version: str
    ownership_status: EvidenceStatus
    rule_results: list[RuleResult]
    missing_evidence: list[str] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)
    cited_rule: PolicyPassage | None = None
    related_passages: list[PolicyPassage] = Field(default_factory=list)

