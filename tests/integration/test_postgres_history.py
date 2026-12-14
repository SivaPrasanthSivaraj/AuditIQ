"""Opt-in PostgreSQL checks. Requires migrated DB and RUN_POSTGRES_TESTS=1."""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

psycopg = pytest.importorskip("psycopg")


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_TESTS") != "1" or not os.getenv("DATABASE_URL"),
    reason="set RUN_POSTGRES_TESTS=1 and DATABASE_URL for PostgreSQL integration tests",
)

ROOT = Path(__file__).parents[2]
IST = timezone(timedelta(hours=5, minutes=30))


@pytest.fixture
def connection():
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=False, row_factory=psycopg.rows.dict_row) as conn:
        yield conn
        conn.rollback()


def seed_context(connection) -> None:
    connection.execute(
        "INSERT INTO employees (employee_id, employee_name, grade, base_city) VALUES ('IT-EMP-1','Integration Person','G2','Chennai') ON CONFLICT DO NOTHING"
    )
    connection.execute(
        """INSERT INTO trips (trip_id, employee_id, trip_kind, origin, destination, travel_start, travel_end,
                              business_purpose, approval_status, approved_at)
           VALUES ('IT-TRP-1','IT-EMP-1','BUSINESS_TRIP','Chennai','Bengaluru','2026-10-12','2026-10-15',
                   'Integration test','APPROVED','2026-10-10T10:00:00+05:30') ON CONFLICT DO NOTHING"""
    )
    connection.execute(
        "INSERT INTO vendors (vendor_id, vendor_name, city, category) VALUES ('IT-VND-1','Integration Cafe','Bengaluru','FOOD') ON CONFLICT DO NOTHING"
    )


def test_daily_sum_has_no_future_status_leakage(connection) -> None:
    seed_context(connection)
    claim_form = '{"synthetic":true}'
    connection.execute(
        """INSERT INTO claims (claim_id, employee_id, trip_id, vendor_id, category, expense_date, claimed_amount,
                               submitted_at, claim_form, policy_version)
           VALUES ('IT-CLM-PAST','IT-EMP-1','IT-TRP-1','IT-VND-1','FOOD','2026-10-13',550.00,
                   '2026-10-13T14:00:00+05:30',%s::jsonb,'1.0')""",
        (claim_form,),
    )
    connection.execute(
        "INSERT INTO claim_status_events (claim_id,status,effective_at,amount) VALUES ('IT-CLM-PAST','APPROVED','2026-10-13T16:00:00+05:30',550.00)"
    )
    connection.execute(
        "INSERT INTO claim_status_events (claim_id,status,effective_at,amount) VALUES ('IT-CLM-PAST','REJECTED','2026-10-20T16:00:00+05:30',550.00)"
    )
    query = (ROOT / "sql" / "queries" / "daily_food_total.sql").read_text(encoding="utf-8")
    row = connection.execute(
        query,
        {"employee_id": "IT-EMP-1", "expense_date": date(2026, 10, 13), "as_of": datetime(2026, 10, 14, tzinfo=IST), "claim_id": "IT-NEW"},
    ).fetchone()
    assert row["prior_total"] == 550
    assert row["evidence_claim_ids"] == ["IT-CLM-PAST"]


def test_accepted_bill_registry_is_globally_unique(connection) -> None:
    seed_context(connection)
    for suffix in ("A", "B"):
        connection.execute(
            """INSERT INTO claims (claim_id, employee_id, trip_id, vendor_id, category, expense_date, claimed_amount,
                                   submitted_at, claim_form, policy_version)
               VALUES (%s,'IT-EMP-1','IT-TRP-1','IT-VND-1','FOOD','2026-10-13',100.00,
                       '2026-10-14T09:00:00+05:30','{}'::jsonb,'1.0')""",
            (f"IT-CLM-{suffix}",),
        )
    connection.execute(
        "INSERT INTO accepted_bill_registry (canonical_key, claim_id) VALUES (%s,'IT-CLM-A')",
        ("a" * 64,),
    )
    with pytest.raises(psycopg.errors.UniqueViolation):
        with connection.transaction():
            connection.execute(
                "INSERT INTO accepted_bill_registry (canonical_key, claim_id) VALUES (%s,'IT-CLM-B')",
                ("a" * 64,),
            )


def test_exact_duplicate_query_types_nullable_document_hash(connection) -> None:
    query = (ROOT / "sql" / "queries" / "exact_duplicate.sql").read_text(encoding="utf-8")
    missing = connection.execute(
        query,
        {"canonical_key": "b" * 64, "document_sha256": None},
    ).fetchone()
    assert missing is None
    also_missing = connection.execute(
        query,
        {"canonical_key": "b" * 64, "document_sha256": "c" * 64},
    ).fetchone()
    assert also_missing is None

