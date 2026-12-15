"""Freeze gate: once a TEST run is logged (or CLAIMGUARD_FREEZE=1), no TODO-FILL marker may remain in the docs."""

from __future__ import annotations

import json
import os
from pathlib import Path

from scripts.check_placeholders import find_markers
from scripts.fill_test_results import apply, values

REPO = Path(__file__).resolve().parents[1]
LOG = REPO / "reports" / "test_run_log.jsonl"


def run_has_completed() -> bool:
    return LOG.exists() and any(json.loads(line).get("event") == "completed" for line in LOG.read_text(encoding="utf-8").splitlines() if line.strip())


def test_no_placeholders_after_the_test_run_or_at_freeze():
    if not (run_has_completed() or os.getenv("CLAIMGUARD_FREEZE") == "1"):
        return  # before the TEST run the markers are expected
    remaining = find_markers(REPO)
    assert not remaining, "unfilled placeholders at freeze: " + ", ".join(f"{p}:{n} {m}" for p, n, m in remaining)


def test_find_markers_sees_a_marker_and_skips_internal_plan(tmp_path):
    (tmp_path / "docs" / "team").mkdir(parents=True)
    (tmp_path / "docs" / "team" / "PLAN.md").write_text("TODO-FILL:internal", encoding="utf-8")
    (tmp_path / "README.md").write_text("a\n| x | TODO-FILL:llm.acc |\n", encoding="utf-8")
    assert find_markers(tmp_path) == [("README.md", 2, "TODO-FILL:llm.acc")]


def test_fill_uses_report_numbers_only(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "test_llm.json").write_text(json.dumps({
        "n": 60, "accuracy": 0.9, "accuracy_ci95": [0.8, 0.95], "decision_and_rule_accuracy": 0.85, "macro_f1": 0.88,
        "false_approval_rate": 0.05, "false_approvals": 1, "should_not_approve": 20}), encoding="utf-8")
    filled = values(reports, tmp_path / "missing_audit.json")
    text = apply("n=TODO-FILL:n acc TODO-FILL:llm.acc far TODO-FILL:llm.far reg TODO-FILL:regex.acc", filled)
    assert text == "n=60 acc 0.900 (0.800–0.950) far 0.050 (1/20) reg TODO-FILL:regex.acc"
