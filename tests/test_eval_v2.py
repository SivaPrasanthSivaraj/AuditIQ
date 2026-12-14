"""Evaluation set v2: generator logic, committed-file integrity and bill fact checks."""

from __future__ import annotations

import csv
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from claimguard.contracts import Category, ClaimForm
from claimguard.extraction import grounding
from claimguard.generation import bill_styles
from claimguard.generation.bill_writer import check_facts
from claimguard.generation.eval_v2 import ANCHORS, ISSUES, PERSONAL_PURPOSES, Generator, compatible, near, render_bill

ROOT = Path(__file__).parents[1]
EVAL = ROOT / "data" / "eval_v2"
requires_dataset = pytest.mark.skipif(not (EVAL / "dev" / "claims.jsonl").exists(), reason="eval set v2 not generated")


def lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_dev_and_test_bill_styles_are_disjoint() -> None:
    assert not set(bill_styles.DEV_STYLES) & set(bill_styles.TEST_STYLES)
    bill_styles.assert_disjoint()
    pools = PERSONAL_PURPOSES
    dev_phrases = set(pools["dev"]["keyword"]) | set(pools["dev"]["plain"])
    test_phrases = set(pools["test"]["keyword"]) | set(pools["test"]["plain"])
    assert not dev_phrases & test_phrases


def test_near_respects_the_requested_side_of_the_boundary() -> None:
    import random

    rng = random.Random(1)
    above = [near(rng, 4000, 0.02, side="above") for _ in range(400)]
    below = [near(rng, 4000, 0.02, side="below") for _ in range(400)]
    assert all(value > Decimal("4000") for value in above)
    assert all(value <= Decimal("4000") for value in below)
    assert Decimal("4000.00") in below and Decimal("4000.01") in above
    assert any(abs(value - Decimal("4000")) > Decimal("1") for value in above + below)  # continuous, not only the boundary


def test_issue_compatibility_rules() -> None:
    assert not compatible("over_cap_denied", ["over_cap_no_approval"])
    assert not compatible("duplicate", ["missing_total"])
    assert not compatible("duplicate", ["over_daily_cap"])
    assert not compatible("over_daily_cap", ["trip_pending"])
    assert compatible("duplicate", ["claimed_mismatch"])
    assert compatible("missing_total", ["invalid_gstin"])
    assert not compatible("personal_purpose", ["trip_denied"])
    for category, catalog in ISSUES.items():
        for name, (rule, decision, weight) in catalog.items():
            assert weight > 0
            assert (rule is None) == (decision is None), (category, name)
    assert ANCHORS == {"duplicate", "over_daily_cap", "near_cap_ok", "hotel_overlap"}


def test_oracle_follows_policy_priority_not_issue_order() -> None:
    generator = Generator(SimpleNamespace(trips=[], eval_seed=1), ROOT)
    assert generator.oracle(Category.FOOD, []) == ("APPROVE", "R00")
    assert generator.oracle(Category.FOOD, ["invalid_gstin", "claimed_mismatch"]) == ("NEEDS_MORE_INFO", "R07")
    assert generator.oracle(Category.FOOD, ["claimed_mismatch", "invalid_gstin"]) == ("NEEDS_MORE_INFO", "R07")
    # a reliable rejection outranks any needs-info issue
    assert generator.oracle(Category.FOOD, ["invalid_gstin", "personal_purpose"]) == ("REJECT", "R05")
    assert generator.oracle(Category.HOTEL, ["over_cap_denied", "personal_charges"]) == ("REJECT", "R08")
    assert generator.oracle(Category.FOOD, ["prompt_injection"]) == ("APPROVE", "R00")  # neutral modifier


def test_grounding_is_format_tolerant_but_not_credulous() -> None:
    assert grounding.amount_in_text("Total Rs. 1,234.50/-", Decimal("1234.50"))
    assert grounding.amount_in_text("PAID 400", "400.00")
    assert not grounding.amount_in_text("Total 1234.55", "1234.50")
    assert not grounding.amount_in_text("Total 51234.50", "1234.50")
    day = date(2026, 10, 3)
    for text in ("2026-10-03", "03/10/2026", "3-10-26", "3rd Oct 2026", "October 3, 2026", "03.10.2026"):
        assert grounding.date_in_text(f"Date: {text}", day), text
    assert not grounding.date_in_text("Date: 2026-10-13", day)
    assert grounding.contains_token("Invoice: fd-001/E00001", "FD001-E00001")
    assert grounding.contains_name("Guest: Aarav  Sharma", "Dr. Aarav Sharma")
    assert not grounding.contains_name("Guest: Aarav Rao", "Aarav Sharma")


@requires_dataset
def test_every_renderer_states_every_visible_fact() -> None:
    records = lines(EVAL / "dev" / "extraction_gold.jsonl")
    assert records
    for record in records:
        facts = {**record["gold"], "boilerplate": None}
        for style in (*bill_styles.DEV_STYLES, *bill_styles.TEST_STYLES):
            text = render_bill(ROOT, style, facts, record["claim_id"])
            assert check_facts(facts, text) == [], (style, record["claim_id"])


def test_fact_checker_detects_dropped_and_invented_facts() -> None:
    facts = {
        "vendor_name": "Aster Cafe 001", "invoice_number": "FD001-D12345", "bill_date": "2026-10-13", "bill_time": "13:30", "category": "FOOD", "gstin": None,
        "subtotal": "380.95", "tax_amount": "19.05", "total_amount": "400.00", "customer_name": None, "category_details": {"meal_type": "LUNCH"}, "boilerplate": None,
    }
    good = "SYNTHETIC receipt\nAster Cafe 001\nInv FD001-D12345 on 13/10/2026 13:30\nLUNCH base 380.95 gst 19.05\nTOTAL Rs. 400/-\n"
    assert check_facts(facts, good) == []
    assert "missing total_amount" in check_facts(facts, good.replace("400", "401"))
    assert "invented gstin" in check_facts(facts, good + "GSTIN: 29TSTAA0001X1Z1\n")
    assert "missing synthetic marker" in check_facts(facts, good.replace("SYNTHETIC", "SAMPLE"))
    assert check_facts({**facts, "total_amount": None}, good.replace("TOTAL Rs. 400/-", ""))[0:1] != ["invented total_amount"]
    assert "invented total_amount" in check_facts({**facts, "total_amount": None}, good)


@requires_dataset
def test_committed_eval_set_is_consistent_and_label_free() -> None:
    forbidden = {"expected_decision", "expected_rule_id", "decision", "rule_id", "scenario_type", "gen_decision", "issues"}
    all_ids: dict[str, set[str]] = {}
    for split in ("dev", "test"):
        claims = lines(EVAL / split / "claims.jsonl")
        ids = {record["claim_form"]["claim_id"] for record in claims}
        all_ids[split] = ids
        assert len(ids) == len(claims) == (120 if split == "dev" else 60)
        for record in claims:
            assert not forbidden & set(record), "claims.jsonl must not carry labels"
            assert not forbidden & set(record["claim_form"])
            ClaimForm.model_validate(record["claim_form"])
            assert (ROOT / record["bill_text_path"]).exists()
        styles = {row["claim_id"]: row["bill_style"] for row in csv.DictReader((EVAL / split / "bill_styles.csv").open(encoding="utf-8"))}
        assert set(styles) == ids
        allowed = set(bill_styles.DEV_STYLES if split == "dev" else bill_styles.TEST_STYLES)
        assert {style.replace("llm:", "").replace(" (llm fallback)", "") for style in styles.values()} <= allowed
        assert {item["claim_id"] for item in lines(EVAL / split / "trusted_context.jsonl")} == ids
        assert {item["claim_id"] for item in lines(EVAL / split / "review_context.jsonl")} == ids
    assert not all_ids["dev"] & all_ids["test"]
    labels = list(csv.DictReader((EVAL / "dev" / "labels.csv").open(encoding="utf-8")))
    assert {row["claim_id"] for row in labels} == all_ids["dev"]
    assert {row["decision"] for row in labels} <= {"APPROVE", "REJECT", "NEEDS_MORE_INFO"}
    assert all((row["rule_id"] == "R00") == (row["decision"] == "APPROVE") for row in labels)
    assert not (EVAL / "test" / "review_sheet.md").read_text(encoding="utf-8").lower().count("gen_decision")
