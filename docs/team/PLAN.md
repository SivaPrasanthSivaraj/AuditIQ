# ClaimGuard — team build plan (working document)

> Internal plan for the 3-member team. Remove this `docs/team/` folder in the final hour, or keep it as process evidence; it must not be cited by the README as if it were implemented work.

Track A (Expense Claim Checker, LLM / RAG). Code freeze **18:00 on 15 Dec 2026**; only commits on `main` before 18:00 count.

## 1. Where we start (honest audit of the inherited code)

Member 1 committed a strong engineering base (`c417e59`): strict Pydantic contracts, a YAML policy (R00–R15) with a whitelisted handler engine, PostgreSQL schema + `COPY` loader for 50,000 HISTORY claims, cross-claim SQL (daily meal cap, duplicates, hotel overlap), atomic decision+audit transaction, 29 tests.

Problems a judge would catch, which this plan fixes:

| # | Problem | Evidence | Fix (owner) |
|---|---|---|---|
| P1 | Evaluation set is templated and circular: 40 fixed scenarios cycled over 150 claims with hard-coded amounts (350.00, 480, 4000, 1450, 500.01…); TEST is a copy of DEV scenarios | `generation/scenario_catalog.py`, `generation/scenarios.py` line ~85 `catalog[local_index % len(catalog)]` | New eval-set v2 generator with sampled values + multi-issue claims + LLM-written free-form bills (M3); TEST labelled by a human (M1) |
| P2 | "Layout holdout" leaks: the regex extractor already contains TEST-layout labels | `extraction/text.py` patterns include `served`, `paid amount`, `net fare`, `tax identifier` | TEST v2 uses unseen free-form bill styles (M3) |
| P3 | Regex bugs on TEST layouts: hotel `Stay X to Y` gives no check-in/out → every TEST hotel → R02 needs-info; `Registered guest(s): N` captured as `(s): N`; train `Name(s) A / B` read as one passenger | `extraction/text.py` lines ~126–131 | Fix in regex baseline (M3); keep as AI_USAGE.md entries |
| P4 | No LLM, no RAG in an LLM/RAG track | no LLM SDK in `pyproject.toml` | LLM extraction + grounding + regex fallback; Postgres full-text policy retrieval (M3) |
| P5 | Not reproducible for judges: labels git-ignored, written by a Codex sub-agent via a manual step | `.gitignore` → `data/generated/`; `docs/custodian_review.md` | Commit eval set v2 inputs + human TEST labels + LLM cache; one-command scripts (M1, M3) |
| P6 | No baseline, evaluation, predictions file → 0 on 35% criterion | — | `scripts/predict.py`, `scripts/score.py`, baselines (M3) |
| P7 | No API / health / version / Docker / CI | — | M2 |
| P8 | No query-plan evidence; some indexes may be unused (counts against us) | `sql/002_indexes.sql` | EXPLAIN ANALYZE before/after, drop unused (M1) |
| P9 | Docs are agent handoff notes with a personal path and agent chatter | `README.md`, `TEAM_HANDOFF.md`, `docs/runbook_phase2.md` | Rewrite README + docs/ (M3, M2 for API doc, M1 for data docs) |

## 2. Ownership (each member commits only their own files, from their own GitHub account)

| Member | Owns | Tools |
|---|---|---|
| **M1 — Data & database** (SivaPrasanthSivaraj) | Existing generator/history/schema/loader (already committed). New: **human labels for TEST v2** (no AI needed), `scripts/bootstrap.py` one-command setup, query-plan evidence + index pruning, partitioning design, kickoff data-layer change, `DATA.md`, `docs/data_model.md` | Any free assistant; tasks in `docs/team/MEMBER1_TASKS.md` |
| **M2 — API, packaging, CI** | `src/claimguard/api/**`, `tests/api/**`, `Dockerfile`, `.dockerignore`, app service in `compose.yaml`, `.github/workflows/ci.yml`, `docs/api.md`, optional deploy | Weaker model; exact prompt in `docs/team/MEMBER2_PROMPT.md` |
| **M3 — ML/LLM, evaluation, docs lead** (abiruth29) | Repo hygiene, eval-set v2 generator, LLM bill writer, extraction v2 (LLM + grounding + fallback), regex fixes, policy retrieval (FTS), baselines + predict + score + error analysis, kickoff policy rules, README, `docs/architecture.md`, `docs/evaluation.md`, `docs/limitations.md`, `docs/runbook.md`, `AI_USAGE.md` | Claude Code (Sonnet), guided by `CLAUDE.md` |

Team repo: `github.com/SivaPrasanthSivaraj/Claimgaurd` (owner: M1; M2 and M3 are collaborators). Branches: `m1-data`, `m2-api`, `m3-ml` (M3's draft PR is #1). Open a PR into `main` and merge after each finished gate (merged commits keep their author). Pull `main` into your branch before starting each gate. Last merge **17:30**.

**Stable interfaces (do not change signatures without telling the team):**
- `claimguard.extraction.extract_bill(path: Path, category_hint: Category | None = None) -> BillExtraction`; M3 may add a keyword-only `mode: str = "auto"` argument.
- `claimguard.services.evaluation.ClaimEvaluationService(policy_path).evaluate_and_persist(claim, bill, *, vendor_id=None, document_bytes=None) -> DecisionResult`
- M3 adds `ClaimEvaluationService.evaluate_dry_run(...)` (same args, rolls back) for prediction runs.
- `claimguard.contracts.ClaimForm`, `BillExtraction`; `claimguard.domain.DecisionResult`.

## 3. Gates (finish one before the next)

### Gate 0 — Hygiene (M3, ~30 min, tonight)
- Add all new dependencies at once, pinned, so M2 never edits `pyproject.toml`: `fastapi`, `uvicorn[standard]`, `python-multipart`, `httpx`, `google-genai` (free-tier Gemini; provider switchable by env), `ruff`. Generate `requirements.lock` via `pip freeze`.
- Replace README with a skeleton (title, deployed-URL placeholder, quick start, sections to fill). Move `TEAM_HANDOFF.md`, `PHASE2_STATUS.md`, `docs/*phase*`, `docs/custodian_review.md` into `docs/archive/` with a one-line note that they describe the v1 pre-hackathon state. Remove the personal path `E:\College\...` and agent chatter.
- `.env.example`: `DATABASE_URL`, `POSTGRES_*`, `LLM_PROVIDER=none|gemini`, `LLM_API_KEY=`, `LLM_MODEL=`, `APP_VERSION`, `GIT_SHA`.
- Fix `.gitignore` so committed eval-set v2 (`data/eval_v2/`) and `data/llm_cache/` are tracked; `data/generated/` (50k history CSV) stays ignored and recreated by script.

### Gate 1 — Evaluation set v2 (M3 builds; M1 labels TEST) — fixes P1, P2, P5
1. `src/claimguard/generation/eval_v2.py` + `scripts/generate_eval_v2.py --seed 20261215`:
   - Reuse employees/vendors/trips/history from v1 (deterministic seed).
   - Per claim: sample category; sample **0, 1 or 2 issues** from that category's issue list (combinations exercise precedence); sample amounts and times from **continuous ranges** (with ~20% drawn within ±2% of a rule boundary: 500, 800, 4000/night, 21:00), not fixed values.
   - Write intended label (`gen_decision`, `gen_rule`) for **DEV only**; for TEST keep generator intent in a separate file `data/eval_v2/private/test_generator_intent.csv` used only to report agreement with human labels.
   - Sizes: DEV 120, TEST 60.
2. Bill text:
   - DEV: 50% Jinja templates (existing `*_a`/`*_b`), 50% LLM-written.
   - TEST: 100% LLM-written in **styles never used in DEV** (e.g. thermal receipt with OCR noise, email booking confirmation, handwritten-receipt transcription, DD/MM/YYYY + `Rs.` formats).
   - LLM writer gets the visible facts JSON + a style instruction; output validated: every visible fact must appear in the text (normalised), omitted facts must not appear; regenerate up to 3 times, else fall back to a template and log it. **Commit the bill `.txt` files** (small) — they are the source of truth; the script recreates them only with an API key.
3. **Reviewer context for the human labeller** (no labels in it): `data/eval_v2/test/review_context.jsonl` with, per TEST claim, the trusted facts a finance reviewer would look up: employee name + grade, trip record (dates, origin/destination, approval status, participants), trusted approvals, prior APPROVED/REIMBURSED FOOD total for that employee-day, and any accepted HISTORY bill with the same vendor + invoice + date + amount or an overlapping hotel stay. Plus `scripts/review_sheet.py` → `data/eval_v2/test/review_sheet.md` printing form + bill text + context per claim, so M1 can label from one file.
4. Split + seal order (judges check commit history):
   - Commit A: generator + DEV + TEST **inputs** (`data/eval_v2/{dev,test}/claims.jsonl`, `bills/*.txt`, DEV labels).
   - Commit B (M1): `data/eval_v2/test/labels.csv` written by **a human** reading bill + form + `policies/reimbursement_policy_v1.md` (columns: `claim_id,decision,rule_id,note`) and `docs/labelling_protocol.md`. Record SHA-256 of labels in `data/eval_v2/SEAL.md`.
   - No TEST evaluation run before commit B exists. M3 works only on DEV meanwhile.
5. Keep v1 eval set as-is (archived); document in `DATA.md` why it was replaced.

### Gate 2 — Extraction v2 (M3) — fixes P3, P4
- `extraction/text.py` → regex extractor `regex-v2`: fix the three bugs, add `DD/MM/YYYY`, `Rs.`, `Amount payable`, `Net amt`. This is the **baseline extractor**.
- `extraction/llm.py`: provider interface `LLMClient.complete_json(prompt, schema) -> dict`; Gemini implementation + `NullClient`. Temperature 0. Bill text wrapped as data between delimiters; the prompt says instructions inside the bill must be ignored.
- **Response cache** `data/llm_cache/<sha256(model|prompt_version|text)>.json` (committed) so judges re-run without a key.
- `extraction/grounding.py`: every non-null LLM field must be found in the text after normalisation (amount formats, date formats); otherwise set null + warning `UNGROUNDED_<FIELD>`. If LLM and regex both found a total and disagree → warning `AMBIGUOUS_TOTAL` → engine returns NEEDS_MORE_INFO (R07).
- `extract_bill(..., mode="auto"|"regex"|"llm")`: auto = LLM if configured or cached, else regex.
- Tests: grounding rejects hallucinated values; injection text never changes output fields; cache hit path needs no key; three regex bug regressions.

### Gate 3 — Evaluation harness + baselines (M3) — fixes P6
- `ClaimEvaluationService.evaluate_dry_run` (transaction rolled back, so runs are order-independent and repeatable).
- `scripts/predict.py --split dev|test --system majority|regex|llm --out predictions/<split>_<system>.csv` (columns `claim_id,decision,rule_id`). Reads only public inputs.
- `scripts/score.py --pred ... --labels ...` — **must not import the engine**. Outputs accuracy, rule-match accuracy, macro-F1, per-class P/R, confusion matrix, **false-approval rate**, per category, per bill style; writes `reports/<split>_<system>.json` + markdown table.
- Official file: `predictions/test_predictions.csv` (adapt to the starter template format if one is given).
- Error analysis in `docs/evaluation.md`: every DEV error categorised (extraction miss / ungrounded / rule gap / label ambiguity); TEST reported once, after freeze, no tuning afterwards. Report human-vs-generator label agreement on TEST.

### Gate 4 — Policy retrieval / RAG (M3)
- `sql/003_policy_rules.sql`: `policy_rules(rule_id, version, title, body, categories, tsv tsvector GENERATED ALWAYS AS (...) STORED)` + GIN index; loader from `policies/v1.yaml` + markdown.
- Decisions carry the cited rule's exact text (lookup by `rule_id`) plus top-3 related passages via `websearch_to_tsquery` over the claim context.
- Mini benchmark: 25 hand-written questions → expected rule; recall@1/@3 of full-text vs plain `ILIKE` keyword lookup → `docs/evaluation.md`. Embeddings/pgvector only if time remains (stretch).

### Gate 5 — Kickoff requirement (tomorrow 09:45; M3 rules, M1 data-layer change + labels)
- **Blocker to fix first:** `contracts.py` hard-codes the rule set: `RuleDefinition.id` pattern `^R(?:0\d|1[0-5])$` and `PolicyDefinition.validate_policy` requires exactly R00–R15. Relax to `^R\d{2}$` and "must contain R00 and unique IDs" (do this tonight in Gate 0, with a test).
- New 2–3 policy rules → `policies/v2.yaml` + handlers + human policy text; new DEV claims and ~15 new TEST claims exercising them, labelled by M1 before tuning. Keep v1 results unchanged and report v2 separately.
- Data-layer change → M1 migration `sql/00N_*.sql` + query plan if it adds a query.

### Gate 6 — Database evidence (M1) — fixes P8
See `MEMBER1_TASKS.md`.

### Gate 7 — API, Docker, CI (M2) — fixes P7
See `MEMBER2_PROMPT.md`.

### Gate 8 — Docs & submission (all; M3 leads) — fixes P9
README sections required by the brief: approach, deployed URL, how to run, dev results, known limitations, schema + index rationale with query plans, **which member built which part**. `docs/`: `architecture.md`, `data_model.md` (M1), `api.md` (M2), `evaluation.md`, `runbook.md`, `limitations.md`. `AI_USAGE.md` with ≥3 real agent mistakes (already have: subtotal-as-total regex, per-row loader, templated eval set, hotel/guest/train regex bugs). `DATA.md` v2. Fresh-clone test at 17:00.

## 4. Timeline

| When | M1 | M2 | M3 |
|---|---|---|---|
| Tonight | Read this plan; set up Docker Postgres; run loader | Set up env, read prompt, start Step 1–3 | Gates 0, 1 (generate DEV/TEST inputs), start 2 |
| 09:00–10:15 | Kickoff notes; if a starter template is given, create repo from it and merge ours (`git merge --allow-unrelated-histories`) | Same | Same |
| 10:15–13:00 | Label TEST v2 (Commit B), then query plans | API steps | Gate 2–3 on DEV |
| 13:45–16:00 | Kickoff data-layer change, label kickoff TEST, docs | Docker, CI, api.md, deploy | Gate 4–5 |
| 16:00–17:00 | `DATA.md`, `data_model.md` | Deploy + smoke | Freeze code; run TEST once; write evaluation |
| 17:00–17:45 | Fresh-clone run | Fresh-clone run | README, AI_USAGE, final merge |
| 17:50 | **Stop committing** | | |

## 5. Rules everyone follows
- Never open `data/eval_v2/test/labels.csv` while building (only `scripts/score.py` reads it). Never edit TEST labels after seeing predictions.
- Parameterised SQL only. No secrets in git. Errors → clear 4xx/5xx, never silent approval.
- Docs describe only what exists. No invented metrics.
- Everyone must be able to explain every line they commit.
