"""Predict decisions for an evaluation split. Reads public inputs only.

    python -m scripts.predict --split dev --system regex --out predictions/dev_regex.csv

Systems:
    majority            constant: the most frequent DEV decision and rule (baseline)
    regex               regex extractor (regex-v2) + deterministic policy engine
    llm                 LLM extractor with grounding (+ regex fallback) + the same engine
    oracle_extraction   DEV only: gold extraction + engine. Isolates engine/label errors
                        from extraction errors for the error analysis.

Every system except ``majority`` runs ``ClaimEvaluationService.evaluate_dry_run``: the
transaction is rolled back, so results do not depend on claim order. The trusted context
must be loaded first (``python -m scripts.load_eval_context``).

Outputs: the CSV (claim_id,decision,rule_id) and ``<out stem>_detail.jsonl`` with the reason,
extraction warnings and any extraction error. An extraction failure is reported as
NEEDS_MORE_INFO / R07 with the error recorded; it is never a silent approval.
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import sys
from pathlib import Path

from claimguard.contracts import BillExtraction, ClaimForm
from claimguard.extraction import extract_bill
from claimguard.services.evaluation import ClaimEvaluationService

EVAL_ROOT = Path("data/eval_v2")


def read_claims(split: str, root: Path = EVAL_ROOT) -> list[dict]:
    return [json.loads(line) for line in (root / split / "claims.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


def majority_prediction(root: Path = EVAL_ROOT) -> tuple[str, str]:
    rows = list(csv.DictReader((root / "dev" / "labels.csv").open(encoding="utf-8")))
    decision = collections.Counter(row["decision"] for row in rows).most_common(1)[0][0]
    rule = collections.Counter(row["rule_id"] for row in rows if row["decision"] == decision).most_common(1)[0][0]
    return decision, rule


def gold_extraction(split: str, root: Path = EVAL_ROOT) -> dict[str, BillExtraction]:
    if split != "dev":
        raise SystemExit("oracle_extraction exists for DEV only; TEST gold extraction is private")
    result = {}
    for line in (root / split / "extraction_gold.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        result[record["claim_id"]] = BillExtraction.model_validate(record["gold"])
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", choices=["dev", "test"], required=True)
    parser.add_argument("--system", choices=["majority", "regex", "llm", "oracle_extraction"], required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--policy", type=Path, default=Path("policies/v1.yaml"))
    parser.add_argument("--root", type=Path, default=EVAL_ROOT)
    args = parser.parse_args()

    records = read_claims(args.split, args.root)
    rows, details = [], []
    if args.system == "majority":
        decision, rule = majority_prediction(args.root)
        for record in records:
            claim_id = record["claim_form"]["claim_id"]
            rows.append({"claim_id": claim_id, "decision": decision, "rule_id": rule})
            details.append({"claim_id": claim_id, "decision": decision, "rule_id": rule, "reason": "constant majority baseline"})
    else:
        service = ClaimEvaluationService(args.policy)
        gold = gold_extraction(args.split, args.root) if args.system == "oracle_extraction" else {}
        for record in records:
            claim = ClaimForm.model_validate(record["claim_form"])
            bill_path = Path(record["bill_text_path"])
            error = None
            try:
                bill = gold[claim.claim_id] if args.system == "oracle_extraction" else extract_bill(bill_path, category_hint=claim.category, mode=args.system)
                result = service.evaluate_dry_run(claim, bill, document_bytes=bill_path.read_bytes())
                row = {"claim_id": claim.claim_id, "decision": result.decision.value, "rule_id": result.primary_rule_id}
                detail = {**row, "reason": result.reason, "warnings": result.extraction_warnings}
            except Exception as exc:  # explicit failure, never a silent approval
                error = f"{type(exc).__name__}: {exc}"
                print(f"[predict] {claim.claim_id}: {error}", file=sys.stderr)
                row = {"claim_id": claim.claim_id, "decision": "NEEDS_MORE_INFO", "rule_id": "R07"}
                detail = {**row, "reason": "extraction or evaluation failed", "error": error}
            rows.append(row)
            details.append(detail)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["claim_id", "decision", "rule_id"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    detail_path = args.out.with_name(args.out.stem + "_detail.jsonl")
    detail_path.write_text("".join(json.dumps(d, sort_keys=True, ensure_ascii=False) + "\n" for d in details), encoding="utf-8", newline="\n")
    print(json.dumps({"split": args.split, "system": args.system, "rows": len(rows), "out": str(args.out)}))


if __name__ == "__main__":
    main()
