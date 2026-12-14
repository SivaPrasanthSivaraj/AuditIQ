# Member 2 — API, packaging and CI

**How to use this file:** work on branch `m2-api`. Paste **one STEP at a time** into your AI assistant (Gemini / Antigravity / any free model), together with the CONTEXT block below. Run the check command after every step. Commit when the check passes. Do not let the assistant edit files outside your list. If it tries, say no. You must be able to explain every line in the interview, so ask the assistant to explain anything unclear.

**Before you start:** accept Siva's collaborator invite for `github.com/SivaPrasanthSivaraj/Claimgaurd` (check your email). Install Python 3.11+, Git and Docker Desktop.

```
git clone https://github.com/SivaPrasanthSivaraj/Claimgaurd.git claimguard
cd claimguard
git config user.name "<your GitHub username>"; git config user.email "<your GitHub email>"
git checkout -b m2-api
python -m venv .venv; .venv\Scripts\Activate.ps1      # Windows PowerShell
pip install -e ".[test]"
pip install fastapi "uvicorn[standard]" python-multipart httpx ruff   # only if M3 has not merged Gate 0 yet
```

Database for local checks (Steps 1–3 and 5 need it; Step 4 does not):
```
copy .env.example .env
$env:PYTHONPATH = "src"; $env:DATABASE_URL = "postgresql://claimguard:change-me@localhost:5432/claimguard"
docker compose up -d postgres
python -m scripts.migrate_database
python -m scripts.generate_data --seed 20261214 --history-count 50000 --dev-count 110 --test-count 40
python -m scripts.load_database --split HISTORY
```
Every time you start work: `git pull origin main` into your branch first. Commit with your own account; push with `git push -u origin m2-api`.

---

## CONTEXT (paste this with every step)

> You are helping me build the HTTP API for **ClaimGuard**, a Python 3.11 project that checks expense claims against a reimbursement policy. Existing code you must **use but not modify**:
>
> - `claimguard.contracts.ClaimForm`: Pydantic v2 model of the claim form (strict, unknown fields rejected). Parse with `ClaimForm.model_validate_json(text)`.
> - `claimguard.contracts.Category`: enum FOOD/CAB/HOTEL/TRAIN. `ClaimForm.category` is one.
> - `claimguard.extraction.extract_bill(path: pathlib.Path, category_hint=None) -> BillExtraction`: reads a `.txt` or `.pdf` file **from disk** and returns extracted fields. Raises `ValueError` for bad/unsupported/too-large files.
> - `claimguard.services.evaluation.ClaimEvaluationService(policy_path: Path)`, method `evaluate_and_persist(claim, bill, *, vendor_id=None, document_bytes=None) -> DecisionResult`. Needs env var `DATABASE_URL`; raises `RuntimeError` if it is missing and `psycopg.OperationalError` if the database is down.
> - `claimguard.domain.DecisionResult`: Pydantic model with `claim_id, decision, primary_rule_id, reason, policy_version, ownership_status, rule_results, missing_evidence, extraction_warnings`. Serialise with `.model_dump(mode="json")`.
> - `claimguard.db.connection.transaction()`: context manager yielding a psycopg connection.
> - `claimguard.db.repository.ClaimRepository(connection).existing_decision(claim_id) -> DecisionResult | None`.
> - `claimguard.policy.load_policy(path: Path) -> PolicyDefinition`: has `.version` and `.rules` (each rule has `id, title, description, categories, enabled`).
> - The policy file is `policies/v1.yaml` (path from env `POLICY_PATH`, default `policies/v1.yaml`).
>
> Rules: use FastAPI. Never put secrets in code. Never log bill text or personal data, only claim_id, decision, rule id and timing. Use `logging`, not print. Every error returns JSON `{"error": "<code>", "detail": "<message>"}`. Use FastAPI dependency functions (`Depends`) for the service and the extractor so tests can replace them with `app.dependency_overrides`. Only create/modify the files I name in the step. Show complete file contents.

---

## STEP 1 — App skeleton, `/health`, `/version`
Files: `src/claimguard/api/__init__.py` (empty), `src/claimguard/api/app.py`, `src/claimguard/api/version.py`.

> Create a FastAPI app in `src/claimguard/api/app.py` exposed as `app` (title "ClaimGuard API", version from env `APP_VERSION`, default "0.2.0").
> 1. `GET /health`: open `transaction()` and run `SELECT 1`. Success → 200 `{"status": "ok", "database": "ok"}`. Any exception → 503 `{"status": "degraded", "database": "unavailable"}` (log the exception type only).
> 2. `GET /version` → 200 `{"commit_sha": ..., "app_version": ..., "policy_version": ..., "engine": "rules-v1", "extractor": ...}`. In `version.py` write `commit_sha()`: return env `GIT_SHA`, else env `RENDER_GIT_COMMIT`, else output of `git rev-parse HEAD` via `subprocess.run` with a 2-second timeout, else `"unknown"`. Cache it with `functools.lru_cache`. `policy_version` comes from `load_policy(...)`.version. `extractor` = env `EXTRACTION_MODE` default `"auto"` plus env `LLM_MODEL` if set.
> 3. Configure logging at INFO with a one-line format.

Check: `uvicorn claimguard.api.app:app --reload`, then open http://127.0.0.1:8000/docs and call both endpoints (health should be 503 if Postgres is not running; start it with `docker compose up -d postgres`).
Commit: `api: app skeleton with health and version endpoints`

## STEP 2 — `POST /v1/claims/evaluate`
Files: `src/claimguard/api/app.py`, `src/claimguard/api/deps.py`.

> In `deps.py` write `get_service()` returning a module-level cached `ClaimEvaluationService(Path(os.getenv("POLICY_PATH", "policies/v1.yaml")))` and `get_extractor()` returning the function `extract_bill`.
> Add `POST /v1/claims/evaluate` taking multipart form data: field `claim` (string containing ClaimForm JSON) and file `bill` (`UploadFile`).
> - Parse `claim` with `ClaimForm.model_validate_json`. On `pydantic.ValidationError` → 422 with `detail` = the error list (`e.errors(include_url=False)`, converted to strings if needed).
> - Allowed extensions `.txt` and `.pdf` only (check the **lower-cased suffix of the filename**; ignore the rest of the filename, never use it as a path). Otherwise 422 `unsupported_file_type`.
> - Read at most 5 MB + 1 byte; if larger → 413 `file_too_large`.
> - Write the bytes to `tempfile.NamedTemporaryFile(suffix=<the allowed suffix>, delete=False)`, call the extractor with `(Path(tmp), category_hint=claim.category)`, and always delete the temp file in `finally`.
> - Extractor `ValueError` → 422 `unreadable_bill`.
> - Call `service.evaluate_and_persist(claim, bill, document_bytes=data)`. `RuntimeError` or `psycopg.OperationalError` → 503 `history_unavailable` with detail "Claim was not decided because history is unavailable." (A claim must never be approved when the database is down.)
> - Success → 200 with `result.model_dump(mode="json")`. Log claim_id, decision, primary_rule_id, milliseconds.

Check: in `/docs`, submit a DEV claim: `claim` = the `claim_form` object of one line in `data/generated/dev/claims.jsonl` (or `data/eval_v2/dev/claims.jsonl` once it exists), `bill` = its `.txt` file. Also try a `.png` (expect 422) and broken JSON (expect 422).
Commit: `api: evaluate endpoint with validation and safe upload handling`

## STEP 3 — `GET /v1/claims/{claim_id}` and `GET /v1/policy/rules`
Files: `src/claimguard/api/app.py`.

> `GET /v1/claims/{claim_id}`: validate `claim_id` (1–64 chars, letters/digits/`-`/`_` only, else 422). Open `transaction()`, call `ClaimRepository(conn).existing_decision(claim_id)`. None → 404 `not_found`. DB error → 503. Else 200 with the decision JSON.
> `GET /v1/policy/rules`: return `{"version": ..., "rules": [{"id","title","description","categories","enabled"}...]}` from `load_policy`. Optional query `category` filters rules whose categories include it or are `"ALL"`.

Check: fetch the claim you evaluated in Step 2; fetch a random id (404); list rules.
Commit: `api: claim lookup and policy rules endpoints`

## STEP 4 — Tests (no database needed)
Files: `tests/api/__init__.py`, `tests/api/test_api.py`.

> Write pytest tests with `fastapi.testclient.TestClient`. Use `app.dependency_overrides` to replace `get_service` with a fake whose `evaluate_and_persist` returns a fixed `DecisionResult` (build one with `DecisionResult.model_validate({...})` using decision "APPROVE", primary_rule_id "R00", policy_version "1.0", ownership_status "SUFFICIENT", rule_results [], reason "ok", claim_id from the form), and `get_extractor` with a fake returning `BillExtraction()`. Use `monkeypatch` to make `transaction` raise for the health test. Tests:
> 1. `/version` returns 200 and has `commit_sha`.
> 2. `/health` returns 503 when the DB raises.
> 3. evaluate happy path → 200, decision APPROVE.
> 4. evaluate with invalid claim JSON → 422.
> 5. evaluate with `.png` → 422.
> 6. evaluate with 6 MB file → 413.
> 7. evaluate when fake service raises `RuntimeError` → 503 and body has no "APPROVE".
> 8. `/v1/claims/bad id!` → 422.
> 9. `/v1/policy/rules?category=FOOD` → 200, includes R01.
> Build a valid ClaimForm dict inside the test file (fields: claim_id, employee_id, grade "G1", trip_id, business_purpose, travel_start, travel_end, category "FOOD", claimed_amount "350.00", expense_date, submitted_at "2026-03-05T09:00:00+05:30", payment_method_declared "CARD", self_declaration true).

Check: `pytest tests/api -q` → all pass, then `pytest -q` (whole suite still passes).
Commit: `test: API unit tests with dependency overrides`

## STEP 5 — Opt-in smoke test against real Postgres
Files: `tests/api/test_smoke_postgres.py`.

> Skip unless env `RUN_POSTGRES_TESTS == "1"`. Using TestClient **without** overrides: `/health` → 200; evaluate the first DEV claim (read from the dev `claims.jsonl` and its bill file) → 200 with a decision in {APPROVE, REJECT, NEEDS_MORE_INFO}; posting the same claim again returns the same decision (idempotent); GET it back → 200.

Check: `docker compose up -d postgres`, migrate + load (README), then `$env:RUN_POSTGRES_TESTS="1"; pytest tests/api -q`.
Commit: `test: API smoke test against PostgreSQL`

## STEP 6 — Dockerfile and compose
Files: `Dockerfile`, `.dockerignore`, `compose.yaml` (**only add** an `app` service; do not change `postgres`).

> Dockerfile: `python:3.11-slim`; `ARG GIT_SHA=unknown` → `ENV GIT_SHA=$GIT_SHA`; copy `pyproject.toml`, `src/`, `policies/`, `sql/`, `scripts/`, `templates/`; `pip install --no-cache-dir .`; create and switch to a non-root user; `EXPOSE 8000`; `CMD` runs `uvicorn claimguard.api.app:app --host 0.0.0.0 --port ${PORT:-8000}` (use shell form so `$PORT` expands).
> `.dockerignore`: `.git`, `.venv`, `__pycache__`, `data/generated`, `_brief`, `.env`.
> compose `app` service: `build: {context: ., args: {GIT_SHA: ${GIT_SHA:-unknown}}}`, `ports: ["8000:8000"]`, `environment: DATABASE_URL: postgresql://${POSTGRES_USER:-claimguard}:${POSTGRES_PASSWORD:-change-me}@postgres:5432/${POSTGRES_DB:-claimguard}`, plus `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL` passed through from the host env, `depends_on: {postgres: {condition: service_healthy}}`.

Check: `docker compose up --build`, then http://localhost:8000/health and `/version`.
Commit: `build: Dockerfile and compose app service`

## STEP 7 — GitHub Actions CI
Files: `.github/workflows/ci.yml`.

> Workflow on `push` and `pull_request`: ubuntu-latest, Python 3.11, `pip install -e ".[test]"` plus `ruff`, then `ruff check --select E9,F63,F7,F82 .` (syntax errors and undefined names only, so old code does not fail the build), then `pytest -q`. Add a second job `postgres` with a `postgres:17` service (user/password/db `claimguard`/`change-me`/`claimguard`, health-check options), env `DATABASE_URL` and `RUN_POSTGRES_TESTS=1`, that runs `python -m scripts.migrate_database` then `pytest -q tests/integration`. If that second job fails because data is missing, set it to `continue-on-error: true` and tell the team.

Check: push the branch; the Actions tab shows green.
Commit: `ci: lint and test workflow`

## STEP 8 — API documentation
Files: `docs/api.md`.

> Write `docs/api.md` for a new engineer: base URL, the interactive docs at `/docs` and `/openapi.json`, then for each endpoint: method + path, purpose, request (fields, limits), example `curl` (for evaluate: `curl -F "claim=<claim.json" -F "bill=@bill.txt" http://localhost:8000/v1/claims/evaluate`), example response, every error code with its HTTP status. Describe only what the code actually does.

Commit: `docs: API reference`

## STEP 9 (stretch) — Deploy to Render free tier
1. Create a free Postgres (Render or Neon) from **your own account**; run `python -m scripts.migrate_database` and the bootstrap/load command against it with `DATABASE_URL` set locally.
2. Render → New Web Service → this repo → Docker. Env vars: `DATABASE_URL`, `LLM_PROVIDER=none` (or the key, if the team agrees). Render sets `RENDER_GIT_COMMIT` automatically, so `/version` shows the commit.
3. Check `/health` and `/version` on the live URL, then send the URL to M3 for the top of the README. Redeploy after the last merge before 18:00.

## When you finish each step
Open a PR `m2-api → main` (or update it), tell the team in chat what endpoints/files changed. Before 17:30 make sure everything you want counted is merged into `main`.
