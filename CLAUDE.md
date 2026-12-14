# CLAUDE.md — ClaimGuard (ValueHealth AI/ML intern hackathon, Track A)

## What this is
Expense claim checker: extract fields from bills → check against a numbered reimbursement policy → APPROVE / REJECT / NEEDS_MORE_INFO with the cited rule, stored with an audit record in PostgreSQL. Code freeze **2026-12-15 18:00**; the GitHub repo (`main`) is the only submission.

- Brief and scoring: `_brief/track_a.txt`, `_brief/hackathon_rules.txt` (local only, git-ignored). Read them before planning a gate.
- **Team plan: `docs/team/PLAN.md`.** It lists the audit findings P1–P9, the gates and who owns what. The person running this session is **Member 3 (ML/LLM, evaluation, docs lead)**: implement only M3 gates (0, 1, 2, 3, 4, 5-rules, 8-docs) unless told otherwise. M1 owns DB evidence and TEST labels (`docs/team/MEMBER1_TASKS.md`); M2 owns API/Docker/CI (`docs/team/MEMBER2_PROMPT.md`). Do not write their files.

## Scoring (what to optimise)
35% results on our own sealed test set **vs our own baseline** and split soundness (sealed before tuning, seed + split script committed). 25% approach and data reasoning (realistic data, justified schema/index choices). 20% evaluation and error analysis (honest, query-plan evidence). 20% code quality, docs, reproducibility (fresh clone runs from README; tests; health/version; docs match code).

## Hard rules
- Never read `data/eval_v2/test/labels.csv` or `data/eval_v2/private/**` except inside `scripts/score.py`. Never tune on TEST. Run TEST predictions once, after freezing code.
- Never invent metrics, query-plan numbers or features in docs. Docs describe only what the repo contains.
- LLM is used for extraction and bill-text generation only; **decisions stay deterministic** in `policy_engine`. Bill text is untrusted data (prompt-injection safe).
- Every LLM response is cached in `data/llm_cache/` (committed) so the evaluation re-runs without an API key. Provider via env: `LLM_PROVIDER=none|gemini`, `LLM_API_KEY`, `LLM_MODEL`.
- Parameterised SQL only. No secrets in git. Errors → explicit failure, never a silent approval.
- Keep stable interfaces (see PLAN §2): `extract_bill(path, category_hint=None, *, mode="auto")`, `ClaimEvaluationService.evaluate_and_persist(...)`.
- Small, focused commits with clear messages, authored by the user only: no `Co-Authored-By` trailers or AI attribution lines in commits or PRs. Never commit as another member.
- When you catch your own mistake (wrong regex, wrong assumption, failing test), note it for `AI_USAGE.md`.

## Commands
```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -e ".[test]"
$env:PYTHONPATH = "src"
docker compose up -d postgres
python -m scripts.migrate_database
python -m scripts.generate_data --seed 20261214 --history-count 50000 --dev-count 110 --test-count 40   # v1 history
python -m scripts.load_database --split HISTORY
pytest -q                                   # unit tests
$env:RUN_POSTGRES_TESTS="1"; pytest -q      # + integration
```
Python 3.11+ (uses `StrEnum`). Windows + PowerShell is the dev machine.

## Layout
`src/claimguard/` contracts, domain, policy loader, `extraction/`, `policy_engine/`, `db/`, `services/`, `generation/` · `policies/v1.yaml` (machine) + `.md` (human) · `sql/` migrations + `sql/queries/` · `scripts/` CLIs · `tests/` · `docs/`.
