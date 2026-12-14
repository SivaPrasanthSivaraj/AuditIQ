"""Load the trusted context (employees, trips, approvals) of the v2 evaluation claims.

The HISTORY loader only inserts trips that a history claim references. Evaluation claims
need their own trusted trip and approval records so the policy engine can look them up.
Rows come from ``data/eval_v2/{split}/trusted_context.jsonl``: public records that carry
no labels. Inserts are idempotent (ON CONFLICT DO NOTHING) and parameterised.

    python -m scripts.load_eval_context --splits dev test
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from claimguard.db.connection import transaction


def load(path: Path) -> dict[str, int]:
    counts = {"employees": 0, "trips": 0, "participants": 0, "approvals": 0}
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    with transaction() as connection:
        for record in records:
            employee, trip = record["employee"], record["trip"]
            counts["employees"] += connection.execute(
                "INSERT INTO employees (employee_id, employee_name, grade, base_city) VALUES (%s,%s,%s,%s) ON CONFLICT (employee_id) DO NOTHING",
                (employee["employee_id"], employee["employee_name"], employee["grade"], employee["base_city"]),
            ).rowcount
            counts["trips"] += connection.execute(
                """INSERT INTO trips (trip_id, employee_id, trip_kind, origin, destination, travel_start, travel_end, business_purpose, approval_status, approved_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (trip_id) DO NOTHING""",
                (trip["trip_id"], trip["employee_id"], trip["trip_kind"], trip["origin"], trip["destination"], trip["start"], trip["end"], trip["purpose"], trip["approval_status"], trip["approved_at"]),
            ).rowcount
            for participant in trip["participant_ids"]:
                counts["participants"] += connection.execute(
                    "INSERT INTO trip_participants (trip_id, employee_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (trip["trip_id"], participant)
                ).rowcount
            for approval in record["approvals"]:
                counts["approvals"] += connection.execute(
                    """INSERT INTO trusted_approvals (approval_id, approval_type, trip_id, employee_id, approved_by, status, approved_at, approved_limit)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (approval_id) DO NOTHING""",
                    (approval["approval_id"], approval["approval_type"], approval["trip_id"], approval["employee_id"], approval["approved_by"], approval["status"], approval["approved_at"], approval["approved_limit"]),
                ).rowcount
    return counts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--splits", nargs="+", default=["dev", "test"], choices=["dev", "test"])
    parser.add_argument("--root", type=Path, default=Path("data/eval_v2"))
    args = parser.parse_args()
    for split in args.splits:
        print(json.dumps({"split": split, "inserted": load(args.root / split / "trusted_context.jsonl")}, sort_keys=True))


if __name__ == "__main__":
    main()
