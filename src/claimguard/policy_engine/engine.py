"""Policy loading, mandatory-rule execution, and deterministic precedence."""

from __future__ import annotations

from pathlib import Path

from claimguard.contracts import Decision, EvidenceStatus
from claimguard.domain import DecisionResult, EvaluationContext, RuleResult, RuleStatus
from claimguard.policy import load_policy
from claimguard.policy_engine.handlers import HANDLERS


class PolicyEngine:
    def __init__(self, policy_path: Path):
        self.policy = load_policy(policy_path)

    def evaluate(self, context: EvaluationContext) -> DecisionResult:
        results: dict[str, RuleResult] = {}
        for rule in self.policy.rules:
            if rule.id == "R00":
                continue
            handler = HANDLERS.get(rule.handler)
            if handler is None:
                raise ValueError(f"no deterministic handler registered for {rule.id}: {rule.handler}")
            results[rule.id] = handler(context, rule.params)

        rejecting = {rule_id for rule_id, result in results.items() if result.decision == Decision.REJECT}
        clarifying = {rule_id for rule_id, result in results.items() if result.decision == Decision.NEEDS_MORE_INFO}
        if rejecting:
            primary = self._first_priority(rejecting, self.policy.reject_priority)
            decision = Decision.REJECT
            results["R00"] = RuleResult(rule_id="R00", status=RuleStatus.NOT_APPLICABLE, reason="Approval rule is unavailable because a reliable rejection applies.")
        elif clarifying:
            primary = self._first_priority(clarifying, self.policy.needs_info_priority)
            decision = Decision.NEEDS_MORE_INFO
            results["R00"] = RuleResult(rule_id="R00", status=RuleStatus.UNKNOWN, decision=Decision.NEEDS_MORE_INFO, reason="Approval remains unresolved because material evidence is missing.")
        else:
            primary = "R00"
            decision = Decision.APPROVE
            results["R00"] = RuleResult(rule_id="R00", status=RuleStatus.PASS, decision=Decision.APPROVE, reason="All mandatory applicable v1 rules passed or were not applicable.")

        primary_result = results[primary]
        ordered = [results[rule.id] for rule in self.policy.rules]
        missing = list(dict.fromkeys(item for result in ordered for item in result.missing_evidence))
        ownership_result = results["R09"]
        ownership_status = EvidenceStatus.SUFFICIENT
        if ownership_result.status == RuleStatus.NOT_APPLICABLE:
            ownership_status = EvidenceStatus.NOT_APPLICABLE
        elif ownership_result.status == RuleStatus.UNKNOWN:
            ownership_status = EvidenceStatus.INSUFFICIENT
        elif ownership_result.status == RuleStatus.FAIL:
            ownership_status = EvidenceStatus.CONTRADICTORY
        return DecisionResult(
            claim_id=context.claim.claim_id,
            decision=decision,
            primary_rule_id=primary,
            reason=primary_result.reason,
            policy_version=self.policy.version,
            ownership_status=ownership_status,
            rule_results=ordered,
            missing_evidence=missing,
            extraction_warnings=context.bill.warnings,
        )

    @staticmethod
    def _first_priority(candidates: set[str], configured: list[str]) -> str:
        for rule_id in configured:
            if rule_id in candidates:
                return rule_id
        return sorted(candidates)[0]
