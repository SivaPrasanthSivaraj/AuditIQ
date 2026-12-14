from pathlib import Path


ROOT = Path(__file__).parents[1]


def test_runtime_modules_do_not_reference_private_labels() -> None:
    runtime_roots = [
        ROOT / "src" / "claimguard" / "extraction",
        ROOT / "src" / "claimguard" / "policy_engine",
        ROOT / "src" / "claimguard" / "db",
        ROOT / "src" / "claimguard" / "services",
    ]
    forbidden = ("test_labels", "expected_decision", "expected_rule_id", "scenario_type")
    for runtime_root in runtime_roots:
        for path in runtime_root.rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            for token in forbidden:
                assert token not in source, f"runtime leakage token {token!r} found in {path}"

