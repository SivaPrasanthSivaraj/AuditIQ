"""One-time pre-seal repair for the initially generated synthetic GSTIN shape.

Kept as audit evidence for the custodian-found issue. Fresh generation already
uses the corrected shape and does not need this command.
"""

from __future__ import annotations

import csv
import json
import os
import re
from pathlib import Path

from claimguard.generation.records import MASTER_COLUMNS


OLD = re.compile(r"^(?P<state>\d{2})TST(?P<index>\d{7})1Z\d$")


def corrected(value: str) -> str:
    match = OLD.fullmatch(value)
    if not match:
        return value
    index = int(match.group("index"))
    return f"{match.group('state')}TSTAA{index % 10_000:04d}X1Z{index % 10}"


def main() -> None:
    master = Path("data/generated/private/expense_claims.csv")
    with master.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    changed = 0
    for row in rows:
        old = row["vendor_test_gstin"]
        new = corrected(old)
        if new == old:
            continue
        changed += 1
        row["vendor_test_gstin"] = new
        if row["gstin"] == old:
            row["gstin"] = new
        if row["document_truth_json"]:
            truth = json.loads(row["document_truth_json"])
            if truth.get("gstin") == old:
                truth["gstin"] = new
                row["document_truth_json"] = json.dumps(truth, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if row["expected_extraction_json"]:
            extraction = json.loads(row["expected_extraction_json"])
            if extraction.get("gstin") == old:
                extraction["gstin"] = new
                row["expected_extraction_json"] = json.dumps(extraction, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    temporary = master.with_suffix(".csv.repairing")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=MASTER_COLUMNS, lineterminator="\n")
        writer.writeheader(); writer.writerows(rows)
    os.replace(temporary, master)
    print(json.dumps({"rows_repaired": changed}, sort_keys=True))


if __name__ == "__main__":
    main()
