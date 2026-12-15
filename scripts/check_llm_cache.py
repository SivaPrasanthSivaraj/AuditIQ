"""Report how many bills of a split have a committed LLM response (no key, no labels, no network).

    python -m scripts.check_llm_cache --split test

Exit code 0 only when every bill is cached. ``predict --system llm`` would otherwise turn a cache
miss into NEEDS_MORE_INFO / R07 for that claim; this check lets the runner refuse to score a
half-empty LLM system. It reads ``claims.jsonl`` and the bill files only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from claimguard.contracts import Category
from claimguard.extraction import llm
from claimguard.extraction.llm_extract import PROMPT_VERSION, prompt_text
from claimguard.extraction.service import read_bill_text

EVAL_ROOT = Path("data/eval_v2")


def coverage(split: str, root: Path = EVAL_ROOT, cache_directory: Path | None = None) -> dict:
    model = llm.configured_model()
    missing: list[str] = []
    total = 0
    for line in (root / split / "claims.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        form = record["claim_form"]
        text = read_bill_text(Path(record["bill_text_path"]))
        total += 1
        if not llm.is_cached(model, PROMPT_VERSION, prompt_text(text, Category(form["category"])), cache_directory):
            missing.append(form["claim_id"])
    return {"split": split, "model": model, "prompt_version": PROMPT_VERSION, "bills": total, "cached": total - len(missing), "missing": missing}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", choices=["dev", "test"], required=True)
    parser.add_argument("--root", type=Path, default=EVAL_ROOT)
    args = parser.parse_args()
    result = coverage(args.split, args.root)
    print(json.dumps({**result, "missing": result["missing"][:10], "missing_count": len(result["missing"])}))
    sys.exit(0 if not result["missing"] else 1)


if __name__ == "__main__":
    main()
