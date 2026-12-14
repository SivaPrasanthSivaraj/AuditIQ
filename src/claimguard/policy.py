"""Safe loading and validation for the Phase 1 policy contract."""

from pathlib import Path

import yaml

from claimguard.contracts import PolicyDefinition


ALLOWED_HANDLERS = {
    "approve_when_clear",
    "cumulative_daily_cap",
    "hotel_nightly_cap",
    "cab_eligibility",
    "train_class_eligibility",
    "business_context",
    "exact_duplicate",
    "required_fields",
    "personal_charges",
    "ownership",
    "anonymous_evidence_threshold",
    "group_claim",
    "trip_alignment",
    "refund_net_amount",
    "arithmetic_reconciliation",
    "near_duplicate_review",
}


def load_policy(path: Path) -> PolicyDefinition:
    """Load YAML with ``safe_load`` and reject unknown handler names."""

    with path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle)
    policy = PolicyDefinition.model_validate(raw)
    unknown = {rule.handler for rule in policy.rules} - ALLOWED_HANDLERS
    if unknown:
        raise ValueError(f"unsupported policy handlers: {sorted(unknown)}")
    return policy

