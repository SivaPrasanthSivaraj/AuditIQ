"""DEV-only error analysis: for every wrong prediction, show what extraction got wrong.

    python -m scripts.error_analysis --pred predictions/dev_regex.csv --out reports/dev_regex_errors.md

Compares the extracted bill fields (re-run with the same extractor mode) with the DEV gold
extraction and the DEV label, and puts each error in one bucket:

* rule gap: the engine is wrong even on the gold extraction (``--oracle`` predictions), so the
  error is a policy/engine limitation, not an extraction one;
* ungrounded: the extractor reported an ``UNGROUNDED_*`` or ``AMBIGUOUS_TOTAL`` warning;
* extraction: otherwise, and some field differs from gold (the bill was misread, or the field is
  not present in the bill text at all, e.g. a city that a prose style omits).

DEV only: it refuses to read TEST. Labels there are the generator's intent, not a human's.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from claimguard.contracts import BillExtraction, Category
from claimguard.extraction import extract_bill

EVAL = Path("data/eval_v2/dev")
FIELDS = ["total_amount", "subtotal", "tax_amount", "bill_date", "bill_time", "vendor_name", "customer_name", "invoice_number", "bill_city", "payment_method", "gstin"]


def category_fields(bill: BillExtraction) -> dict:
    details = bill.category_details.model_dump(mode="json") if bill.category_details else {}
    return {f"details.{key}": value for key, value in details.items()}


def flat(bill: BillExtraction) -> dict:
    data = {field: getattr(bill, field) for field in FIELDS}
    data = {key: (str(value) if value is not None else None) for key, value in data.items()}
    data.update({key: json.dumps(value, sort_keys=True) if value is not None else None for key, value in category_fields(bill).items()})
    return data


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pred", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", default="regex", choices=["regex", "llm", "auto"])
    parser.add_argument("--oracle", type=Path, default=Path("predictions/dev_oracle_extraction.csv"), help="gold-extraction predictions: if these are wrong too, the error is a rule gap")
    args = parser.parse_args()
    labels = {r["claim_id"]: r for r in csv.DictReader((EVAL / "labels.csv").open(encoding="utf-8"))}
    preds = {r["claim_id"]: r for r in csv.DictReader(args.pred.open(encoding="utf-8"))}
    oracle = {r["claim_id"]: r for r in csv.DictReader(args.oracle.open(encoding="utf-8"))}
    detail = {}
    detail_path = args.pred.with_name(args.pred.stem + "_detail.jsonl")
    for line in detail_path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        detail[record["claim_id"]] = record
    gold = {json.loads(line)["claim_id"]: BillExtraction.model_validate(json.loads(line)["gold"]) for line in (EVAL / "extraction_gold.jsonl").read_text(encoding="utf-8").splitlines()}
    claims = {json.loads(line)["claim_form"]["claim_id"]: json.loads(line) for line in (EVAL / "claims.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()}
    styles = {r["claim_id"]: r["bill_style"] for r in csv.DictReader((EVAL / "bill_styles.csv").open(encoding="utf-8"))}
    rows, buckets = [], {"extraction": 0, "ungrounded": 0, "rule gap": 0, "unexplained": 0}
    for claim_id, label in labels.items():
        pred = preds[claim_id]
        if (pred["decision"], pred["rule_id"]) == (label["decision"], label["rule_id"]):
            continue
        claim = claims[claim_id]
        category = claim["claim_form"]["category"]
        bill = extract_bill(Path(claim["bill_text_path"]), Category(category), mode=args.mode)
        got, want = flat(bill), flat(gold[claim_id])
        diffs = {key: (want[key], got.get(key)) for key in want if want[key] != got.get(key)}
        warnings = detail[claim_id].get("warnings", [])
        if (oracle[claim_id]["decision"], oracle[claim_id]["rule_id"]) != (label["decision"], label["rule_id"]):
            bucket = "rule gap"
        elif any(w.startswith(("UNGROUNDED", "AMBIGUOUS")) for w in warnings):
            bucket = "ungrounded"
        elif diffs:
            bucket = "extraction"
        else:
            bucket = "unexplained"  # engine right on gold, no compared field differs: look at the claim by hand
        buckets[bucket] += 1
        rows.append((claim_id, category, styles.get(claim_id, ""), label, pred, bucket, diffs, warnings))
    lines = [f"### Error analysis: {args.pred.name}", "", f"{len(rows)} of {len(labels)} DEV claims differ from the label (decision or rule).", ""]
    lines += ["| bucket | errors |", "|---|---|", *[f"| {k} | {v} |" for k, v in buckets.items()], ""]
    lines += ["| claim | category | style | label | predicted | bucket | fields that differ from gold (gold -> extracted) |", "|---|---|---|---|---|---|---|"]
    for claim_id, category, style, label, pred, bucket, diffs, warnings in rows:
        text = "; ".join(f"{k}: {a} -> {b}" for k, (a, b) in diffs.items()) or "none"
        text = (text[:240] + "...") if len(text) > 240 else text
        lines.append(f"| {claim_id} | {category} | {style} | {label['decision']}/{label['rule_id']} ({label['note']}) | {pred['decision']}/{pred['rule_id']} | {bucket} | {text.replace('|', '/')} |")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"errors": len(rows), **buckets}))


if __name__ == "__main__":
    main()
