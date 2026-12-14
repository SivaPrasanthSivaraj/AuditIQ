"""Policy rule retrieval backed by PostgreSQL full-text search.

* ``rule``: the cited rule's exact text, looked up by ``(rule_id, version)``; this is what a
  decision cites and it never depends on ranking.
* ``related``: up to three further passages for the claim context, ranked with
  ``websearch_to_tsquery`` + ``ts_rank_cd``. English stemming ("reimbursed" matches
  "reimbursement") and ranking are what a plain ``ILIKE`` keyword lookup lacks; the measured
  comparison is in docs/evaluation.md.
* ``ilike_lookup``: the keyword baseline used only by the benchmark.

All SQL is parameterised; tokens are reduced to ``[a-z0-9]`` before they reach a tsquery.
"""

from __future__ import annotations

import re
from pathlib import Path

from psycopg import Connection

from claimguard.domain import PolicyPassage

STOPWORDS = frozenset(
    "the a an and or of to in on at for from is are was were be been am i my me we our you your it its this that these those with without can could would should "
    "do does did have has had not no any if as by about than then there their they them he she his her which who what when where how why so but into out up".split()
)
TOKEN = re.compile(r"[a-z0-9]{3,}")


def tokens(text: str) -> list[str]:
    seen: dict[str, None] = {}
    for token in TOKEN.findall(text.lower()):
        if token not in STOPWORDS:
            seen.setdefault(token)
    return list(seen)


def load_rule_texts(markdown_path: Path) -> dict[str, str]:
    """Map ``R01`` -> the human policy text under its ``### R01`` heading."""

    sections: dict[str, str] = {}
    current: str | None = None
    buffer: list[str] = []
    for line in markdown_path.read_text(encoding="utf-8").splitlines():
        heading = re.match(r"^###\s+(R\d{2})\b", line)
        if heading or line.startswith("## "):
            if current:
                sections[current] = " ".join(part for part in buffer if part).strip()
            current, buffer = (heading.group(1) if heading else None), []
        elif current:
            buffer.append(line.strip())
    if current:
        sections[current] = " ".join(part for part in buffer if part).strip()
    return sections


class PolicyRetriever:
    def __init__(self, connection: Connection):
        self.connection = connection

    def rule(self, rule_id: str, version: str) -> PolicyPassage | None:
        row = self.connection.execute(
            "SELECT rule_id, title, body FROM policy_rules WHERE rule_id = %s AND version = %s", (rule_id, version)
        ).fetchone()
        return PolicyPassage(rule_id=row["rule_id"], title=row["title"], text=row["body"], rank=None) if row else None

    def related(self, query_text: str, version: str, *, category: str | None = None, exclude: tuple[str, ...] = (), limit: int = 3) -> list[PolicyPassage]:
        words = tokens(query_text)
        if not words:
            return []
        rows = self.connection.execute(
            """
            SELECT rule_id, title, body, ts_rank_cd(tsv, query) AS rank
            FROM policy_rules, websearch_to_tsquery('english', %(query)s) AS query
            WHERE version = %(version)s
              AND tsv @@ query
              AND rule_id <> ALL(%(exclude)s)
              AND (%(category)s::text IS NULL OR categories && ARRAY[%(category)s, 'ALL'])
            ORDER BY rank DESC, rule_id
            LIMIT %(limit)s
            """,
            {"query": " or ".join(words), "version": version, "category": category, "exclude": list(exclude), "limit": limit},
        ).fetchall()
        return [PolicyPassage(rule_id=r["rule_id"], title=r["title"], text=r["body"], rank=float(r["rank"])) for r in rows]

    def fulltext_ranking(self, question: str, version: str) -> list[str]:
        """Rule ids ranked best first (benchmark helper; no category filter)."""

        return [p.rule_id for p in self.related(question, version, limit=15)]

    def ilike_lookup(self, question: str, version: str) -> list[str]:
        """Plain keyword baseline: rank rules by how many question words occur as substrings."""

        words = tokens(question)
        if not words:
            return []
        score_sql = " + ".join(["(CASE WHEN (title || ' ' || body) ILIKE %s THEN 1 ELSE 0 END)"] * len(words))
        rows = self.connection.execute(
            f"SELECT rule_id, ({score_sql}) AS score FROM policy_rules WHERE version = %s ORDER BY score DESC, rule_id",  # noqa: S608 (placeholders only)
            [f"%{word}%" for word in words] + [version],
        ).fetchall()
        return [r["rule_id"] for r in rows if r["score"] > 0]
