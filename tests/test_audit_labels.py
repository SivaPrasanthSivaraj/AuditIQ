from scripts.audit_labels import claim_ids, compare, draw_sample, sheet_for

SHEET = """# Review sheet: TEST claims

intro

## 1. CLM-AAA111  (FOOD)

body a

---

## 2. CLM-BBB222  (CAB)

body b

---

## 3. CLM-CCC333  (HOTEL)

body c
"""


def test_sample_is_seeded_and_order_independent():
    ids = claim_ids(SHEET)
    assert ids == ["CLM-AAA111", "CLM-BBB222", "CLM-CCC333"]
    assert draw_sample(ids, 2, 7) == draw_sample(list(reversed(ids)), 2, 7)


def test_sheet_for_keeps_only_sampled_claims():
    out = sheet_for(SHEET, {"CLM-BBB222"})
    assert "CLM-BBB222" in out and "CLM-AAA111" not in out and "body b" in out


def test_compare_reports_disagreements():
    llm = {"X": {"decision": "REJECT", "rule_id": "R01", "note": ""}, "Y": {"decision": "APPROVE", "rule_id": "R00", "note": ""}}
    human = {"X": {"decision": "REJECT", "rule_id": "R02", "note": ""}, "Y": {"decision": "APPROVE", "rule_id": "R00", "note": ""}}
    stats, diffs = compare(llm, human)
    assert stats == {"audited": 2, "decision_agree": 2, "decision_and_rule_agree": 1}
    assert [d["claim_id"] for d in diffs] == ["X"]
