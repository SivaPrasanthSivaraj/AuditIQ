# Data model

PostgreSQL 17 (Docker). Why a relational store: every decision joins a claim to trusted records (employee, trip, approvals) and to other claims of the same employee, and the duplicate check needs a uniqueness guarantee that survives concurrent requests. Both are what constraints, joins and transactions do; a document store would move that logic into application code. Schema: `sql/001_schema.sql`, indexes: `sql/002_indexes.sql`, policy text: `sql/003_policy_rules.sql`; `python -m scripts.migrate_database` applies them in order and can be repeated.

## Tables

| Table | Holds | Keys and checks |
|---|---|---|
| `employees`, `trips`, `trip_participants`, `vendors` | trusted master data | primary and foreign keys |
| `claims` | one row per claim, plus the claim form as `jsonb` | `category` in FOOD/CAB/HOTEL/TRAIN, `claimed_amount > 0`, `jsonb_typeof(claim_form) = 'object'` |
| `bills` | normalised vendor, invoice, date, amount, `raw_extraction` and `validated_extraction` as `jsonb` | unique `claim_id`, amount > 0, both JSONB columns must be objects |
| `claim_status_events` | status history (SUBMITTED ... APPROVED, REIMBURSED) with `effective_at` | status in the six allowed values |
| `trusted_approvals` | trusted approvals (for example `HOTEL_OVER_LIMIT`) | status APPROVED/PENDING/DENIED |
| `accepted_bill_registry` | one row per APPROVED or REIMBURSED bill, keyed by `canonical_key` | primary key `canonical_key` |
| `decisions` | decision, **`primary_rule_id`**, reason, `rule_results` | unique `claim_id`; decision in the three values; rule id pattern `R00`-`R15` |
| `audit_records` | what was decided, under which policy version, with the payload | JSONB payload must be an object |
| `request_idempotency` | request hash per idempotency key | unique `claim_id` |
| `policy_rules` | rule text per (rule id, version) for retrieval | generated `tsvector`, GIN index |

The rule number is stored with every decision (`decisions.primary_rule_id`), and the full per-rule results in `rule_results`, so each decision can be traced to a rule.

## Rules that span claims, in SQL

- **Daily meal cap** (`sql/queries/daily_food_total.sql`): sum of the employee's earlier FOOD claims on that day whose latest status as of the request is APPROVED or REIMBURSED, computed in the database (`SUM` with a `LATERAL` lookup of the latest status), not in a Python loop.
- **Duplicate bill** (`sql/queries/exact_duplicate.sql`): `canonical_key` is a hash of normalised vendor, invoice number, date and amount, stored as the primary key of `accepted_bill_registry`. Only accepted bills are in the registry, so a rejected attempt does not block the genuine bill. A duplicate returns REJECT with R06; two concurrent identical requests are resolved by the unique violation, which rolls back to a savepoint and re-evaluates against the registry.
- **Hotel overlap** (`sql/queries/hotel_overlap.sql`): accepted HOTEL claims of the same employee whose stay dates overlap, read from `validated_extraction`.

## One transaction per decision

`ClaimEvaluationService.evaluate_and_persist` opens one transaction, takes an advisory lock for the employee and day (so two meals on the same day cannot both pass the cap), evaluates, and writes the claim, bill, decision and audit record together. A failure anywhere rolls all of it back. `evaluate_dry_run` runs the same path and always rolls back; the evaluation uses it so results do not depend on claim order.

## Indexes, with query plans

Evidence: [`reports/query_plans.md`](../reports/query_plans.md), produced by `python -m scripts.query_plans` on the 50,000-claim HISTORY table (126,284 status events, 33,560 accepted bills). Each "without" plan comes from a rolled-back transaction that drops the index (or, for a primary key, turns index scans off), so nothing is changed. Buffer counts are stable between runs; millisecond timings vary (two runs of the same script gave 1.4 ms and 0.25 ms with the indexes, 114 ms and 13 ms without), so read the buffers first.

| Query | Index | Buffers with / without | Plan change |
|---|---|---|---|
| daily meal total | `idx_claims_employee_date_category (employee_id, expense_date, category)` | 48 / 4,204 | index scan -> sequential scan of `claims` |
| daily meal total | `idx_status_latest (claim_id, effective_at DESC, event_id DESC)` | 48 / 15,279 | the latest-status lookup per claim becomes a sequential scan of `claim_status_events` |
| duplicate check | primary key on `accepted_bill_registry.canonical_key` | 4 / 517 | index scan -> sequential scan (index scans turned off) |
| hotel overlap | `idx_claims_employee_date_category` | 69 / 4,224 | index scan -> sequential scan of `claims` |

`idx_approvals_scope` serves the approvals lookup (2,300 scans in the local statistics) and `idx_audit_claim_created` the audit read (3 scans). The report ends with the full `pg_stat_user_indexes` table.

**Pruned:** `idx_bills_date_amount` (partial index on bill date and amount) was in the first schema. The same statistics showed 0 scans while the other indexes had thousands, because no query filters bills by date or amount, so it was removed from `sql/002_indexes.sql` (2.2 MB and a write cost for nothing). Databases created before this change still have it; the report was generated before the removal and lists it with 0 scans.

**Not used, kept on purpose:** `idx_policy_rules_tsv` (GIN on the policy text) shows 0 scans because `policy_rules` has 16 rows and the planner correctly reads them sequentially. It is the index a larger policy corpus would need; at this size it makes no measurable difference. There is no GIN index on the `jsonb` columns: no query filters on JSONB keys (the hotel query reads two dates after the claim and bill are already selected), so an index there would be unused.

## Retrieval

The decision cites the rule's exact text from `policy_rules`, and PostgreSQL full-text search (`websearch_to_tsquery`, ranked by `ts_rank_cd`) supplies up to three related passages. On our 25-question benchmark it is **not clearly better** than an `ILIKE` keyword baseline (recall@1 0.60 against 0.68, recall@3 0.92 against 0.88; see `docs/evaluation.md`). Decisions never depend on retrieval.

## Partitioning design (not implemented, not measured)

The brief asks how claims would be partitioned at 50 million rows. This is a design, not something the repository does.

- **Partition `claims` by hash of `employee_id`** (for example 64 partitions), and give `bills`, `claim_status_events` and `decisions` the same column and partitioning so an employee's rows are in one place. The two cross-claim queries always filter on one employee, so each touches one partition (partition pruning), and the per-partition indexes are smaller.
- **Keys change.** A unique key on a partitioned table must contain the partition key, so the primary key becomes `(employee_id, claim_id)` and the foreign keys carry `employee_id` too. `accepted_bill_registry` is the global duplicate guard and its key (`canonical_key`) has no employee in it, so it stays a separate, unpartitioned table (or hash-partitioned on `canonical_key`, which is already a hash and is the column the lookup uses).
- **What it speeds up:** per-employee lookups (daily cap, hotel overlap), vacuum and index maintenance on smaller pieces.
- **What it slows or complicates:** anything without `employee_id` (reports by date range read every partition), cross-partition foreign keys and the key change above, and more objects to manage.
- **Alternative: range by month on `expense_date`.** It prunes the daily cap (the query has `expense_date = ...`) and makes retention easy (detach an old month), but the hotel query has no date predicate on `claims` and would probe every month. That is why hash is preferred for this workload.
- At 50,000 rows the plans above show the indexes already do the work; at 50 million the gain would come mainly from smaller indexes, cache locality and maintenance, and it would have to be measured before it is claimed.

## Known limits

- `decisions.primary_rule_id` only accepts `R00`-`R15` (`CHECK`). A policy with more rules needs a migration that relaxes it. The kickoff requirement (2-3 new rules and a data-layer change) is not implemented in this repository.
- Plan timings come from one laptop; the plan shapes and buffer counts are the evidence.
- The 50,000 HISTORY rows and the evaluation claims are synthetic (`DATA.md`, `docs/eval_set_v2.md`).
