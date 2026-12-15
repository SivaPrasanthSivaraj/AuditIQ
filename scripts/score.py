"""Score a predictions file against labels. Pure metrics: imports no engine or extraction code.

    python -m scripts.score --pred predictions/dev_regex.csv --labels data/eval_v2/dev/labels.csv --out reports/dev_regex

This is the only script that may read ``data/eval_v2/test/labels.csv``.

Reported: decision accuracy (with a 95% Wilson interval), decision-and-rule accuracy,
macro-F1, per-class precision/recall, the confusion matrix, the false-approval rate
(claims that should not be approved but were), and breakdowns per category and per bill
style when ``claims.jsonl`` / ``bill_styles.csv`` sit next to the labels.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
from pathlib import Path

CLASSES = ["APPROVE", "REJECT", "NEEDS_MORE_INFO"]


HEX64 = re.compile(r"\b[0-9a-fA-F]{64}\b")


def verify_seal(labels_path: Path, seal_path: Path) -> dict:
    """Check the SHA-256 recorded in SEAL.md against labels.csv, and that the labels cover every claim.

    The hash is accepted over the raw bytes or over the bytes with CRLF turned into LF, because
    git stores LF while a Windows checkout may hold CRLF. Returns counts and the matching form;
    never returns label content. Raises ``SystemExit`` on any mismatch.
    """

    if not seal_path.exists():
        raise SystemExit(f"seal file missing: {seal_path}")
    seal_text = seal_path.read_text(encoding="utf-8")
    lines_with_name = [line for line in seal_text.splitlines() if labels_path.name in line and HEX64.search(line)]
    recorded = {m.group(0).lower() for line in (lines_with_name or [seal_text]) for m in HEX64.finditer(line)}
    if not recorded:
        raise SystemExit(f"no SHA-256 found in {seal_path}")
    raw = labels_path.read_bytes()
    forms = {"raw": hashlib.sha256(raw).hexdigest(), "lf-normalised": hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()}
    matched = next((name for name, digest in forms.items() if digest in recorded), None)
    if matched is None:
        raise SystemExit(f"SEAL MISMATCH: {labels_path} does not hash to the value in {seal_path}")
    labelled = set(read_csv(labels_path))
    claims_path = labels_path.parent / "claims.jsonl"
    claimed = {json.loads(line)["claim_form"]["claim_id"] for line in claims_path.read_text(encoding="utf-8").splitlines() if line.strip()}
    if labelled != claimed:
        raise SystemExit(f"labels do not cover the claims: {len(labelled & claimed)} of {len(claimed)} claims labelled, {len(labelled - claimed)} unknown ids")
    return {"seal": str(seal_path), "hash_form": matched, "sha256": forms[matched], "labels": len(labelled)}


def wilson(correct: int, n: int, z: float = 1.96) -> list[float]:
    if n == 0:
        return [0.0, 0.0]
    p = correct / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


def read_csv(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["claim_id"]: row for row in csv.DictReader(handle)}


def prf(tp: int, fp: int, fn: int) -> dict[str, float]:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4)}


def accuracy_by(groups: dict[str, list[bool]]) -> dict[str, dict]:
    return {key: {"n": len(values), "accuracy": round(sum(values) / len(values), 4)} for key, values in sorted(groups.items())}


def score(pred: dict[str, dict[str, str]], labels: dict[str, dict[str, str]], categories: dict[str, str], styles: dict[str, str]) -> dict:
    missing = sorted(set(labels) - set(pred))
    extra = sorted(set(pred) - set(labels))
    if missing or extra:
        raise SystemExit(f"prediction ids do not match labels: missing={missing[:5]} extra={extra[:5]}")
    ids = sorted(labels)
    n = len(ids)
    matrix = {truth: {guess: 0 for guess in CLASSES} for truth in CLASSES}
    correct = both = 0
    by_category: dict[str, list[bool]] = {}
    by_style: dict[str, list[bool]] = {}
    errors = []
    for claim_id in ids:
        truth, guess = labels[claim_id]["decision"], pred[claim_id]["decision"]
        matrix[truth][guess] += 1
        ok = truth == guess
        correct += ok
        both += ok and labels[claim_id]["rule_id"] == pred[claim_id]["rule_id"]
        by_category.setdefault(categories.get(claim_id, "UNKNOWN"), []).append(ok)
        by_style.setdefault(styles.get(claim_id, "UNKNOWN"), []).append(ok)
        if not ok or labels[claim_id]["rule_id"] != pred[claim_id]["rule_id"]:
            errors.append({"claim_id": claim_id, "label": [truth, labels[claim_id]["rule_id"]], "predicted": [guess, pred[claim_id]["rule_id"]], "note": labels[claim_id].get("note", "")})
    per_class = {}
    for cls in CLASSES:
        tp = matrix[cls][cls]
        fp = sum(matrix[other][cls] for other in CLASSES if other != cls)
        fn = sum(matrix[cls][other] for other in CLASSES if other != cls)
        per_class[cls] = {**prf(tp, fp, fn), "support": sum(matrix[cls].values())}
    not_approve = sum(sum(matrix[cls].values()) for cls in CLASSES if cls != "APPROVE")
    false_approvals = sum(matrix[cls]["APPROVE"] for cls in CLASSES if cls != "APPROVE")
    return {
        "n": n,
        "accuracy": round(correct / n, 4),
        "accuracy_ci95": wilson(correct, n),
        "decision_and_rule_accuracy": round(both / n, 4),
        "macro_f1": round(sum(item["f1"] for item in per_class.values()) / len(CLASSES), 4),
        "false_approval_rate": round(false_approvals / not_approve, 4) if not_approve else 0.0,
        "false_approvals": false_approvals,
        "should_not_approve": not_approve,
        "per_class": per_class,
        "confusion_matrix": matrix,
        "by_category": accuracy_by(by_category),
        "by_bill_style": accuracy_by(by_style),
        "errors": errors,
    }


def markdown(name: str, report: dict) -> str:
    lines = [f"### {name}", "", f"n = {report['n']}", "", "| metric | value |", "|---|---|",
             f"| decision accuracy | {report['accuracy']:.3f} (95% CI {report['accuracy_ci95'][0]:.3f} to {report['accuracy_ci95'][1]:.3f}) |",
             f"| decision and rule accuracy | {report['decision_and_rule_accuracy']:.3f} |", f"| macro-F1 | {report['macro_f1']:.3f} |",
             f"| false-approval rate | {report['false_approval_rate']:.3f} ({report['false_approvals']} of {report['should_not_approve']} claims that should not be approved) |", "",
             "| class | precision | recall | F1 | support |", "|---|---|---|---|---|"]
    for cls, item in report["per_class"].items():
        lines.append(f"| {cls} | {item['precision']:.3f} | {item['recall']:.3f} | {item['f1']:.3f} | {item['support']} |")
    lines += ["", "Confusion matrix (rows = label, columns = prediction)", "", "| label \\ predicted | " + " | ".join(CLASSES) + " |", "|---|" + "---|" * len(CLASSES)]
    for truth in CLASSES:
        lines.append(f"| {truth} | " + " | ".join(str(report["confusion_matrix"][truth][guess]) for guess in CLASSES) + " |")
    for title, key in (("Accuracy by category", "by_category"), ("Accuracy by bill style", "by_bill_style")):
        lines += ["", title, "", "| group | n | accuracy |", "|---|---|---|"]
        lines += [f"| {group} | {item['n']} | {item['accuracy']:.3f} |" for group, item in report[key].items()]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pred", type=Path)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--out", type=Path, help="output stem; writes <stem>.json and <stem>.md")
    parser.add_argument("--seal", type=Path, help="SEAL.md; when given, the labels hash is verified before scoring")
    parser.add_argument("--verify-only", action="store_true", help="verify --seal against --labels and exit (no scoring)")
    args = parser.parse_args()
    if args.seal:
        print(json.dumps(verify_seal(args.labels, args.seal)))
    if args.verify_only:
        if not args.seal:
            parser.error("--verify-only needs --seal")
        sys.exit(0)
    if not args.pred or not args.out:
        parser.error("--pred and --out are required unless --verify-only")
    split_dir = args.labels.parent
    categories: dict[str, str] = {}
    claims_path = split_dir / "claims.jsonl"
    if claims_path.exists():
        for line in claims_path.read_text(encoding="utf-8").splitlines():
            form = json.loads(line)["claim_form"]
            categories[form["claim_id"]] = form["category"]
    styles = {cid: row["bill_style"] for cid, row in read_csv(split_dir / "bill_styles.csv").items()} if (split_dir / "bill_styles.csv").exists() else {}
    report = score(read_csv(args.pred), read_csv(args.labels), categories, styles)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_suffix(".json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    args.out.with_suffix(".md").write_text(markdown(args.out.name, report), encoding="utf-8", newline="\n")
    print(json.dumps({k: report[k] for k in ("n", "accuracy", "accuracy_ci95", "decision_and_rule_accuracy", "macro_f1", "false_approval_rate")}))


if __name__ == "__main__":
    main()
