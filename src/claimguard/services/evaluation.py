"""Atomic Phase 2 claim evaluation workflow."""

from __future__ import annotations

import hashlib
from pathlib import Path

from psycopg.errors import UniqueViolation

from claimguard.contracts import BillExtraction, ClaimForm
from claimguard.db.connection import transaction
from claimguard.db.repository import ClaimRepository
from claimguard.domain import DuplicateEvidence, EvaluationContext
from claimguard.policy_engine import PolicyEngine


class ClaimEvaluationService:
    def __init__(self, policy_path: Path):
        self.engine = PolicyEngine(policy_path)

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
                return existing
            repository.lock_employee_day(claim.employee_id, claim.expense_date)
            employee = repository.employee(claim.employee_id)
            trip = repository.trip(claim.trip_id)
            approvals = repository.approvals(claim.employee_id, claim.trip_id, claim.submitted_at)
            history = repository.history(claim, bill, document_sha256)
            context = EvaluationContext(claim=claim, bill=bill, employee=employee, trip=trip, approvals=approvals, history=history)
            result = self.engine.evaluate(context)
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
                result = self.engine.evaluate(context)
                with connection.transaction():
                    repository.persist_claim_and_decision(claim, bill, result, vendor_id, document_sha256)
            return result

