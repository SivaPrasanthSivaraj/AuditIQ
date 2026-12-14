"""Print aggregate generated counts without reading or displaying TEST labels."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path


def main() -> None:
    master = Path("data/generated/private/expense_claims.csv")
    split = Counter(); history_categories = Counter(); history_status = Counter()
    evaluation_categories = Counter(); employees: dict[str, str] = {}; trips: dict[str, tuple[str, str]] = {}; vendors: dict[str, str] = {}
    with master.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            split[row["dataset_split"]] += 1
            employees.setdefault(row["employee_id"], row["employee_grade"])
            trips.setdefault(row["trip_id"], (row["trip_kind"], row["trip_approval_status"]))
            vendors.setdefault(row["vendor_id"], row["vendor_category"])
            if row["dataset_split"] == "HISTORY":
                history_categories[row["form_category"]] += 1
                history_status[row["history_status"]] += 1
            else:
                evaluation_categories[row["form_category"]] += 1
    result = {
        "master_rows": sum(split.values()), "splits": dict(sorted(split.items())),
        "unique_employees_referenced": len(employees), "employee_grades": dict(sorted(Counter(employees.values()).items())),
        "unique_trips_referenced": len(trips), "trip_kinds": dict(sorted(Counter(value[0] for value in trips.values()).items())),
        "trip_approval_statuses": dict(sorted(Counter(value[1] for value in trips.values()).items())),
        "unique_vendors_referenced": len(vendors), "vendor_categories": dict(sorted(Counter(vendors.values()).items())),
        "history_categories": dict(sorted(history_categories.items())), "history_statuses": dict(sorted(history_status.items())),
        "evaluation_categories": dict(sorted(evaluation_categories.items())),
        "text_documents": len(list(Path("data/generated").glob("*/bills/*.txt"))),
        "pdf_documents": len(list(Path("data/generated").glob("*/bills/*.pdf"))),
    }
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
