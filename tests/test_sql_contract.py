from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_schema_has_global_accepted_bill_guard_and_audit() -> None:
    schema = (ROOT / "sql" / "001_schema.sql").read_text(encoding="utf-8")
    assert "accepted_bill_registry" in schema
    assert "canonical_key char(64) PRIMARY KEY" in schema
    assert "audit_records" in schema
    assert "CHECK (decision IN ('APPROVE','REJECT','NEEDS_MORE_INFO'))" in schema


def test_cross_claim_queries_are_parameterized_and_as_of_safe() -> None:
    daily = (ROOT / "sql" / "queries" / "daily_food_total.sql").read_text(encoding="utf-8")
    duplicate = (ROOT / "sql" / "queries" / "exact_duplicate.sql").read_text(encoding="utf-8")
    assert "%(employee_id)s" in daily
    assert "effective_at <= %(as_of)s" in daily
    assert "IN ('APPROVED','REIMBURSED')" in daily
    assert "%(canonical_key)s" in duplicate
