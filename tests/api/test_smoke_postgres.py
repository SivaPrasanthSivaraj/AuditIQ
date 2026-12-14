"""Opt-in API smoke test against PostgreSQL (RUN_POSTGRES_TESTS=1, migrated database).

Seeds its own employee, trip and vendor with the prefix API-SMOKE, and removes every row it
created afterwards, so evaluation history (and DEV/TEST predictions) are not affected.
"""

from __future__ import annotations

import json
import os

import pytest

psycopg = pytest.importorskip("psycopg")

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_TESTS") != "1" or not os.getenv("DATABASE_URL"),
    reason="set RUN_POSTGRES_TESTS=1 and DATABASE_URL for PostgreSQL smoke tests",
)

CLAIM_ID = "API-SMOKE-CLM-1"
CLAIM = {
    "claim_id": CLAIM_ID, "employee_id": "API-SMOKE-EMP", "grade": "G2", "trip_id": "API-SMOKE-TRP", "business_purpose": "Client visit",
    "travel_start": "2026-10-12", "travel_end": "2026-10-14", "category": "FOOD", "claimed_amount": "315.00", "expense_date": "2026-10-13",
    "submitted_at": "2026-10-15T09:00:00+05:30", "payment_method_declared": "CARD", "self_declaration": True,
}
BILL = (
    "SYNTHETIC - NOT VALID FOR REIMBURSEMENT\nApi Smoke Cafe\nInvoice: SMK-0001\nDate: 2026-10-13\nTime: 13:10\nCity: Bengaluru\n"
    "Meal: LUNCH\nSubtotal INR 300.00\nTax INR 15.00\nTotal INR 315.00\nGSTIN: 29TSTAA0001X1Z5\nPayment: CARD\n"
)


def cleanup(connection) -> None:
    connection.execute("DELETE FROM accepted_bill_registry WHERE claim_id = %s", (CLAIM_ID,))
    connection.execute("DELETE FROM audit_records WHERE claim_id = %s", (CLAIM_ID,))
    connection.execute("DELETE FROM claims WHERE claim_id = %s", (CLAIM_ID,))
    connection.execute("DELETE FROM trips WHERE trip_id = 'API-SMOKE-TRP'")
    connection.execute("DELETE FROM vendors WHERE vendor_id = 'API-SMOKE-VND'")
    connection.execute("DELETE FROM employees WHERE employee_id = 'API-SMOKE-EMP'")


@pytest.fixture
def seeded():
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as connection:
        cleanup(connection)
        connection.execute("INSERT INTO employees (employee_id, employee_name, grade, base_city) VALUES ('API-SMOKE-EMP','Smoke Tester','G2','Chennai')")
        connection.execute(
            """INSERT INTO trips (trip_id, employee_id, trip_kind, origin, destination, travel_start, travel_end, business_purpose, approval_status, approved_at)
               VALUES ('API-SMOKE-TRP','API-SMOKE-EMP','BUSINESS_TRIP','Chennai','Bengaluru','2026-10-12','2026-10-14','Client visit','APPROVED','2026-10-10T10:00:00+05:30')"""
        )
        yield
        cleanup(connection)


def test_health_evaluate_idempotent_and_lookup(seeded) -> None:
    from fastapi.testclient import TestClient

    from claimguard.api.app import app

    client = TestClient(app)
    assert client.get("/health").status_code == 200
    first = client.post("/v1/claims/evaluate", data={"claim": json.dumps(CLAIM)}, files={"bill": ("bill.txt", BILL.encode())})
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["decision"] in {"APPROVE", "REJECT", "NEEDS_MORE_INFO"} and body["cited_rule"]["rule_id"] == body["primary_rule_id"]
    again = client.post("/v1/claims/evaluate", data={"claim": json.dumps(CLAIM)}, files={"bill": ("bill.txt", BILL.encode())})
    assert again.status_code == 200 and again.json()["decision"] == body["decision"]
    stored = client.get(f"/v1/claims/{CLAIM_ID}")
    assert stored.status_code == 200 and stored.json()["decision"] == body["decision"]
    assert client.get("/v1/claims/API-SMOKE-MISSING").status_code == 404
