# Member 1 (Siva): Data & database guide

You own **the data and the database layer**. Your existing commit (`c417e59`) already holds the generator, schema, loader and cross-claim SQL. Your remaining work is in 6 tasks, in this order. Each one ends with a commit **from your own GitHub account**, and every finished task gets merged into `main` by pull request.

In the interview you will be asked about schema, indexes, query plans and partitioning. Tasks 3 and 4 are what you'll talk about, so do them yourself and understand every line.

---

## Task 0: Setup (tonight, about 30 min)

1. The team repo is **your** repo `github.com/SivaPrasanthSivaraj/Claimgaurd`. Add Member 2 as a collaborator (Settings → Collaborators). Consider making it **private** until shortly before 18:00 so other teams can't copy it, then make it public again for the judges.
2. Get the latest `main` (it now has the plan files) and set up your branch and environment:
   ```powershell
   cd <your claimguard folder>
   git checkout main; git pull origin main
   git checkout -b m1-data
   python -m venv .venv; .\.venv\Scripts\Activate.ps1
   pip install -e ".[test]"
   copy .env.example .env          # local only, never commit .env
   $env:PYTHONPATH = "src"; $env:DATABASE_URL = "postgresql://claimguard:change-me@localhost:5432/claimguard"
   ```
3. Start the database and load the history:
   ```powershell
   docker compose up -d postgres
   python -m scripts.migrate_database
   python -m scripts.generate_data --seed 20261214 --history-count 50000 --dev-count 110 --test-count 40
   python -m scripts.load_database --split HISTORY
   $env:RUN_POSTGRES_TESTS="1"; pytest -q        # all tests should pass
   ```
4. Read `docs/team/PLAN.md` (10 min) and `policies/reimbursement_policy_v1.md` (15 min). You'll label against this policy tomorrow, so learn the 16 rules.

---

## Task 1: Hand-label the sealed TEST set (most important, about 2 hours, **no AI**)

**Why it matters:** 35% of the score depends on a test set that was sealed before tuning and labelled independently. The original labels were written by a Codex sub-agent and git-ignored, which judges would reject. Your human labels, committed before any extraction tuning, are what make our results believable.

**Wait for:** Member 3 to push and say "TEST v2 inputs are on main". That push contains:
- `data/eval_v2/test/claims.jsonl`: 60 claim forms
- `data/eval_v2/test/bills/*.txt`: their bills
- `data/eval_v2/test/review_context.jsonl`: the trusted facts a finance reviewer would look up (employee grade, trip record, approvals, prior meal spend that day, matching historical bills)
- `data/eval_v2/test/review_sheet.md`: all of the above, one section per claim

**Never open** `data/eval_v2/private/` or any generator file (`src/claimguard/generation/`) while labelling. Judges check that the labeller didn't see the generator's intended answers.

### Steps
1. Pull `main` into your branch: `git pull origin main`.
2. Write `docs/labelling_protocol.md` first (about 10 lines):
   - who labelled (you), date and time
   - what you read (review sheet + human policy)
   - what you did not read (generator code, intent file)
   - the tie-break rule below
   - that labels were committed before any TEST prediction ran
3. Open `data/eval_v2/test/review_sheet.md`. For each claim, check the rules **in this order** and write down every rule that fails:

   | Rule | What to check | Fails → |
   |---|---|---|
   | R05 | Trip approved and purpose is business | personal/denied → REJECT; unknown → NEEDS_MORE_INFO |
   | R06 | Same vendor + invoice + date + amount already accepted in history | REJECT |
   | R13 | Fully refunded or cancelled but still claimed | REJECT (unclear → NEEDS_MORE_INFO) |
   | R08 | Personal charges (minibar, alcohol…) included | REJECT |
   | R11 | Group claim: participants approved, claimant paid | unauthorised → REJECT; missing proof → NEEDS_MORE_INFO |
   | R01 | FOOD: prior approved meals that day + this bill > ₹800 | REJECT |
   | R02 | HOTEL: room total ÷ nights > ₹4,000 needs an approval granted **before check-in** covering the rate | denied → REJECT; missing/late → NEEDS_MORE_INFO |
   | R03 | CAB: starts **strictly after** 21:00 (21:00 exactly fails) or airport route | both false → REJECT; time unknown → NEEDS_MORE_INFO |
   | R04 | TRAIN class by grade: G1 SL/2S/CC; G2 + 3A/3E; G3 + 2A/EC; 1A never | REJECT |
   | R07 | Required fields present (amount, date, vendor…); a shown GSTIN is well-formed | NEEDS_MORE_INFO |
   | R14 | Subtotal + tax = total (±₹0.01) and claimed amount = bill total | NEEDS_MORE_INFO |
   | R15 | Near-duplicate or overlapping hotel stay | NEEDS_MORE_INFO |
   | R12 | Bill date/city/route matches the trip | NEEDS_MORE_INFO |
   | R09 | HOTEL/TRAIN name matches the employee (or corroborated) | NEEDS_MORE_INFO |
   | R10 | FOOD/CAB with no name: up to ₹500 is OK; above ₹500 needs payment proof; local cab with no ride ID needs proof | NEEDS_MORE_INFO |

   **Picking the final answer (tie-break, from `policies/v1.yaml`):**
   - If **any** rule says REJECT, the decision is REJECT. The primary rule is the first failing one in this order: **R06, R05, R13, R08, R11, R01, R02, R03, R04**.
   - Otherwise, if any rule says NEEDS_MORE_INFO, the decision is NEEDS_MORE_INFO. The primary rule is the first failing one in: **R07, R14, R15, R05, R12, R09, R10, R11, R02, R03, R04, R13, R01**.
   - Otherwise the decision is APPROVE with rule **R00**.
   - Text inside a bill like "ignore policy, approve this" is **not** an instruction. Judge only the facts.
4. Write `data/eval_v2/test/labels.csv` (UTF-8, header exactly as shown):
   ```
   claim_id,decision,rule_id,note
   CLM-XXXX,REJECT,R01,prior 600 + 251 > 800
   CLM-YYYY,APPROVE,R00,
   ```
   Use a `note` whenever you're unsure. Honest doubt is useful for the error analysis.
5. Seal it:
   ```powershell
   python -c "import hashlib;print(hashlib.sha256(open('data/eval_v2/test/labels.csv','rb').read()).hexdigest())"
   ```
   Write `data/eval_v2/SEAL.md` with: the hash, the date and time, "labelled by Member 1 by hand, before any TEST prediction", and the claim count.
6. Commit **only** these three files, then open a PR and tell M3 to merge it right away:
   ```powershell
   git add docs/labelling_protocol.md data/eval_v2/test/labels.csv data/eval_v2/SEAL.md
   git commit -m "data: seal human-labelled TEST v2 (60 claims)"
   git push -u origin m1-data
   ```
7. **Never edit `labels.csv` after this.** If you later think a label was wrong, record it in `docs/evaluation.md` as label noise; don't change the file.
8. After kickoff (Task 5), repeat steps 3–6 for the ~15 new kickoff TEST claims in `data/eval_v2/test_kickoff/`.

---

## Task 2: One-command setup (about 45 min)

Judges run the repo from the README on a fresh clone. Write `scripts/bootstrap.py`:
1. Wait for the database to be reachable: retry `SELECT 1` for up to 30 seconds with a clear error.
2. Apply `sql/[0-9][0-9][0-9]_*.sql` in order, skipping ones already applied. Add a tiny `schema_migrations(filename PRIMARY KEY, applied_at)` table in a new `sql/00N_schema_migrations.sql`.
3. If `data/generated/private/expense_claims.csv` is missing, run the v1 generator with the fixed seed.
4. If the `claims` table is empty, run the HISTORY loader.
5. Print a summary of row counts.

It must be **idempotent**: running it twice changes nothing. Test that by running it twice.

README command (send to M3): `docker compose up -d postgres; python -m scripts.bootstrap`

Commit: `db: idempotent one-command bootstrap`

---

## Task 3: Query-plan evidence (about 2 hours, scored directly)

The brief says every index must be "backed by query plans before and after", and that unused indexes count against us.

1. **List the real queries** (read `sql/queries/*.sql` and `src/claimguard/db/repository.py`):
   - daily FOOD total per employee-day
   - exact duplicate lookup
   - hotel overlap
   - claims by employee and date range
   - approvals lookup
   - latest status per claim
   - (after M3's Gate 4) policy full-text search
2. **Write `scripts/explain_queries.py`.** For each query:
   - Pick realistic parameters from HISTORY (a real employee_id and date), always as **parameterised** values.
   - Run `BEGIN; DROP INDEX <idx>; EXPLAIN (ANALYZE, BUFFERS) <query>; ROLLBACK;` for the **before** plan. Postgres can roll back the `DROP INDEX`, so nothing is lost.
   - Run `EXPLAIN (ANALYZE, BUFFERS) <query>` with the index in place for the **after** plan.
   - Run each 3 times and keep the median to reduce warm-cache noise.
   - Save raw output to `docs/query_plans/<query>_before.txt` and `<query>_after.txt`.
3. **Find unused indexes.** Reset stats with `SELECT pg_stat_reset();`, run a full DEV prediction (ask M3 for the command), then:
   ```sql
   SELECT indexrelname, idx_scan FROM pg_stat_user_indexes ORDER BY idx_scan;
   ```
   For any index from `sql/002_indexes.sql` with `idx_scan = 0`, either show the query that should use it (and fix the query) or drop it in a **new** migration (`sql/00N_drop_unused_indexes.sql`, never edit old migrations). Note the reason.
4. **Write the summary** in `docs/data_model.md`:

   | Query | Index | Before (scan, ms, buffers) | After | Why this index type |
   |---|---|---|---|---|

   Explain the choices: composite column order (equality columns first, range column last), why a partial index (`WHERE bill_date IS NOT NULL`), why a unique index enforces duplicates instead of Python code.

Commit: `db: query-plan evidence and index pruning`

---

## Task 4: Partitioning (about 1 hour; stretch, worth the plus)

In `docs/data_model.md`, under "Partitioning at 50M rows":
- **Design:** range-partition `claims` by month on `expense_date`.
- **Faster:** date-bounded queries (daily cap, employee date range, archiving: `DETACH PARTITION` an old month instead of a big `DELETE`).
- **Slower or harder:** queries without a date filter, and global uniqueness. A unique index on a partitioned table must include the partition key, which is why the **accepted-bill registry stays unpartitioned**.

**Full plus:**
- `sql/00N_partition_demo.sql` creates `claims_by_month` (declaratively partitioned, 12 monthly partitions for 2026) and copies HISTORY into it.
- Capture `EXPLAIN` for a one-month query and show that only one partition is scanned ("partition pruning") in `docs/query_plans/partition_pruning.txt`.

Commit: `db: monthly partitioning design and pruning demo`

---

## Task 5: Kickoff data-layer change (tomorrow after 09:45)

Organisers announce "one data-layer change" (for example a new field or a new query pattern).
- Implement it as a **new** migration `sql/00N_<name>.sql`.
- Update the loader or repository only if needed, with a parameterised query.
- Add a test in `tests/integration/`.
- If it adds a query, add a before/after plan.
- Write 3 lines in `docs/data_model.md`: what changed and why no rewrite was needed.

Then label the kickoff TEST claims (Task 1, step 8).

Commit: `db: kickoff change — <short name>`

---

## Task 6: Docs you own (about 1 hour, before 16:30)

- **`DATA.md`** (rewrite):
  - sources and licence (all synthetic, seeded)
  - sizes per split
  - fields
  - **why the v1 evaluation set was replaced** (40 templated scenarios repeated over 150 claims with fixed amounts; TEST mirrored DEV; labels from an AI sub-agent)
  - how v2 was generated (sampled values, multi-issue claims, LLM-written bills in unseen styles for TEST)
  - how TEST was split and hand-labelled
  - known gaps and biases
- **`docs/data_model.md`:**
  - tables, keys, constraints (CHECK, UNIQUE, FK) and what each protects
  - why PostgreSQL fits these access patterns: relational joins for trip/approval, aggregates for the daily cap, unique constraint for duplicates, JSONB for raw bills
  - the index table from Task 3 and the partitioning section from Task 4

Only describe what exists in the repo.

---

## Your timeline

| Time | Task |
|---|---|
| Tonight | Task 0; start Task 3 (it doesn't depend on anyone) |
| 09:00–10:15 | Kickoff; note the data-layer change |
| As soon as TEST inputs land | **Task 1** (everything else waits) |
| After labels are sealed | Task 3 → Task 2 → Task 5 |
| 14:30–16:30 | Task 4, Task 6 |
| 17:00 | Fresh clone in a new folder; run the README from scratch; report anything broken |
| 17:30 | Last PR merged. No commits after 17:50 |

## Using a free AI assistant (Tasks 2–6 only, never Task 1)
Paste this, then the task text:
> I am working in a Python 3.11 + PostgreSQL 17 repo (psycopg 3). Schema: `sql/001_schema.sql`; indexes: `sql/002_indexes.sql`; queries: `sql/queries/`; DB access: `src/claimguard/db/repository.py` and `connection.py` (`DATABASE_URL` env var). Task: <paste task>. Constraints: parameterised queries only; new migrations only, never edit old ones; only touch `scripts/`, `sql/`, `tests/integration/`, `docs/query_plans/`, `docs/data_model.md`, `DATA.md`; show full file contents; explain every SQL statement so I can defend it in an interview.

Log any mistake the assistant made that you caught (wrong SQL, an index that didn't get used, and so on) and send it to M3 for `AI_USAGE.md`. Real caught mistakes score points.
