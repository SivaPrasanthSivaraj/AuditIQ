# ClaimGuard: expense claim checker

> **Deployed URL:** _not deployed yet (placeholder, filled by Member 2 if a free-tier deploy succeeds)_

ClaimGuard reads a bill (text or PDF), extracts vendor, date, amount, category and GST number, checks the claim against a numbered reimbursement policy, and returns **APPROVE / REJECT / NEEDS_MORE_INFO** with the rule it relied on. Every decision is stored in PostgreSQL together with an audit record, in one transaction.

_Track A (Expense Claim Checker, LLM / RAG), ValueHealth AI/ML intern hackathon. This README is a skeleton during the build; every section below is filled only with what the repository actually contains._

## Quick start

Python 3.11+ and Docker are required.

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -e ".[test]"
copy .env.example .env
$env:PYTHONPATH = "src"
docker compose up -d postgres
python -m scripts.migrate_database
python -m scripts.generate_data --seed 20261214 --history-count 50000 --dev-count 110 --test-count 40
python -m scripts.load_database --split HISTORY
pytest -q
```

Integration tests against PostgreSQL: `$env:RUN_POSTGRES_TESTS="1"; pytest -q`.

## Approach
_To be written (Gate 8)._

## Data
_See [DATA.md](DATA.md). To be updated for evaluation set v2._

## Results on the dev set and the sealed test set
_To be written after evaluation (Gate 3 / 8)._

## Known limitations
_To be written (see `docs/limitations.md`)._

## Schema and index rationale, with query plans
_Owned by Member 1 (`docs/data_model.md`)._

## Who built what
_To be written (Gate 8)._

## Documentation
- [docs/archive/](docs/archive/): notes from the v1 pre-hackathon state (kept as history only)
- AI use: [AI_USAGE.md](AI_USAGE.md)
