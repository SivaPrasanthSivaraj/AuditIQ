# AuditIQ: expense claim checker

> **Deployed URL:** _not deployed yet_ (how to deploy to Render: [docs/deploy.md](docs/deploy.md))

AuditIQ reads a bill (text or PDF), extracts vendor, date, amount, category and GST number, checks the claim against a numbered reimbursement policy, and returns **APPROVE / REJECT / NEEDS_MORE_INFO** with the rule it relied on. Every decision is stored in PostgreSQL together with an audit record, in one transaction.

_Track A (Expense Claim Checker, LLM / RAG), ValueHealth AI/ML intern hackathon. Every statement below describes what this repository contains. The Python package and database are still named `claimguard` (renamed product, unchanged identifiers)._

## Quick start

Python 3.11+ and Docker are required. Full steps, the LLM setup and troubleshooting: [docs/runbook.md](docs/runbook.md).

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -e ".[test]"
copy .env.example .env
$env:PYTHONPATH = "src"
$env:DATABASE_URL = "postgresql://claimguard:change-me@localhost:5432/claimguard"
docker compose up -d postgres
python -m scripts.migrate_database
python -m scripts.generate_data --seed 20261214 --history-count 50000 --dev-count 110 --test-count 40
python -m scripts.load_database --split HISTORY
python -m scripts.load_eval_context --splits dev test
python -m scripts.load_policy_rules
pytest -q
uvicorn claimguard.api.app:app          # API on http://127.0.0.1:8000, interactive docs at /docs
```

Integration tests against PostgreSQL: `$env:RUN_POSTGRES_TESTS="1"; pytest -q`. No API key is needed: with `LLM_PROVIDER=none` the regex extractor and the committed `data/llm_cache/` are used.

## Approach

1. **Extract** the fields from the bill text (`extraction/`): a regex extractor (`regex-v2`) or, optionally, an LLM whose every field must be found verbatim in the bill (grounding) and whose total is cross-checked against the regex total. Bill text is untrusted; prompt-like text in a bill is ignored.
2. **Decide** with a deterministic policy engine (`policy_engine/`) that runs the numbered rules in `policies/v1.yaml` (R00–R15) against the claim, the extraction and trusted context in PostgreSQL (trip approvals, participants, accepted claim history). The primary rule is chosen by explicit priority lists. **The LLM never decides.**
3. **Cite and store**: the rule text is looked up from the `policy_rules` table (PostgreSQL full-text search supplies related passages) and the decision is written with its audit record in one transaction.

Design reasons and the failure behaviour (never a silent approval) are in [docs/architecture.md](docs/architecture.md).

## Data
50,000 synthetic HISTORY claims (v1 generator, seed `20261214`) back the duplicate, daily-cap and overlap checks. The evaluation set v2 (120 DEV, 60 TEST, disjoint bill styles) is described in [docs/eval_set_v2.md](docs/eval_set_v2.md); the v1 data card is [DATA.md](DATA.md).

## Results
Our own evaluation set, our own baselines. DEV (n = 120; labels are the generator's intent):

| System | Decision accuracy (95% CI) | False-approval rate |
|---|---|---|
| majority class | 0.375 (0.293–0.464) | 0.000 |
| regex-v1 (original extractor + engine) | 0.575 (0.486–0.660) | 0.062 |
| regex-v2 + engine | 0.992 (0.954–0.999) | 0.000 |
| LLM extraction (`gemini-3.5-flash-lite`) + engine | 0.983 (0.941–0.995) | 0.000 |

regex-v2 was fixed by reading DEV errors, so this DEV number is a development score.

**TEST** (n = 60, sealed before any prediction, run once after the code freeze; log: `reports/test_run_log.jsonl`). The baseline is the majority class; the submitted system (`predictions/test_predictions.csv`) is LLM extraction + engine, chosen in advance (see [docs/evaluation.md](docs/evaluation.md)).

| System | Decision accuracy (95% CI) | Decision + rule | Macro-F1 | False-approval rate |
|---|---|---|---|---|
| majority class (baseline) | 0.483 (0.362–0.607) | 0.167 | 0.217 | 0.000 (0/48) |
| regex-v2 + engine | 0.600 (0.474–0.714) | 0.333 | 0.436 | 0.000 (0/48) |
| LLM extraction + engine (submitted) | 0.917 (0.819–0.964) | 0.833 | 0.913 | 0.042 (2/48) |

**How far to trust the TEST labels:** they were proposed by an LLM annotator, not written by hand. Claims 1–30 were reviewed row by row by Member 1; claims 31–60 were checked only through a seeded 15-claim audit (agreement 15 of 15 on the decision, 15 of 15 on decision and rule), which was not blind and included one AI-assisted cross-check, so it is weak evidence. TEST scores measure fidelity to the written policy as read by that annotator ([docs/labelling_protocol.md](docs/labelling_protocol.md)). Error analysis: [docs/evaluation.md](docs/evaluation.md).

## Where the results are, and how to re-run them

| What | Where |
|---|---|
| Official TEST predictions (one decision and rule per claim) | `predictions/test_predictions.csv` (all three systems: `predictions/test_<system>.csv`, with reasons in `*_detail.jsonl`) |
| TEST and DEV scores, confusion matrices, per-style tables | `reports/test_*.md|json`, `reports/dev_*.md|json` |
| The single TEST run (commit, label hash, systems) | `reports/test_run_log.jsonl` |
| Query plans for the data layer | `reports/query_plans.md` |
| Split, seed and seal | `data/eval_v2/MANIFEST.json`, `data/eval_v2/SEAL.md`, `scripts/generate_eval_v2.py` |

No API key or database is needed to re-check the TEST numbers; this re-scores the committed predictions against the sealed labels and verifies the seal first:

```powershell
$env:PYTHONPATH = "src"
python -m scripts.score --pred predictions/test_predictions.csv --labels data/eval_v2/test/labels.csv --seal data/eval_v2/SEAL.md --out reports/rescore_test_llm
```

The output equals `reports/test_llm.json`. To regenerate DEV predictions after the Quick start (needs Postgres; `LLM_PROVIDER=none` uses the committed `data/llm_cache/`):

```powershell
python -m scripts.predict --split dev --system llm --out predictions/dev_llm.csv
python -m scripts.score --pred predictions/dev_llm.csv --labels data/eval_v2/dev/labels.csv --out reports/dev_llm
```

The TEST predictions are not meant to be regenerated: `scripts/run_test_once.py` refuses a second run without a logged override. Details: [docs/runbook.md](docs/runbook.md), [docs/evaluation.md](docs/evaluation.md).

## Known limitations
Summarised in [docs/limitations.md](docs/limitations.md): synthetic data and template bills, an engine keyword list that misses plain personal purposes (the one remaining DEV error), small n, the kickoff requirement (2–3 new policy rules and one data-layer change) is not implemented, regex-v2 does not generalise to the TEST bill styles (0.600 on TEST against 0.992 on DEV), two engine rule gaps behind the two TEST false approvals (R05 keywords, R09 corroboration), one prompt version, a 25-question retrieval benchmark on which full-text search is not clearly better than a keyword baseline.

## Schema and index rationale, with query plans
PostgreSQL, because each decision joins the claim to trusted records and to the employee's other claims, and the duplicate guard needs a uniqueness constraint that holds under concurrent requests. Cross-claim rules are SQL (`sql/queries/`), the decision and its audit record are written in one transaction, and the rule number is stored with every decision. Measured on the 50,000-claim HISTORY table ([reports/query_plans.md](reports/query_plans.md), reproduce with `python -m scripts.query_plans`):

| Query | Index | Buffers read with / without |
|---|---|---|
| daily meal total | `idx_claims_employee_date_category` | 48 / 4,204 |
| daily meal total (latest status) | `idx_status_latest` | 48 / 15,279 |
| duplicate check | primary key `canonical_key` | 4 / 517 |
| hotel overlap | `idx_claims_employee_date_category` | 69 / 4,224 |

One index that no query used (`idx_bills_date_amount`) was removed. A partitioning design for 50 million rows (hash by employee) is described, not implemented. Full rationale, tables, constraints and limits: [docs/data_model.md](docs/data_model.md).

## API
FastAPI service with `/health`, `/version`, `POST /v1/claims/evaluate`, `GET /v1/claims/{id}` and `GET /v1/policy/rules`; reference in [docs/api.md](docs/api.md). `docker compose up --build` starts the app and PostgreSQL (the database is empty: run the three load steps of the Quick start first, or use the Render route in [docs/deploy.md](docs/deploy.md), which loads data on first boot).

## Who built what
| Member | Built |
|---|---|
| Member 1 (SivaPrasanthSivaraj): data and database | Committed the Phase 1 base (`c417e59`: contracts, policy v1 and engine, PostgreSQL schema and index SQL, history generator and loader, `DATA.md`); the TEST labels file, with claims 1–30 reviewed row by row, the 15-claim label audit, `data/eval_v2/SEAL.md` and `docs/labelling_protocol.md`. _Not on `main` (to be filled by Member 1 only if delivered):_ query-plan evidence, `docs/data_model.md` |
| Member 2: API, packaging, CI | No commits from Member 2 are on `main`. The API, Dockerfile, compose app service, CI workflow and Render files were written by Member 3 (abiruth29) with AI assistance and are recorded under that account. |
| Member 3 (abiruth29): ML/LLM, evaluation, docs | evaluation set v2 generator, extraction v2 (regex-v2, LLM with grounding, cache), policy retrieval, baselines/predict/score/error analysis, API (`src/claimguard/api/`), Dockerfile, compose app service, CI workflow, `docs/api.md`, README, `docs/architecture.md`, `docs/evaluation.md`, `docs/eval_set_v2.md`, `docs/limitations.md`, `docs/runbook.md`, `AI_USAGE.md` |

The v1 policy engine, contracts and the Phase 1 data pipeline were written before the hackathon with an earlier agent (see [AI_USAGE.md](AI_USAGE.md)).

## Documentation
- [docs/api.md](docs/api.md), [docs/architecture.md](docs/architecture.md), [docs/data_model.md](docs/data_model.md), [docs/evaluation.md](docs/evaluation.md), [docs/eval_set_v2.md](docs/eval_set_v2.md), [docs/limitations.md](docs/limitations.md), [docs/runbook.md](docs/runbook.md), [docs/deploy.md](docs/deploy.md)
- AI use: [AI_USAGE.md](AI_USAGE.md)
