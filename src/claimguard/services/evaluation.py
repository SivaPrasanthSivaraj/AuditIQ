"""Atomic Phase 2 claim evaluation workflow."""

from __future__ import annotations

import hashlib
from pathlib import Path

from psycopg.errors import UniqueViolation

from claimguard.contracts import BillExtraction, ClaimForm
from claimguard.db.connection import transaction
from claimguard.db.repository import ClaimRepository
from claimguard.domain import DecisionResult, EvaluationContext
from claimguard.policy_engine import PolicyEngine
from claimguard.retrieval import PolicyRetriever


class _DryRunRollback(Exception):
    """Raised inside the transaction so that a dry run always rolls back."""


class ClaimEvaluationService:
    def __init__(self, policy_path: Path):
        self.engine = PolicyEngine(policy_path)

    @staticmethod
    def _context(repository: ClaimRepository, claim: ClaimForm, bill: BillExtraction, document_sha256: str | None) -> EvaluationContext:
        employee = repository.employee(claim.employee_id)
        trip = repository.trip(claim.trip_id)
        approvals = repository.approvals(claim.employee_id, claim.trip_id, claim.submitted_at)
        history = repository.history(claim, bill, document_sha256)
        return EvaluationContext(claim=claim, bill=bill, employee=employee, trip=trip, approvals=approvals, history=history)

    @staticmethod
    def _with_policy_text(connection, result: DecisionResult, category: str | None) -> DecisionResult:
        """Attach the cited rule's exact text and up to three related passages (full-text retrieval).

        The rule text is explanation and audit context only; the decision itself is already fixed
        by the deterministic engine. When ``policy_rules`` has no rows for this version (the policy
        was not loaded) the result is returned unchanged.
        """

        retriever = PolicyRetriever(connection)
        cited = retriever.rule(result.primary_rule_id, result.policy_version)
        if cited is None:
            return result
        query = " ".join([result.reason, *result.missing_evidence])
        related = retriever.related(query, result.policy_version, category=category, exclude=(result.primary_rule_id,))
        return result.model_copy(update={"cited_rule": cited, "related_passages": related})

    def evaluate_and_persist(
        self,
        claim: ClaimForm,
        bill: BillExtraction,
        *,
        vendor_id: str | None = None,
        document_bytes: bytes | None = None,
    ):
        document_sha256 = hashlib.sha256(document_bytes).hexdigest() if document_bytes is not None else None
        with transaction() as connection:
            repository = ClaimRepository(connection)
            existing = repository.existing_decision(claim.claim_id)
            if existing is not None:
                return self._with_policy_text(connection, existing, claim.category.value)
            repository.lock_employee_day(claim.employee_id, claim.expense_date)
            context = self._context(repository, claim, bill, document_sha256)
            result = self._with_policy_text(connection, self.engine.evaluate(context), claim.category.value)
            try:
                with connection.transaction():
                    repository.persist_claim_and_decision(claim, bill, result, vendor_id, document_sha256)
            except UniqueViolation:
                # The savepoint rolls back every attempted write. Re-read the
                # global accepted registry and deterministically re-evaluate.
                history = repository.history(claim, bill, document_sha256)
                if not history.duplicates.exact_accepted_claim_id:
                    raise
                context = context.model_copy(update={"history": history})
                result = self._with_policy_text(connection, self.engine.evaluate(context), claim.category.value)
                with connection.transaction():
                    repository.persist_claim_and_decision(claim, bill, result, vendor_id, document_sha256)
            return result

    def evaluate_dry_run(
        self,
        claim: ClaimForm,
        bill: BillExtraction,
        *,
        vendor_id: str | None = None,
        document_bytes: bytes | None = None,
    ):
        """Same decision as ``evaluate_and_persist`` but nothing is written.

        The transaction is always rolled back, so a prediction run is repeatable and
        independent of the order of claims (earlier predictions never become history).
        ``vendor_id`` is accepted for signature parity and unused: no row is written.
        """

        document_sha256 = hashlib.sha256(document_bytes).hexdigest() if document_bytes is not None else None
        outcome = []
        try:
            with transaction() as connection:
                repository = ClaimRepository(connection)
                outcome.append(self.engine.evaluate(self._context(repository, claim, bill, document_sha256)))
                raise _DryRunRollback
        except _DryRunRollback:
            pass
        return outcome[0]
