"""Benchmark policy retrieval: PostgreSQL full-text search vs a plain ILIKE keyword lookup.

    python -m scripts.policy_retrieval_benchmark --out reports/policy_retrieval.json

Each question has one expected rule (data/policy_benchmark/questions.csv). A system returns a
ranked list of rule ids; recall@k is the share of questions whose expected rule is in the top k.
Questions were written by Member 3 (with Claude Code) from the policy's *intent*, not copied
from its wording, and are not independently labelled: treat the numbers as a sanity check of the
retrieval step, not as a held-out result. Requires the migrated and loaded ``policy_rules`` table.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from claimguard.db.connection import transaction
from claimguard.retrieval import PolicyRetriever


def recall(rankings: dict[str, list[str]], expected: dict[str, str], k: int) -> float:
    return round(sum(expected[qid] in ranking[:k] for qid, ranking in rankings.items()) / len(expected), 4)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", type=Path, default=Path("data/policy_benchmark/questions.csv"))
    parser.add_argument("--version", default="1.0")
    parser.add_argument("--out", type=Path, default=Path("reports/policy_retrieval.json"))
    args = parser.parse_args()
    rows = list(csv.DictReader(args.questions.open(encoding="utf-8", newline="")))
    expected = {row["question_id"]: row["expected_rule"] for row in rows}
    with transaction() as connection:
        retriever = PolicyRetriever(connection)
        fts = {row["question_id"]: retriever.fulltext_ranking(row["question"], args.version) for row in rows}
        ilike = {row["question_id"]: retriever.ilike_lookup(row["question"], args.version) for row in rows}
    report = {
        "questions": len(rows),
        "fulltext": {"recall_at_1": recall(fts, expected, 1), "recall_at_3": recall(fts, expected, 3)},
        "ilike": {"recall_at_1": recall(ilike, expected, 1), "recall_at_3": recall(ilike, expected, 3)},
        "misses_at_3": {
            "fulltext": [{"id": q, "expected": expected[q], "top3": r[:3]} for q, r in fts.items() if expected[q] not in r[:3]],
            "ilike": [{"id": q, "expected": expected[q], "top3": r[:3]} for q, r in ilike.items() if expected[q] not in r[:3]],
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({key: report[key] for key in ("questions", "fulltext", "ilike")}))


if __name__ == "__main__":
    main()
