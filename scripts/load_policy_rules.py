"""Load policy rule text into ``policy_rules`` (idempotent upsert).

    python -m scripts.load_policy_rules --policy policies/v1.yaml --markdown policies/reimbursement_policy_v1.md

The body is the human policy text of the rule (markdown) when present, otherwise the YAML
description. Run after ``scripts.migrate_database``.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from claimguard.db.connection import transaction
from claimguard.policy import load_policy
from claimguard.retrieval import load_rule_texts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--policy", type=Path, default=Path("policies/v1.yaml"))
    parser.add_argument("--markdown", type=Path, default=Path("policies/reimbursement_policy_v1.md"))
    args = parser.parse_args()
    policy = load_policy(args.policy)
    texts = load_rule_texts(args.markdown) if args.markdown.exists() else {}
    with transaction() as connection:
        for rule in policy.rules:
            categories = ["ALL"] if rule.categories == "ALL" else [category.value for category in rule.categories]
            connection.execute(
                """
                INSERT INTO policy_rules (rule_id, version, title, body, categories) VALUES (%s,%s,%s,%s,%s)
                ON CONFLICT (rule_id, version) DO UPDATE SET title = EXCLUDED.title, body = EXCLUDED.body, categories = EXCLUDED.categories
                """,
                (rule.id, rule.version, rule.title, texts.get(rule.id) or rule.description, categories),
            )
    print(json.dumps({"policy_version": policy.version, "rules_loaded": len(policy.rules), "from_markdown": sum(rule.id in texts for rule in policy.rules)}))


if __name__ == "__main__":
    main()
