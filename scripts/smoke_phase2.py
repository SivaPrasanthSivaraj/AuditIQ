"""Evaluate the first public DEV claim without opening DEV/TEST label files."""

from __future__ import annotations

import json
from pathlib import Path

from claimguard.contracts import ClaimForm
from claimguard.extraction import extract_bill
from claimguard.services.evaluation import ClaimEvaluationService


def main() -> None:
    claims_path = Path("data/generated/dev/claims.jsonl")
    first = json.loads(claims_path.read_text(encoding="utf-8").splitlines()[0])
    claim = ClaimForm.model_validate(first["claim_form"])
    bill_path = Path(first["bill_pdf_path"])
    bill = extract_bill(bill_path, claim.category)
    result = ClaimEvaluationService(Path("policies/v1.yaml")).evaluate_and_persist(
        claim,
        bill,
        document_bytes=bill_path.read_bytes(),
    )
    print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()

