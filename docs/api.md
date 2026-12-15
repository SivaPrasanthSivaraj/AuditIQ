# HTTP API

FastAPI app: `claimguard.api.app:app`. Interactive docs at `/docs`, schema at `/openapi.json`.

```powershell
$env:PYTHONPATH = "src"; $env:DATABASE_URL = "postgresql://claimguard:change-me@localhost:5432/claimguard"
uvicorn claimguard.api.app:app --reload          # http://127.0.0.1:8000
docker compose up --build                        # app + postgres, http://localhost:8000
```

Decisions come only from the deterministic policy engine. If claim history (the database) is unavailable the API answers **503** and never a decision, so an outage cannot become an approval. Logs contain the claim id, decision, rule id and timing only, never bill text.

Configuration (environment): `DATABASE_URL` (required), `POLICY_PATH` (default `policies/v1.yaml`), `EXTRACTION_MODE` (`auto` default, `regex` or `llm`), `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL` (see `docs/runbook.md`), `APP_VERSION`, `GIT_SHA`.

Every error has the shape `{"error": "<code>", "detail": ...}`.

## `GET /health`
200 `{"status": "ok", "database": "ok"}` after a `SELECT 1`; 503 `{"status": "degraded", "database": "unavailable"}` otherwise.

## `GET /version`
```json
{"commit_sha": "c7c1ff3...", "app_version": "0.2.0", "policy_version": "1.0", "engine": "rules-v1", "extractor": "auto"}
```
`commit_sha` is `GIT_SHA`, else `RENDER_GIT_COMMIT`, else `git rev-parse HEAD`, else `unknown`. `extractor` is the extraction mode, with `:<LLM_MODEL>` appended when a model is set and the mode is not `regex`.

## `POST /v1/claims/evaluate`
Multipart form: `claim` (the claim form as a JSON string) and `bill` (a `.txt` or `.pdf` file, at most 5 MB).

```powershell
curl -F "claim=<claim.json" -F "bill=@bill.txt" http://localhost:8000/v1/claims/evaluate
```
The claim form is the `claim_form` object of a line in `data/eval_v2/dev/claims.jsonl`; unknown fields are rejected. Only the lower-cased file-name suffix is used, never the name. The bill is written to a temporary file, extracted (`EXTRACTION_MODE`), and the temporary file is always deleted. The decision and its audit record are stored in one transaction; evaluating the same claim again returns the stored decision.

200 response (abridged):
```json
{"claim_id": "CLM-...", "decision": "NEEDS_MORE_INFO", "primary_rule_id": "R02", "reason": "Nightly room cost INR 6423.40 exceeds INR 4000.00 without a covering prior approval.",
 "policy_version": "1.0", "rule_results": [...], "missing_evidence": [...], "extraction_warnings": [],
 "cited_rule": {"rule_id": "R02", "title": "Hotel nightly room cap", "text": "...", "rank": null},
 "related_passages": [{"rule_id": "R11", "title": "...", "text": "...", "rank": 0.1}]}
```
`cited_rule` and `related_passages` come from the `policy_rules` table (`python -m scripts.load_policy_rules`) and are explanation only; if the table is empty they are absent/empty and the decision is unchanged.

| Status | `error` | When |
|---|---|---|
| 413 | `file_too_large` | bill larger than 5 MB |
| 422 | `invalid_claim` | claim JSON is invalid, incomplete or has unknown fields (`detail` lists the fields) |
| 422 | `unsupported_file_type` | suffix is not `.txt` or `.pdf` |
| 422 | `unreadable_bill` | extractor rejected the file (empty, too long, bad PDF) |
| 422 | `invalid_request` | form fields missing |
| 503 | `extractor_unavailable` | `EXTRACTION_MODE=llm` with no provider and nothing cached, or the LLM failed |
| 503 | `history_unavailable` | database unavailable; "Claim was not decided because history is unavailable." |

## `GET /v1/claims/{claim_id}`
Returns the stored decision (with `cited_rule`). `claim_id` must be 1-64 letters, digits, `-` or `_`.
404 `not_found`; 422 `invalid_claim_id`; 503 `history_unavailable`.

## `GET /v1/policy/rules`
`{"version": "1.0", "rules": [{"id", "title", "description", "categories", "enabled"}]}`. Optional `category=FOOD|CAB|HOTEL|TRAIN` keeps the rules whose categories include it or `ALL` (other values: 422 `invalid_request`).

## Tests
`pytest tests/api -q` (no database; the service and extractor are replaced with `app.dependency_overrides`). With `RUN_POSTGRES_TESTS=1` and a migrated database, `tests/api/test_smoke_postgres.py` also evaluates a real claim and removes the rows it created.
