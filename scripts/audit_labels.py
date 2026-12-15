"""Human audit of the LLM-annotated TEST labels.

Three steps, run in order by the person doing the audit (never by the system under test):

    python -m scripts.audit_labels sample
        Draws a seeded random sample of claim ids and writes audit_sample.txt plus
        audit_sheet.md (just those claims, same format as review_sheet.md, no labels).

    (the auditor labels audit_sheet.md by hand into audit_human.csv:
     claim_id,decision,rule_id,note   -- before looking at labels.csv)

    python -m scripts.audit_labels compare
        Compares audit_human.csv with labels.csv, prints the agreement and writes every
        disagreement to labels_audit.csv for the auditor to resolve from the written policy.

The sample is a function of the seed and the claim ids only, so it can be reproduced and
cannot be chosen after seeing any prediction.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from pathlib import Path

DEFAULT_DIR = Path("data/eval_v2/test")
DEFAULT_SEED = 20261215
DEFAULT_SIZE = 15
SECTION = re.compile(r"^## \d+\. (CLM-[0-9A-Z]+)", re.MULTILINE)
DECISIONS = {"APPROVE", "REJECT", "NEEDS_MORE_INFO"}


def claim_ids(sheet_text: str) -> list[str]:
    return SECTION.findall(sheet_text)


def draw_sample(ids: list[str], size: int, seed: int) -> list[str]:
    if size > len(ids):
        raise ValueError(f"sample size {size} exceeds {len(ids)} claims")
    return sorted(random.Random(seed).sample(sorted(ids), size))


def sheet_for(sheet_text: str, wanted: set[str]) -> str:
    parts = SECTION.split(sheet_text)  # [preamble, id1, body1, id2, body2, ...]
    header = parts[0].replace("Review sheet: TEST claims", "Audit sheet: sampled TEST claims").rstrip()
    sections = [f"## {i}. {cid}{body.rstrip()}" for i, (cid, body) in
                enumerate(zip(parts[1::2], parts[2::2], strict=True), start=1) if cid in wanted]
    return header + "\n\n" + "\n\n".join(sections) + "\n"


def read_labels(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    labels: dict[str, dict[str, str]] = {}
    for row in rows:
        claim = row["claim_id"].strip()
        if claim in labels:
            raise ValueError(f"{path}: duplicate claim_id {claim}")
        if row["decision"].strip() not in DECISIONS:
            raise ValueError(f"{path}: {claim} has invalid decision {row['decision']!r}")
        labels[claim] = {k: (row.get(k) or "").strip() for k in ("decision", "rule_id", "note")}
    return labels


def compare(llm: dict[str, dict[str, str]], human: dict[str, dict[str, str]]) -> tuple[dict[str, int], list[dict[str, str]]]:
    missing = sorted(set(human) - set(llm))
    if missing:
        raise ValueError(f"audited claims missing from labels.csv: {missing}")
    same_decision = same_rule = 0
    diffs: list[dict[str, str]] = []
    for claim in sorted(human):
        a, b = llm[claim], human[claim]
        decision_ok = a["decision"] == b["decision"]
        rule_ok = decision_ok and a["rule_id"] == b["rule_id"]
        same_decision += decision_ok
        same_rule += rule_ok
        if not rule_ok:
            diffs.append({"claim_id": claim, "llm_decision": a["decision"], "llm_rule": a["rule_id"],
                          "human_decision": b["decision"], "human_rule": b["rule_id"],
                          "resolved_decision": "", "resolved_rule": "", "resolution_note": ""})
    return {"audited": len(human), "decision_agree": same_decision, "decision_and_rule_agree": same_rule}, diffs


def agreement_text(stats: dict[str, int]) -> str:
    n = stats["audited"]
    return f"{stats['decision_agree']} of {n} on the decision, {stats['decision_and_rule_agree']} of {n} on decision and rule"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("sample", "compare"))
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE)
    args = parser.parse_args()
    directory = args.dir

    if args.step == "sample":
        sheet_text = (directory / "review_sheet.md").read_text(encoding="utf-8")
        sample = draw_sample(claim_ids(sheet_text), args.size, args.seed)
        (directory / "audit_sample.txt").write_text("\n".join(sample) + "\n", encoding="utf-8")
        (directory / "audit_sheet.md").write_text(sheet_for(sheet_text, set(sample)), encoding="utf-8")
        print(f"seed={args.seed} size={len(sample)} -> audit_sample.txt, audit_sheet.md")
        print("Now label audit_sheet.md by hand into audit_human.csv BEFORE opening labels.csv.")
        return

    stats, diffs = compare(read_labels(directory / "labels.csv"), read_labels(directory / "audit_human.csv"))
    out = directory / "labels_audit.csv"
    fields = ["claim_id", "llm_decision", "llm_rule", "human_decision", "human_rule",
              "resolved_decision", "resolved_rule", "resolution_note"]
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(diffs)
    n = stats["audited"]
    summary = {**stats, "seed": args.seed, "text": agreement_text(stats)}
    (directory / "audit_summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(f"audited={n} decision agreement={stats['decision_agree']}/{n} "
          f"decision+rule agreement={stats['decision_and_rule_agree']}/{n}")
    print(f"{len(diffs)} disagreement(s) written to {out}; resolve each from the written policy and fill the resolved_* columns.")


if __name__ == "__main__":
    main()
