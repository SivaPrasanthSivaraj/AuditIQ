"""check_llm_cache / warm_llm_cache: coverage reporting and cache filling with a fake client. No network."""

from __future__ import annotations

import json

import pytest

from scripts.check_llm_cache import coverage
from scripts.warm_llm_cache import warm

BILL = "Aster Cafe 001\nInvoice: FD001-E00001\nDate: 2026-10-13  Time: 13:30\nGrand Total: INR 400.00\n"


class FakeClient:
    model = "fake-model"

    def __init__(self, fail_on: str | None = None):
        self.calls, self.fail_on = 0, fail_on

    def complete_json(self, prompt, schema=None, *, system=None):
        self.calls += 1
        if self.fail_on and self.fail_on in prompt:
            raise RuntimeError("boom")
        return {"vendor_name": "Aster Cafe 001", "invoice_number": "FD001-E00001", "bill_date": "2026-10-13", "bill_time": "13:30", "total_amount": "400.00"}


@pytest.fixture
def split(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("LLM_MODEL", "fake-model")
    root = tmp_path / "eval"
    (root / "test").mkdir(parents=True)
    lines = []
    for index in range(2):
        bill = tmp_path / f"bill{index}.txt"
        bill.write_text(BILL.replace("FD001", f"FD00{index}"), encoding="utf-8")
        lines.append(json.dumps({"bill_text_path": str(bill), "claim_form": {"claim_id": f"CLM-{index}", "category": "FOOD"}}))
    (root / "test" / "claims.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return root


def test_coverage_reports_missing_then_complete_after_warm(split):
    before = coverage("test", split)
    assert (before["bills"], before["cached"], len(before["missing"])) == (2, 0, 2)
    result = warm("test", FakeClient(), split)
    assert (result["fetched"], result["already_cached"], result["failures"]) == (2, 0, {})
    assert coverage("test", split)["missing"] == []


def test_warm_is_idempotent_and_does_not_call_the_client_for_cached_bills(split):
    warm("test", FakeClient(), split)
    client = FakeClient()
    result = warm("test", client, split)
    assert client.calls == 0 and result["already_cached"] == 2 and result["fetched"] == 0


def test_warm_reports_failures_and_leaves_them_uncached(split):
    result = warm("test", FakeClient(fail_on="FD001"), split)
    assert list(result["failures"]) == ["CLM-1"] and result["fetched"] == 1
    assert coverage("test", split)["missing"] == ["CLM-1"]
