# ClaimGuard AI — Phase 2 code handoff

Phase 1 is sealed and verified. Phase 2 adds bounded offline TXT/PDF extraction, deterministic R00–R15 decisions, PostgreSQL migrations/history queries, global accepted-bill uniqueness, and atomic decision/audit persistence. At the user's request, the coding agent did not execute Phase 2 commands. The team ran the [Phase 2 runbook](docs/runbook_phase2.md): all 29 tests passed, the 50,000-row HISTORY load committed, live PostgreSQL checks passed, and an unlabelled DEV claim completed an idempotent end-to-end decision/audit transaction. Exact evidence is recorded in [PHASE2_STATUS.md](PHASE2_STATUS.md).

The repository still intentionally contains no frontend, HTTP API, LLM integration, RAG, threshold tuning, sealed predictions/scoring, query-plan performance claims, or guessed kickoff-rule changes.

The supplied organiser PDF was reviewed directly. No starter repository/template was present in the workspace or Downloads, so this work is isolated from the unrelated telecom project in the parent directory. The team should transplant or reconcile this directory with the official starter on hackathon day before Phase 2.

## Reproduce Phase 1

Python 3.11+:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
$env:PYTHONPATH = "src"
python -m scripts.generate_data --seed 20261214 --history-count 50000 --dev-count 110 --test-count 40
python -m scripts.render_documents
```

Then the independent custodian creates `data/generated/private/test_labels.jsonl` and runs:

```powershell
python -m scripts.merge_custodian_labels
python -m scripts.seal_test --policy policies/v1.yaml
python -m scripts.validate_data
python -m pytest
python -m scripts.seal_test --verify --policy policies/v1.yaml
```

Generation refuses to overwrite an existing private master. To reproduce from scratch, use a fresh clone/worktree or explicitly move the old generated directory aside after preserving any active seal. Never make label regeneration part of normal application startup.

## Contract boundaries

- Runtime claim forms are strict Pydantic models; unknown fields fail validation.
- Category details are a discriminated union for FOOD/CAB/HOTEL/TRAIN.
- Money uses Decimal and JSON decimal strings; timestamps require offsets.
- Policy YAML loads with `yaml.safe_load`, validates R00–R15, and accepts only whitelisted handler names.
- Public TEST JSONL never contains scenario/group metadata, document truth/overrides, source bill IDs, or expected labels.
- The private master and TEST labels are generator/evaluator artifacts, never prediction inputs.

See [DATA.md](DATA.md), [the human policy](policies/reimbursement_policy_v1.md), [Phase 2 architecture](docs/architecture_phase2.md), [the data model](docs/data_model_phase2.md), and [the Phase 2 runbook](docs/runbook_phase2.md).

