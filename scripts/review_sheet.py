"""Write one markdown file per split for a human reviewer to label from.

    python -m scripts.review_sheet --split test

For each claim it prints the claim form, the bill text and the trusted facts a finance
reviewer would look up (employee grade, trip record, trusted approvals, prior accepted
meal total for the day, accepted history bills with the same vendor/invoice/date/amount,
overlapping hotel stays). It contains no labels and no generator metadata.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def build(root: Path, split: str) -> str:
    claims = _jsonl(root / split / "claims.jsonl")
    context = {item["claim_id"]: item for item in _jsonl(root / split / "review_context.jsonl")}
    out = [f"# Review sheet: {split.upper()} claims", "",
           "Label each claim in `labels.csv` with columns `claim_id,decision,rule_id,note` using only this sheet and `policies/reimbursement_policy_v1.md`.",
           "Decision is APPROVE, REJECT or NEEDS_MORE_INFO; rule_id is the rule you rely on (R00 for APPROVE).", ""]
    for number, record in enumerate(claims, start=1):
        form = record["claim_form"]
        ctx = context[form["claim_id"]]
        bill = Path(record["bill_text_path"]).read_text(encoding="utf-8")
        trip = ctx["trip"]
        out += [f"## {number}. {form['claim_id']}  ({form['category']})", "", "**Claim form**", "",
                f"- employee: {form['employee_id']}, grade on form: {form['grade']}", f"- trip: {form['trip_id']}, travel {form['travel_start']} to {form['travel_end']}",
                f"- business purpose (as written by employee): {form['business_purpose']}", f"- claimed amount: INR {form['claimed_amount']}, expense date: {form['expense_date']}",
                f"- submitted at: {form['submitted_at']}, payment declared: {form['payment_method_declared']}, self-declaration: {form['self_declaration']}",
                f"- approval reference: {form['approval_reference']}", f"- group participants: {', '.join(form['group_participant_ids']) or 'none'}",
                f"- supporting evidence: {json.dumps(form['supporting_evidence'], sort_keys=True) if form['supporting_evidence'] else 'none'}", "",
                "**Bill text**", "", "```text", bill.rstrip("\n"), "```", "", "**Trusted facts (internal records)**", "",
                f"- employee name: {ctx['employee']['name']}, grade: {ctx['employee']['grade']}, base city: {ctx['employee']['base_city']}",
                f"- trip record: {trip['trip_kind']} {trip['origin']} to {trip['destination']}, {trip['start']} to {trip['end']}, purpose \"{trip['purpose']}\", approval status {trip['approval_status']}, participants {', '.join(trip['participant_ids'])}",
                f"- trusted approvals: {json.dumps(ctx['trusted_approvals'], sort_keys=True) if ctx['trusted_approvals'] else 'none'}"]
        if form["category"] == "FOOD":
            prior = ctx["prior_accepted_food_same_day"]
            out.append(f"- accepted FOOD already on this employee-day: INR {prior['total']} ({', '.join(prior['claim_ids']) or 'none'})")
        out.append(f"- accepted earlier bill with same vendor, invoice, date and amount: {ctx['accepted_history_bill_with_same_vendor_invoice_date_amount'] or 'none'}")
        if form["category"] == "HOTEL":
            out.append(f"- accepted hotel stays of this employee overlapping the stay: {', '.join(ctx['overlapping_accepted_hotel_stays']) or 'none'}")
        out += ["", "---", ""]
    return "\n".join(out) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["dev", "test"], required=True)
    parser.add_argument("--root", type=Path, default=Path("data/eval_v2"))
    args = parser.parse_args()
    target = args.root / args.split / "review_sheet.md"
    target.write_text(build(args.root, args.split), encoding="utf-8", newline="\n")
    print(f"wrote {target}")


if __name__ == "__main__":
    main()
