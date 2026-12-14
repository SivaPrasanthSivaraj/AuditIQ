"""Seeded group-safe evaluation split assignment."""

from __future__ import annotations

import hashlib

from claimguard.contracts import Category
from claimguard.generation.scenario_catalog import TEST_QUOTAS


def assign_split(rows: list[dict[str, str]], root_seed: int) -> None:
    """Assign exact category quotas without splitting a case group.

    Phase 1 currently uses one evaluation claim per opaque group. The explicit
    group logic remains here so future paired claims cannot accidentally straddle
    DEV and TEST.
    """

    groups: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        groups.setdefault(row["case_group_id"], []).append(row)
    for category in Category:
        category_groups = [
            items for items in groups.values()
            if items[0]["form_category"] == category.value
        ]
        category_groups.sort(
            key=lambda items: hashlib.sha256(
                f"{root_seed}:split:{items[0]['case_group_id']}".encode()
            ).hexdigest()
        )
        target = TEST_QUOTAS[category]
        selected: list[list[dict[str, str]]] = []
        selected_count = 0
        for items in category_groups:
            if selected_count + len(items) <= target:
                selected.append(items)
                selected_count += len(items)
            if selected_count == target:
                break
        if selected_count != target:
            raise ValueError(f"cannot satisfy TEST quota for {category}: {selected_count}/{target}")
        selected_ids = {items[0]["case_group_id"] for items in selected}
        for items in category_groups:
            split = "TEST" if items[0]["case_group_id"] in selected_ids else "DEV"
            for row in items:
                row["dataset_split"] = split
                row["template_id"] = f"{category.value.lower()}_{'b' if split == 'TEST' else 'a'}"

