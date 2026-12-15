# Runbook

Windows PowerShell shown; on macOS/Linux use `export` instead of `$env:`.

## Setup from a fresh clone
```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -e ".[test]"
copy .env.example .env                      # defaults work with compose.yaml
$env:PYTHONPATH = "src"
$env:DATABASE_URL = "postgresql://claimguard:change-me@localhost:5432/claimguard"
docker compose up -d postgres
python -m scripts.migrate_database          # applies sql/001..003
python -m scripts.generate_data --seed 20261214 --history-count 50000 --dev-count 110 --test-count 40
python -m scripts.load_database --split HISTORY
python -m scripts.load_eval_context --splits dev test
python -m scripts.load_policy_rules         # fills policy_rules for retrieval
pytest -q
```
`data/eval_v2/` is committed; regenerate it only deliberately (`python -m scripts.generate_eval_v2`): it must not change once TEST labels exist.

## Reproduce the DEV results (no API key)
```powershell
python -m scripts.predict --split dev --system majority --out predictions/dev_majority.csv
python -m scripts.predict --split dev --system regex    --out predictions/dev_regex.csv
python -m scripts.predict --split dev --system oracle_extraction --out predictions/dev_oracle_extraction.csv
python -m scripts.score --pred predictions/dev_regex.csv --labels data/eval_v2/dev/labels.csv --out reports/dev_regex
python -m scripts.error_analysis --pred predictions/dev_regex.csv --out reports/dev_regex_errors.md
python -m scripts.policy_retrieval_benchmark
```

## LLM extraction
Environment variables (never commit them; `.env` is ignored):

| Variable | Meaning |
|---|---|
| `LLM_PROVIDER` | `none` (default, offline) or `gemini` |
| `LLM_API_KEY` | provider key |
| `LLM_MODEL` | default `gemini-3.5-flash-lite` |

```powershell
$env:LLM_PROVIDER = "gemini"; $env:LLM_API_KEY = "<key>"
python -m scripts.predict --split dev --system llm --out predictions/dev_llm.csv
```
Each response is stored in `data/llm_cache/` keyed by model, prompt version and bill text; commit that folder so the run repeats without a key. Changing `PROMPT_VERSION` in `extraction/llm_extract.py` invalidates the cache on purpose. With `LLM_PROVIDER=none`, `extract_bill(..., mode="auto")` uses the cache when it has the answer and the regex extractor otherwise; `mode="llm"` raises if neither is available.

## Running TEST (once, after the code freeze)
1. Labels and `data/eval_v2/SEAL.md` are committed by Member 1.
2. `python -m scripts.predict --split test --system llm --out predictions/test_llm.csv` (also `regex`, `majority`).
3. `python -m scripts.score --pred ... --labels data/eval_v2/test/labels.csv --out reports/test_<system>`.
Do not change code or labels after looking at the result.

## Common problems
- `connection refused`: `docker compose up -d postgres`; the container stops when Docker restarts.
- `relation "policy_rules" does not exist`: run `scripts.migrate_database`. Empty related passages: run `scripts.load_policy_rules`.
- Unexpected NEEDS_MORE_INFO on evaluation claims: the engine reads trips and approvals from the database, and the HISTORY load only includes trips referenced by history; run `scripts.load_eval_context --splits dev test`.
- `LLM_PROVIDER=gemini requires LLM_API_KEY`: set the key or use `LLM_PROVIDER=none`.
