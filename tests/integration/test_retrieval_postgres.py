"""Opt-in PostgreSQL checks for policy retrieval. Needs RUN_POSTGRES_TESTS=1, a migrated DB and python -m scripts.load_policy_rules."""

from __future__ import annotations

import os

import pytest

psycopg = pytest.importorskip("psycopg")

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_TESTS") != "1" or not os.getenv("DATABASE_URL"),
    reason="set RUN_POSTGRES_TESTS=1 and DATABASE_URL for PostgreSQL integration tests",
)


@pytest.fixture
def connection():
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=False, row_factory=psycopg.rows.dict_row) as conn:
        yield conn
        conn.rollback()


def test_policy_retrieval_returns_cited_rule_and_related_passages(connection) -> None:
    from claimguard.retrieval import PolicyRetriever

    retriever = PolicyRetriever(connection)
    cited = retriever.rule("R01", "1.0")
    if cited is None:
        pytest.skip("policy_rules not loaded: run python -m scripts.load_policy_rules")
    assert cited.rule_id == "R01" and cited.text
    related = retriever.related("hotel room nightly cap exceeded", "1.0", exclude=("R01",))
    assert related and all(passage.rule_id != "R01" for passage in related)
    assert [p.rank for p in related] == sorted((p.rank for p in related), reverse=True)
    assert retriever.related("the of and", "1.0") == []
    assert retriever.related("x'); DROP TABLE claims;--", "1.0") is not None  # parameterised: no injection
