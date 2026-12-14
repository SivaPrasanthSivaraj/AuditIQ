"""Evaluate one claim through the Phase 2 transactional service."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from claimguard.contracts import ClaimForm
from claimguard.extraction import extract_bill
from claimguard.services.evaluation import ClaimEvaluationService


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--claim", required=True, type=Path, help="Runtime ClaimForm JSON")
    parser.add_argument("--bill", required=True, type=Path, help="Bill TXT or text-based PDF")
    parser.add_argument("--policy", type=Path, default=Path("policies/v1.yaml"))
    parser.add_argument("--vendor-id", default=None)
    args = parser.parse_args()
    claim = ClaimForm.model_validate_json(args.claim.read_text(encoding="utf-8"))
    bill = extract_bill(args.bill, category_hint=claim.category)
    service = ClaimEvaluationService(args.policy)
    result = service.evaluate_and_persist(
        claim,
        bill,
        vendor_id=args.vendor_id,
        document_bytes=args.bill.read_bytes(),
    )
    print(result.model_dump_json(indent=2))


if __name__ == "__main__":
    main()

