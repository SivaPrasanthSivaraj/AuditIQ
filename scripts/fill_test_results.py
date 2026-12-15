"""Fill the numeric ``TODO-FILL:<system>.<metric>`` markers from the committed TEST reports.

    python -m scripts.fill_test_results            # README.md and docs/evaluation.md
    python -m scripts.fill_test_results --dry-run  # show what would change

Source of every number: ``reports/test_<system>.json`` (written by ``scripts/score.py``) and,
for the label audit, ``data/eval_v2/test/audit_summary.json`` (written by ``audit_labels compare``).
Nothing is computed or rounded here beyond formatting to three decimals. Markers whose source
file is missing are left in place, and the script lists them.

Markers: ``<system>.acc`` ``.dr`` ``.f1`` ``.far`` for majority | regex | llm; ``n``; ``audit``.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from scripts.check_placeholders import MARKER, find_markers

SYSTEMS = ("majority", "regex", "llm")
TARGETS = (Path("README.md"), Path("docs/evaluation.md"))


def values(reports: Path = Path("reports"), audit: Path = Path("data/eval_v2/test/audit_summary.json")) -> dict[str, str]:
    result: dict[str, str] = {}
    for system in SYSTEMS:
        path = reports / f"test_{system}.json"
        if not path.exists():
            continue
        report = json.loads(path.read_text(encoding="utf-8"))
        low, high = report["accuracy_ci95"]
        result[f"{system}.acc"] = f"{report['accuracy']:.3f} ({low:.3f}–{high:.3f})"
        result[f"{system}.dr"] = f"{report['decision_and_rule_accuracy']:.3f}"
        result[f"{system}.f1"] = f"{report['macro_f1']:.3f}"
        result[f"{system}.far"] = f"{report['false_approval_rate']:.3f} ({report['false_approvals']}/{report['should_not_approve']})"
        result["n"] = str(report["n"])
    if audit.exists():
        result["audit"] = json.loads(audit.read_text(encoding="utf-8"))["text"]
    return result


def apply(text: str, filled: dict[str, str]) -> str:
    """Replace each whole marker whose key has a value; other markers stay."""

    def replace(match: re.Match) -> str:
        key = match.group(0).partition(":")[2]
        return filled.get(key, match.group(0))

    return MARKER.sub(replace, text)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    filled = values()
    if not filled:
        raise SystemExit("no reports/test_*.json found: run scripts.run_test_once first")
    for target in TARGETS:
        before = target.read_text(encoding="utf-8")
        after = apply(before, filled)
        print(f"{target}: {'would change' if args.dry_run else 'updated'}" if before != after else f"{target}: nothing to fill")
        if not args.dry_run and before != after:
            target.write_text(after, encoding="utf-8", newline="\n")
    for relative, number, marker in find_markers():
        print(f"still to do by hand: {relative}:{number} {marker}")


if __name__ == "__main__":
    main()
