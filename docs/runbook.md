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
Prerequisites: Member 1's 60 labels and `data/eval_v2/SEAL.md` are on `main`; Postgres is up with HISTORY loaded; `data/llm_cache/` holds a response for every TEST bill.

```powershell
# 0. LLM cache for TEST (needs a key; extraction only, no decisions, no labels). Skip if check_llm_cache exits 0.
python -m scripts.check_llm_cache --split test
$env:LLM_PROVIDER = "gemini"; $env:LLM_API_KEY = "<key>"; $env:LLM_MODEL = "gemini-3.5-flash-lite"
python -m scripts.warm_llm_cache --split test      # then commit data/llm_cache/, push, wait for CI
$env:LLM_PROVIDER = "none"

# 1. pull main, then check everything without running anything
git checkout main; git pull
python -m scripts.run_test_once --checks-only

# 2. the real run (refuses a second time)
python -m scripts.run_test_once
```
`run_test_once` checks, in order: on `main`, clean tree, `HEAD == origin/main`; the SHA-256 in `SEAL.md` against `labels.csv` (raw or LF-normalised, and every TEST claim is labelled); the LLM cache is complete; the database and TEST trusted context; the one-shot guard. Then it runs `predict` and `score` for `majority`, `regex` and `llm`, writes `predictions/test_<system>.csv`, `reports/test_<system>.json|md`, copies the pre-registered primary system (`llm`, set in the script before the run) to `predictions/test_predictions.csv`, and appends to `reports/test_run_log.jsonl`.

A second run is refused (log entry or existing `predictions/test_predictions.csv`) unless `--override-reason "<why>"` is given; the reason is written to the log, which is committed. A run that fails after starting also counts as a run. Only `scripts/score.py` opens the TEST labels. After the run: commit the outputs, then `python -m scripts.fill_test_results`. Do not change code or labels after looking at the result.

## Common problems
- `connection refused`: `docker compose up -d postgres`; the container stops when Docker restarts.
- `relation "policy_rules" does not exist`: run `scripts.migrate_database`. Empty related passages: run `scripts.load_policy_rules`.
- Unexpected NEEDS_MORE_INFO on evaluation claims: the engine reads trips and approvals from the database, and the HISTORY load only includes trips referenced by history; run `scripts.load_eval_context --splits dev test`.
- `LLM_PROVIDER=gemini requires LLM_API_KEY`: set the key or use `LLM_PROVIDER=none`.
