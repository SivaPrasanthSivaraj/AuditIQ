from pathlib import Path

import yaml

from claimguard.policy import ALLOWED_HANDLERS, load_policy


PROJECT_ROOT = Path(__file__).parents[1]


def test_v1_policy_is_complete_numbered_and_whitelisted() -> None:
    policy = load_policy(PROJECT_ROOT / "policies" / "v1.yaml")
    assert [rule.id for rule in policy.rules] == [f"R{i:02d}" for i in range(16)]
    assert {rule.handler for rule in policy.rules} <= ALLOWED_HANDLERS
    assert all(rule.enabled and rule.mandatory for rule in policy.rules)


def test_policy_boundary_parameters_are_decimal_strings() -> None:
    policy = load_policy(PROJECT_ROOT / "policies" / "v1.yaml")
    by_id = {rule.id: rule for rule in policy.rules}
    assert by_id["R01"].params["limit"] == "800.00"
    assert by_id["R02"].params["nightly_limit"] == "4000.00"
    assert by_id["R03"].params["late_after"] == "21:00"
    assert by_id["R10"].params["inclusive_limit"] == "500.00"
    assert by_id["R14"].params["tolerance"] == "0.01"


def test_policy_prose_contains_every_yaml_rule_title() -> None:
    policy = load_policy(PROJECT_ROOT / "policies" / "v1.yaml")
    prose = (PROJECT_ROOT / "policies" / "reimbursement_policy_v1.md").read_text(encoding="utf-8")
    for rule in policy.rules:
        assert f"{rule.id} — {rule.title}" in prose



def test_policy_may_define_additional_rules_but_requires_r00() -> None:
    import pytest
    from pydantic import ValidationError

    from claimguard.contracts import PolicyDefinition

    raw = yaml.safe_load((PROJECT_ROOT / "policies" / "v1.yaml").read_text(encoding="utf-8"))
    extended = {**raw, "rules": raw["rules"] + [{**raw["rules"][1], "id": "R16"}]}
    assert len(PolicyDefinition.model_validate(extended).rules) == len(raw["rules"]) + 1

    without_r00 = {**raw, "rules": [rule for rule in raw["rules"] if rule["id"] != "R00"]}
    with pytest.raises(ValidationError):
        PolicyDefinition.model_validate(without_r00)

    duplicate = {**raw, "rules": raw["rules"] + [raw["rules"][1]]}
    with pytest.raises(ValidationError):
        PolicyDefinition.model_validate(duplicate)
