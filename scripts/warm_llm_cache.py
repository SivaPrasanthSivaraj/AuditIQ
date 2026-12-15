"""Fill the committed LLM cache for a split by calling the provider once per uncached bill.

    $env:LLM_PROVIDER = "gemini"; $env:LLM_API_KEY = "<key>"; $env:LLM_MODEL = "gemini-3.5-flash-lite"
    python -m scripts.warm_llm_cache --split test

This runs extraction only: no policy engine, no database, no labels, no decision. It exists so
that ``predict --system llm`` (and the judges' re-run) works with ``LLM_PROVIDER=none``.
Commit ``data/llm_cache/`` afterwards. The prompt is the committed ``extract-v1``; do not edit
the prompt or the model between warming and scoring.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from claimguard.contracts import Category
from claimguard.extraction import llm
from claimguard.extraction.llm_extract import extract_with_llm
from claimguard.extraction.service import read_bill_text

EVAL_ROOT = Path("data/eval_v2")


def warm(split: str, client: llm.LLMClient, root: Path = EVAL_ROOT) -> dict:
    """Call ``extract_with_llm`` for every bill; cache hits cost nothing. Returns counts and failures."""

    fetched = already = 0
    failures: dict[str, str] = {}
    for line in (root / split / "claims.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        form = record["claim_form"]
        text = read_bill_text(Path(record["bill_text_path"]))
        try:
            _, from_cache = extract_with_llm(text, Category(form["category"]), client)
        except Exception as exc:  # keep going; the failed claim stays uncached and is reported
            failures[form["claim_id"]] = f"{type(exc).__name__}: {exc}"
            continue
        if from_cache:
            already += 1
        else:
            fetched += 1
    return {"split": split, "model": client.model, "fetched": fetched, "already_cached": already, "failures": failures}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--split", choices=["dev", "test"], required=True)
    parser.add_argument("--root", type=Path, default=EVAL_ROOT)
    args = parser.parse_args()
    client = llm.client_from_env()
    if isinstance(client, llm.NullClient):
        raise SystemExit("LLM_PROVIDER is none: nothing to warm. Set LLM_PROVIDER=gemini and LLM_API_KEY.")
    result = warm(args.split, client, args.root)
    print(json.dumps(result, indent=2))
    sys.exit(1 if result["failures"] else 0)


if __name__ == "__main__":
    main()
