"""API unit tests: no database, service and extractor replaced through dependency overrides."""

from __future__ import annotations

import json

import psycopg
import pytest
from fastapi.testclient import TestClient

from claimguard.api import app as api_module
from claimguard.api.app import app
from claimguard.api.deps import get_extractor, get_service
from claimguard.contracts import BillExtraction
from claimguard.domain import DecisionResult

CLAIM = {
    "claim_id": "API-UNIT-1", "employee_id": "EMP-1", "grade": "G1", "trip_id": "TRP-1", "business_purpose": "Client visit",
    "travel_start": "2026-03-02", "travel_end": "2026-03-04", "category": "FOOD", "claimed_amount": "350.00", "expense_date": "2026-03-03",
    "submitted_at": "2026-03-05T09:00:00+05:30", "payment_method_declared": "CARD", "self_declaration": True,
}


def decision(claim_id: str = "API-UNIT-1") -> DecisionResult:
    return DecisionResult.model_validate({
        "claim_id": claim_id, "decision": "APPROVE", "primary_rule_id": "R00", "reason": "ok", "policy_version": "1.0",
        "ownership_status": "SUFFICIENT", "rule_results": [], "missing_evidence": [], "extraction_warnings": [],
    })


class FakeService:
    def __init__(self, error: Exception | None = None):
        self.error, self.calls = error, []

    def evaluate_and_persist(self, claim, bill, *, vendor_id=None, document_bytes=None):
        self.calls.append(claim.claim_id)
        if self.error:
            raise self.error
        return decision(claim.claim_id)


def fake_extractor(path, category_hint=None, *, mode="auto"):
    return BillExtraction()


@pytest.fixture
def client():
    service = FakeService()
    app.dependency_overrides[get_service] = lambda: service
    app.dependency_overrides[get_extractor] = lambda: fake_extractor
    client = TestClient(app)
    client.service = service
    yield client
    app.dependency_overrides.clear()


def post(client, claim=CLAIM, filename="bill.txt", content=b"Total INR 350.00"):
    return client.post("/v1/claims/evaluate", data={"claim": json.dumps(claim)}, files={"bill": (filename, content)})


def test_version_reports_commit_and_policy(client) -> None:
    body = client.get("/version").json()
    assert body["commit_sha"] and body["policy_version"] == "1.0" and body["engine"] == "rules-v1"


def test_health_is_503_when_database_is_down(client, monkeypatch) -> None:
    def broken():
        raise psycopg.OperationalError("down")

    monkeypatch.setattr(api_module, "transaction", broken)
    response = client.get("/health")
    assert response.status_code == 503 and response.json() == {"status": "degraded", "database": "unavailable"}


def test_evaluate_happy_path(client) -> None:
    response = post(client)
    assert response.status_code == 200 and response.json()["decision"] == "APPROVE"
    assert client.service.calls == ["API-UNIT-1"]


def test_evaluate_rejects_invalid_claim_json(client) -> None:
    response = post(client, claim={"claim_id": "x"})
    assert response.status_code == 422 and response.json()["error"] == "invalid_claim"
    assert client.service.calls == []


def test_evaluate_rejects_unknown_claim_fields(client) -> None:
    assert post(client, claim={**CLAIM, "expected_decision": "APPROVE"}).status_code == 422


def test_evaluate_rejects_unsupported_file_type(client) -> None:
    response = post(client, filename="bill.png", content=b"\x89PNG")
    assert response.status_code == 422 and response.json()["error"] == "unsupported_file_type"


def test_evaluate_uses_only_the_suffix_of_the_file_name(client) -> None:
    assert post(client, filename="../../etc/passwd.txt").status_code == 200


def test_evaluate_rejects_oversized_upload(client) -> None:
    response = post(client, content=b"x" * (6 * 1024 * 1024))
    assert response.status_code == 413 and response.json()["error"] == "file_too_large"


def test_unreadable_bill_is_422(client) -> None:
    def bad(path, category_hint=None, *, mode="auto"):
        raise ValueError("bill text is empty")

    app.dependency_overrides[get_extractor] = lambda: bad
    response = post(client)
    assert response.status_code == 422 and response.json()["error"] == "unreadable_bill"


def test_database_failure_is_503_and_never_an_approval(client) -> None:
    app.dependency_overrides[get_service] = lambda: FakeService(RuntimeError("DATABASE_URL is required"))
    response = post(client)
    assert response.status_code == 503 and response.json()["error"] == "history_unavailable"
    assert "APPROVE" not in response.text


def test_extractor_outage_is_503(client) -> None:
    from claimguard.extraction.llm import LLMUnavailable

    def down(path, category_hint=None, *, mode="auto"):
        raise LLMUnavailable("no provider")

    app.dependency_overrides[get_extractor] = lambda: down
    response = post(client)
    assert response.status_code == 503 and response.json()["error"] == "extractor_unavailable"


def test_claim_id_is_validated(client) -> None:
    assert client.get("/v1/claims/bad id!").status_code == 422


def test_policy_rules_filter_by_category(client) -> None:
    body = client.get("/v1/policy/rules", params={"category": "FOOD"}).json()
    ids = [rule["id"] for rule in body["rules"]]
    assert "R01" in ids and "R02" not in ids
    assert client.get("/v1/policy/rules", params={"category": "BOAT"}).status_code == 422
