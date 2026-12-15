"""EXPLAIN (ANALYZE, BUFFERS) evidence for the queries the system runs, with and without their index.

    python -m scripts.query_plans --out reports/query_plans.md

Needs the HISTORY table loaded (50,000 claims). The queries are the committed files in
``sql/queries/`` run with real parameters taken from the database. "Without index" plans are produced
inside a transaction that drops the index (or, for primary-key indexes that cannot be dropped, turns
index and bitmap scans off) and is rolled back, so nothing is changed. Timings are from the machine
that ran this script (a laptop, PostgreSQL 17 in Docker); compare the plan shapes and the buffer
counts, not the milliseconds. Also lists ``pg_stat_user_indexes`` scan counts: an index with 0 scans
is used by no query.
"""

from __future__ import annotations

import argparse
import platform
from datetime import datetime, timezone
from pathlib import Path

import psycopg

QUERY_DIR = Path("sql/queries")
NO_INDEX_SCANS = ("SET LOCAL enable_indexscan = off", "SET LOCAL enable_bitmapscan = off", "SET LOCAL enable_indexonlyscan = off")


def explain(connection, sql: str, params: dict, prepare: tuple[str, ...] = ()) -> list[str]:
    connection.execute("BEGIN")
    try:
        for statement in prepare:
            connection.execute(statement)
        rows = connection.execute("EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, TIMING OFF) " + sql, params).fetchall()
    finally:
        connection.execute("ROLLBACK")
    return [row[0] for row in rows]


def summary(plan: list[str]) -> str:
    execution = next((line.strip() for line in plan if line.strip().startswith("Execution Time")), "")
    nodes = [line.strip().split("  (")[0].lstrip("-> ").strip() for line in plan if "Scan" in line]
    buffers = next((line.strip() for line in plan if line.strip().startswith("Buffers:")), "")
    return f"{execution}; {buffers}; scans: {' / '.join(nodes[:3])}"


def block(title: str, plan: list[str]) -> str:
    return f"**{title}**\n\n```\n" + "\n".join(plan) + "\n```\n"


def parameters(connection) -> dict:
    food = connection.execute(
        "SELECT employee_id, expense_date FROM claims WHERE category = 'FOOD' GROUP BY employee_id, expense_date ORDER BY count(*) DESC, employee_id, expense_date LIMIT 1"
    ).fetchone()
    hotel = connection.execute(
        "SELECT c.employee_id, (b.validated_extraction #>> '{category_details,check_in}')::date, (b.validated_extraction #>> '{category_details,check_out}')::date "
        "FROM claims c JOIN bills b USING (claim_id) JOIN claim_status_events s ON s.claim_id = c.claim_id AND s.status IN ('APPROVED','REIMBURSED') "
        "WHERE c.category = 'HOTEL' AND b.validated_extraction #>> '{category_details,check_in}' IS NOT NULL ORDER BY c.claim_id LIMIT 1"
    ).fetchone()
    key = connection.execute("SELECT canonical_key, document_sha256 FROM accepted_bill_registry ORDER BY canonical_key LIMIT 1").fetchone()
    return {"food": food, "hotel": hotel, "key": key}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=Path("reports/query_plans.md"))
    args = parser.parse_args()
    import os

    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as connection:
        counts = {t: connection.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("claims", "bills", "claim_status_events", "accepted_bill_registry")}
        found = parameters(connection)
        as_of = datetime(2027, 1, 1, tzinfo=timezone.utc)
        sections: list[str] = []

        employee, day = found["food"]
        q1 = (QUERY_DIR / "daily_food_total.sql").read_text(encoding="utf-8")
        p1 = {"as_of": as_of, "employee_id": employee, "expense_date": day, "claim_id": "CLM-NEW"}
        with_index = explain(connection, q1, p1)
        no_claims_idx = explain(connection, q1, p1, ("DROP INDEX idx_claims_employee_date_category",))
        no_status_idx = explain(connection, q1, p1, ("DROP INDEX idx_status_latest",))
        sections += ["## 1. Daily meal total per employee (`sql/queries/daily_food_total.sql`)", "",
                     f"Parameters: employee `{employee}`, day `{day}` (the employee-day with the most FOOD claims in HISTORY).", "",
                     block("With the committed indexes", with_index), block("Without `idx_claims_employee_date_category`", no_claims_idx),
                     block("Without `idx_status_latest`", no_status_idx)]
        summary1 = [("with indexes", with_index), ("without idx_claims_employee_date_category", no_claims_idx), ("without idx_status_latest", no_status_idx)]

        canonical_key, sha = found["key"]
        q2 = (QUERY_DIR / "exact_duplicate.sql").read_text(encoding="utf-8")
        p2_key = {"canonical_key": canonical_key, "document_sha256": None}
        p2_both = {"canonical_key": canonical_key, "document_sha256": sha}
        dup_with = explain(connection, q2, p2_key)
        dup_without = explain(connection, q2, p2_key, NO_INDEX_SCANS)
        dup_both = explain(connection, q2, p2_both)
        sections += ["## 2. Duplicate bill check (`sql/queries/exact_duplicate.sql`)", "",
                     "`canonical_key` is the primary key of `accepted_bill_registry` (a hash of vendor, invoice number, date and amount), so the unique constraint is also the lookup index. Primary-key indexes cannot be dropped, so the \"without\" plan turns index and bitmap scans off.", "",
                     block("Key lookup only (document hash null), primary key", dup_with), block("Same query, index and bitmap scans off", dup_without),
                     block("Key and document hash both given (what the service sends)", dup_both)]
        summary2 = [("primary key", dup_with), ("scans off", dup_without), ("key + document hash", dup_both)]

        employee_h, check_in, check_out = found["hotel"]
        q3 = (QUERY_DIR / "hotel_overlap.sql").read_text(encoding="utf-8")
        p3 = {"as_of": as_of, "employee_id": employee_h, "claim_id": "CLM-NEW", "check_in": check_in, "check_out": check_out}
        h_with = explain(connection, q3, p3)
        h_without = explain(connection, q3, p3, ("DROP INDEX idx_claims_employee_date_category",))
        sections += ["## 3. Hotel stay overlap (`sql/queries/hotel_overlap.sql`)", "", f"Parameters: employee `{employee_h}`, stay `{check_in}` to `{check_out}`.", "",
                     block("With the committed indexes", h_with), block("Without `idx_claims_employee_date_category`", h_without)]
        summary3 = [("with indexes", h_with), ("without idx_claims_employee_date_category", h_without)]

        usage = connection.execute(
            "SELECT relname, indexrelname, idx_scan, pg_size_pretty(pg_relation_size(indexrelid)) FROM pg_stat_user_indexes WHERE schemaname = 'public' ORDER BY idx_scan DESC, indexrelname"
        ).fetchall()

    head = [
        "# Query plans (EXPLAIN ANALYZE on the 50,000-row HISTORY table)", "",
        f"Generated by `python -m scripts.query_plans` on {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC, {platform.platform()}, PostgreSQL via `psycopg`. "
        f"Row counts: {', '.join(f'{k} {v:,}' for k, v in counts.items())}. Plans use `COSTS OFF, TIMING OFF`; the execution time is the total.", "",
        "## Summary", "", "| query | variant | result |", "|---|---|---|",
    ]
    for name, rows in (("daily meal total", summary1), ("duplicate check", summary2), ("hotel overlap", summary3)):
        head += [f"| {name} | {variant} | {summary(plan)} |" for variant, plan in rows]
    tail = ["## Index usage (`pg_stat_user_indexes` since the statistics were last reset)", "", "| table | index | scans | size |", "|---|---|---|---|"]
    tail += [f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} |" for r in usage]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(head + [""] + sections + tail) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
