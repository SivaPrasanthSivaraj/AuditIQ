# ClaimGuard AI — team handoff

**Handoff date:** 14 December 2026  
**Current milestone:** Phase 2 complete and team-verified  
**Next milestone:** Phase 3 — API, retrieval/evaluation evidence, query plans, and final packaging

## 1. Important context

The organiser's five-page Track A PDF and the detailed ClaimGuard build specification were reviewed. No official starter repository was present in the workspace; the parent directory contained an unrelated telecom project. ClaimGuard was therefore built in the isolated `claimguard/` directory. Before submission, merge this work carefully into the organiser's actual starter template and preserve its prediction format and required scripts.

The parent workspace was not a Git repository during development. No commit was created on behalf of another teammate. Each teammate must commit their own work from their own GitHub account during the event.

Do not implement guessed kickoff changes. The team must add the real 2–3 policy rules and actual data-layer change only after the organisers announce them.

## 2. Completed in Phase 1

### Typed contracts and policy

- Strict Pydantic runtime contracts for claim forms, bill extraction, category-specific details, trusted context, rule results, and decisions.
- Discriminated category models for FOOD, CAB, HOTEL, and TRAIN.
- Decimal money, ISO dates, offset-aware timestamps, and extra-field rejection.
- Complete machine-readable policy `policies/v1.yaml` covering numbered rules R00–R15.
- YAML is loaded with `safe_load`; handler names must be explicitly whitelisted.
- Human-readable policy is in `policies/reimbursement_policy_v1.md`.

### Reproducible synthetic data

- Root seed: `20261214` with independent deterministic RNG streams.
- One authoritative private master CSV with 50,150 rows.
- 1,000 fictional employees with exact grade mix: G1 550, G2 350, G3 100.
- 500 fictional vendors: FOOD 225, CAB 125, HOTEL 100, TRAIN 50.
- 10,000 generated trip/authorisation records; 9,899 are referenced by generated claims.
- HISTORY: 50,000 claims.
- DEV: 110 claims.
- Sealed TEST: 40 claims.
- Evaluation categories: FOOD 48, CAB 37, HOTEL 38, TRAIN 27.
- HISTORY categories: FOOD 22,500, CAB 12,500, HOTEL 10,000, TRAIN 5,000.
- 150 UTF-8 bill text documents and 150 text-based PDFs across eight layouts.
- Every document is marked `SYNTHETIC - NOT VALID FOR REIMBURSEMENT`.
- Public runtime exports exclude scenario names, case groups, generator truth, source bill IDs, and labels.

### Independent TEST custody and seal

- A separate custodian reviewed all 40 TEST cases against frozen policy v1.
- No individual TEST label, rule, reason, extraction target, or class distribution was exposed to the implementation role.
- DEV/TEST case-group overlap: 0.
- Seal covers policy, split assignment, private labels, private master, history fingerprint, and public TEST files.
- Seal verification passed for 81 TEST-package files.
- Label file SHA-256 recorded by the custodian: `3819736827163eaa16bf765cadb4d5e2cbb615491f3430891ea0d8019669b219`.
- Aggregate review: `docs/custodian_review.md`.
- Seal manifest: `data/manifests/test_seal.json`.

**Never open or use `data/generated/private/test_labels.jsonl` while implementing or tuning.** Normal runtime, prediction, and API code must never import or reference it.

## 3. Completed in Phase 2

### Offline extraction

- Bounded TXT and text-based PDF extraction.
- Maximum document size and PDF page count checks.
- Vendor, invoice reference, service date/time, category, city, GSTIN, subtotal, tax, total, and category details.
- Evidence quotes retained for material fields.
- Missing or ambiguous fields remain unknown.
- GSTIN syntax validation without claiming external authenticity.
- Arithmetic mismatch detection with Decimal values.
- Prompt-like bill text is reported as `PROMPT_LIKE_TEXT_IGNORED` and never treated as an instruction.
- No LLM integration and no OCR in the current phase.

### Deterministic decision engine

- Mandatory R01–R15 handlers execute for every claim; R00 is approval only after all applicable rules pass.
- Exact documented reject and needs-information precedence.
- Daily cumulative meal cap using trusted history.
- Hotel nightly cap and trusted prior approval checks.
- Cab airport/strictly-after-21:00 eligibility.
- Grade-based train class checks.
- Business authorisation, ownership, anonymous-receipt evidence, group claims, trip alignment, refunds, arithmetic, exact duplicates, near duplicates, and hotel overlaps.
- Every result contains rule status, decision where applicable, deterministic reason, actual/limit values, evidence claim IDs, and missing evidence.
- Database/history unavailability cannot silently become a zero balance or approval.

### PostgreSQL integrity layer

- Schema: `sql/001_schema.sql`.
- Candidate indexes: `sql/002_indexes.sql`.
- Parameterised as-of daily-food query.
- Parameterised exact-duplicate and hotel-overlap queries.
- Separate `accepted_bill_registry` provides global cross-employee uniqueness only for approved claims. Rejected attempts do not consume an invoice key.
- Employee/day advisory transaction lock before history evaluation.
- Atomic claim, bill, status event, decision, audit, and accepted-key persistence.
- Savepoint recovery for concurrent accepted-key conflicts followed by history re-read and deterministic re-evaluation.
- Existing decision retrieval makes identical claim-ID retries idempotent.
- HISTORY loader uses PostgreSQL `COPY`, not per-row inserts.

### Actual database load

The team ran the bulk loader and committed:

| Record | Count |
|---|---:|
| Employees | 1,000 |
| Vendors | 500 |
| Referenced trips | 9,899 |
| Trip participants | 11,477 |
| HISTORY claims | 50,000 |
| HISTORY bills | 50,000 |
| Status events | 126,284 |
| Accepted bill keys | 33,560 |

An unlabelled DEV smoke claim was then evaluated as `APPROVE / R00` with no missing evidence or extraction warnings. Repeating the smoke request returned the stored result without duplicating writes.

Post-smoke database totals:

| Table/record | Count |
|---|---:|
| Claims | 50,001 |
| Bills | 50,001 |
| Decisions | 1 |
| Audit records | 1 |
| Status events | 126,285 |
| Accepted bill keys | 33,561 |

## 4. Verification evidence

- Phase 1 dataset validation: passed on 50,150 master rows.
- Seal verification: passed.
- Reproducibility check: four core artifacts matched byte-for-byte across two fresh generations.
- Phase 2 non-database tests: 26 passed.
- Live PostgreSQL integration tests: 3 passed.
- Complete suite: **29 passed**.
- Tests include strict contracts, extraction grounding, prompt isolation, policy boundaries, precedence, leakage boundary, SQL contracts, as-of future-event isolation, accepted-key uniqueness, and nullable document-hash duplicate lookup.

The first extractor implementation incorrectly matched `Subtotal` as `Total`; the grounded extraction test caught it and the regex was anchored to explicit total labels. The first HISTORY loader used per-row statements and was stopped after proving too slow; it was replaced by transactional PostgreSQL `COPY` with per-table progress. Both are real AI/tooling mistakes worth retaining in the final `AI_USAGE.md` record.

## 5. Important files

| Area | Path |
|---|---|
| Project overview | `README.md` |
| Current verified status | `PHASE2_STATUS.md` |
| Synthetic data assumptions | `DATA.md` |
| AI usage log | `AI_USAGE.md` |
| Runtime contracts | `src/claimguard/contracts.py` |
| Trusted/decision contracts | `src/claimguard/domain.py` |
| Policy YAML loader | `src/claimguard/policy.py` |
| Numbered policy | `policies/v1.yaml` |
| Offline extraction | `src/claimguard/extraction/` |
| Deterministic engine | `src/claimguard/policy_engine/` |
| Database repository | `src/claimguard/db/` |
| Transactional workflow | `src/claimguard/services/evaluation.py` |
| Database schema/indexes | `sql/001_schema.sql`, `sql/002_indexes.sql` |
| Parameterised queries | `sql/queries/` |
| Bulk HISTORY loader | `scripts/load_database.py` |
| One-claim CLI | `scripts/evaluate_claim.py` |
| Unlabelled DEV smoke | `scripts/smoke_phase2.py` |
| Phase 2 architecture | `docs/architecture_phase2.md` |
| Data model | `docs/data_model_phase2.md` |
| Phase 2 runbook | `docs/runbook_phase2.md` |
| Tests | `tests/` |

## 6. Reproduce the verified Phase 2 state

Run from the `claimguard` directory:

```powershell
Set-Location "E:\College\Sem 7\CDOT\claimguard"
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = (Resolve-Path ".\src").Path
$env:DATABASE_URL = "postgresql://claimguard:change-me@localhost:5432/claimguard"
$env:RUN_POSTGRES_TESTS = "1"

docker compose up -d postgres
docker compose ps
python -m pytest -q -p no:cacheprovider
```

On a fresh database only:

```powershell
python -m scripts.migrate_database
python -m scripts.load_database --split HISTORY
```

The loader deliberately refuses to COPY into a database containing claims. Do not delete an existing database merely to rerun it; use a fresh disposable PostgreSQL database/volume when a clean load is required.

Local demo configuration uses the placeholder password `change-me`. Replace it outside a disposable local environment. `.env` is ignored and must never be committed.

## 7. What is intentionally not implemented

- FastAPI or another HTTP API.
- Health/version endpoints.
- Frontend or review UI.
- LLM provider integration.
- Policy RAG/full-text retrieval and citation endpoint.
- OCR for scanned PDFs.
- Fuzzy duplicate tuning or RapidFuzz candidate scoring.
- Baseline evaluator, prediction writer, sealed scoring, metrics, or error analysis.
- Query-plan benchmarks or claimed index speedups.
- Concurrent stress tests beyond accepted-key transaction handling.
- Kickoff policy v2 and its data migration.
- Official starter prediction format integration.

Do not claim any of these exists in README or submission documentation until it is implemented and verified.

## 8. Phase 3 implementation order

### Gate 1 — Official starter and kickoff reconciliation

1. Obtain the organiser's actual starter repository and prediction template.
2. Merge this directory without overwriting required starter interfaces.
3. Record the real kickoff rules and the one required data-layer change.
4. Add policy v2 and a proper migration only after team review.
5. Independently seal new kickoff TEST cases before tuning against kickoff DEV.
6. Preserve the original policy v1 data, labels, seal, and results unchanged.

### Gate 2 — Production API

Implement FastAPI endpoints:

- `POST /v1/claims/evaluate` for bill text or bounded TXT/PDF upload plus claim-form JSON;
- `GET /v1/claims/{claim_id}` for stored decision and audit;
- `GET /health` with database connectivity and no secrets;
- `GET /version` with real commit SHA, policy version, engine version, and extraction identifier.

Required API behaviour:

- clear 422 validation for malformed forms/files;
- size/type limits and path-traversal protection;
- no approval when database/history is unavailable;
- transaction reuse through `ClaimEvaluationService`;
- deterministic response contract from `DecisionResult`;
- idempotency tests;
- API smoke tests for text/PDF, missing fields, duplicate, retrieval, health, and version.

Do not build a frontend until the API and evaluation gates pass.

### Gate 3 — Policy retrieval evidence

1. Store numbered policy passages with version/category/mandatory metadata.
2. Implement PostgreSQL full-text lookup for explanation/discovery.
3. Always union retrieved passages with every mandatory applicable rule; retrieval must never skip enforcement.
4. Return rule IDs and exact policy metadata with decisions.
5. Compare full-text lookup with simple category lookup. Do not add embeddings unless actual evidence justifies them.

### Gate 4 — Evaluation without TEST leakage

Implement separate commands:

- simple local-rule baseline on DEV;
- full engine on DEV;
- unlabelled TEST prediction writer;
- independent scorer that never imports the prediction engine.

Required metrics:

- decision accuracy;
- joint decision/primary-rule accuracy;
- macro F1 and per-class precision/recall;
- confusion matrix;
- false approval rate;
- extraction field accuracy with present/missing slices;
- exact/fuzzy duplicate results;
- category/scenario slices;
- latency and infrastructure-error counts.

Freeze policy, extraction, engine, and thresholds before producing TEST predictions. Prediction code may read only public TEST claims/documents plus the permitted history snapshot. The scorer alone may read private TEST labels after predictions are written.

### Gate 5 — Database performance evidence

1. Run representative hit/miss queries on the actual 50,000-row database.
2. Capture raw `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` before/after evidence.
3. Repeat runs and distinguish cold/warm cache.
4. Demonstrate whether each optional index helps; drop unused optional indexes.
5. Save raw plans under `docs/query_plans/`.
6. Do not remove the accepted-bill correctness constraint for benchmarking; use a disposable comparison database.

### Gate 6 — Final packaging

1. Complete README with actual commands, actual metrics, actual limitations, and member ownership.
2. Complete `AI_USAGE.md` with at least three real observed mistakes and fixes.
3. Add architecture, API, evaluation/error analysis, runbook, limitations, and query-plan documentation.
4. Add Docker packaging for the app only after the local API is verified.
5. Run a fresh-clone reproduction.
6. Generate the official predictions file in the starter format exactly once after freeze.
7. Respect the organiser's final commit deadline and ensure every team member has meaningful commits.

## 9. Known limitations to preserve honestly

- Current PDFs are text-based; scanned PDFs require OCR and are not supported.
- Attachments and trusted approvals are synthetic and do not establish real-world authenticity.
- Anonymous stolen receipts without contradictory evidence cannot be reliably detected.
- Name normalization and ownership evidence remain simplified.
- Near-duplicate thresholds are not tuned and should produce review, not fraud certainty.
- PostgreSQL candidate indexes have correctness tests but no saved query-plan performance evidence yet.
- Synthetic performance will not establish real-world expense-fraud accuracy.
- No API, deployment, frontend, CI, LLM quota, or external GST verification has been verified.

## 10. Handoff safety checklist

- [ ] Do not expose or inspect sealed TEST labels during implementation/tuning.
- [ ] Do not pass scenario metadata or generator truth into runtime code.
- [ ] Do not regenerate/edit v1 TEST labels to improve results.
- [ ] Do not invent kickoff rules before announcement.
- [ ] Do not claim index speedups without raw query plans.
- [ ] Do not claim frontend/API/LLM/OCR/deployment exists before verification.
- [ ] Keep real secrets and `.env` out of Git.
- [ ] Keep large generated/private artifacts out of the submission repository unless the official starter explicitly requires them.
- [ ] Preserve one deterministic source master and derived exports.
- [ ] Stop and review each milestone before proceeding to the next gate.

