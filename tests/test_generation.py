from pathlib import Path

import pytest

from claimguard.generation.company import generate_employees, generate_trips, generate_vendors
from claimguard.generation.rng import derived_seed, opaque_id
from claimguard.generation.validation import validate_dataset


PROJECT_ROOT = Path(__file__).parents[1]


def test_rng_substreams_and_ids_are_stable_and_distinct() -> None:
    assert derived_seed(20261214, "history") == derived_seed(20261214, "history")
    assert derived_seed(20261214, "history") != derived_seed(20261214, "render")
    assert opaque_id("claim", 20261214, 1) == opaque_id("claim", 20261214, 1)
    assert opaque_id("claim", 20261214, 1) != opaque_id("claim", 20261214, 2)


def test_company_master_generation_is_reproducible() -> None:
    employees_a = generate_employees(20261214, 20)
    employees_b = generate_employees(20261214, 20)
    assert employees_a == employees_b
    assert all(employee.manager_id != employee.employee_id for employee in employees_a)
    vendors_a = generate_vendors(20261214)
    vendors_b = generate_vendors(20261214)
    assert vendors_a == vendors_b
    assert len({vendor.vendor_id for vendor in vendors_a}) == 500
    trips_a = generate_trips(20261214, employees_a, 50)
    trips_b = generate_trips(20261214, employees_b, 50)
    assert trips_a == trips_b


@pytest.mark.skipif(
    not (PROJECT_ROOT / "data" / "generated" / "private" / "test_labels.jsonl").exists(),
    reason="v1 private TEST labels are not part of the repository; the check only applies to the original v1 workspace",
)
def test_full_generated_artifacts_validate() -> None:
    result = validate_dataset(PROJECT_ROOT, PROJECT_ROOT / "data" / "generated")
    assert result["master_rows"] == 50_150
    assert result["group_overlap"] == 0
    assert result["test_label_rows"] == 40

