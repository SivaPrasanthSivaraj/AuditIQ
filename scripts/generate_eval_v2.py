"""Generate evaluation set v2 (DEV 120, TEST 60) under data/eval_v2/.

Deterministic for a given seed: the company, vendors, trips and the 50,000-row HISTORY
table are rebuilt in memory with the v1 generators (same seed => same rows as the
database load), then DEV and TEST claims are sampled from them.

    python -m scripts.generate_eval_v2 --seed 20261215

Bill writer:
    --writer styles   deterministic style renderers (default, no API key needed)
    --writer llm      LLM-written free-form bills with fact validation; each failed
                      bill falls back to the style renderer and is logged. Needs
                      LLM_PROVIDER=gemini and LLM_API_KEY, or a populated cache.

Outputs (TEST labels are NOT produced here; they are proposed by an LLM annotator and reviewed by Member 1 into test/labels.csv):
    data/eval_v2/{dev,test}/claims.jsonl, bills/*.txt, bill_styles.csv,
    trusted_context.jsonl, review_context.jsonl;  dev/labels.csv, dev/extraction_gold.jsonl;
    data/eval_v2/private/test_generator_intent.csv (git-ignored until labels are sealed).
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from claimguard.generation import bill_styles
from claimguard.generation.eval_v2 import GENERATOR_VERSION, Generator, World, build_split, render_bill

DEFAULT_SEED = 20261215


def _jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str) + "\n")


def _csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_split(root: Path, out: Path, split: str, items: list[dict], generator: Generator, writer: str) -> dict:
    split_dir = out / split
    bills_dir = split_dir / "bills"
    bills_dir.mkdir(parents=True, exist_ok=True)
    for stale in bills_dir.glob("*.txt"):
        stale.unlink()
    llm_writer = None
    if writer == "llm":
        from claimguard.generation.bill_writer import LLMBillWriter

        llm_writer = LLMBillWriter()
    claims, styles, trusted, review, fallbacks = [], [], [], [], []
    for item in items:
        form = item["claim_form"]
        text, used = None, item["style"]
        if llm_writer is not None and llm_writer.handles(item["style"]):
            text, used = llm_writer.write(item["visible"], item["style"], form.claim_id)
            if text is None:
                fallbacks.append(form.claim_id)
                used = f"{item['style']} (llm fallback)"
        if text is None:
            text = render_bill(root, item["style"], item["visible"], form.claim_id)
        rel = f"data/eval_v2/{split}/bills/{form.claim_id}.txt"
        (root / rel).write_text(text, encoding="utf-8", newline="\n")
        claims.append({"claim_form": form.model_dump(mode="json"), "bill_text_path": rel})
        styles.append({"claim_id": form.claim_id, "category": item["category"], "bill_style": used})
        trusted.append(item["trusted"])
        review.append(generator.review_context(item))
    _jsonl(split_dir / "claims.jsonl", claims)
    _csv(split_dir / "bill_styles.csv", ["claim_id", "category", "bill_style"], styles)
    _jsonl(split_dir / "trusted_context.jsonl", trusted)
    _jsonl(split_dir / "review_context.jsonl", review)
    gold = [{"claim_id": item["claim_id"], "gold": {k: v for k, v in item["visible"].items() if k != "boilerplate"}} for item in items]
    intent = [{"claim_id": item["claim_id"], "decision": item["decision"], "rule_id": item["rule"], "note": "+".join(item["issues"]) or "clean"} for item in items]
    if split == "dev":
        _csv(split_dir / "labels.csv", ["claim_id", "decision", "rule_id", "note"], intent)
        _jsonl(split_dir / "extraction_gold.jsonl", gold)
    else:
        _csv(out / "private" / "test_generator_intent.csv", ["claim_id", "decision", "rule_id", "note"], intent)
        _jsonl(out / "private" / "test_extraction_gold.jsonl", gold)
    return {"claims": len(items), "llm_fallbacks": fallbacks}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="root seed (company/history use the same seed as scripts.generate_data)")
    parser.add_argument("--history-seed", type=int, default=20261214, help="seed of the HISTORY table loaded into PostgreSQL")
    parser.add_argument("--writer", choices=["styles", "llm"], default="styles")
    parser.add_argument("--output", type=Path, default=Path("data/eval_v2"))
    parser.add_argument("--splits", nargs="+", default=["dev", "test"], choices=["dev", "test"])
    args = parser.parse_args()
    bill_styles.assert_disjoint()
    root = Path.cwd()
    world = World.build(args.history_seed)
    world.eval_seed = args.seed
    generator = Generator(world, root)
    manifest = {"generator_version": GENERATOR_VERSION, "eval_seed": args.seed, "history_seed": args.history_seed, "writer": args.writer, "splits": {}}
    for split in ("dev", "test"):
        items = build_split(generator, split)  # always built so TEST never changes when only DEV is regenerated
        if split in args.splits:
            manifest["splits"][split] = write_split(root, args.output, split, items, generator, args.writer)
    (args.output / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(manifest, sort_keys=True))


if __name__ == "__main__":
    main()
