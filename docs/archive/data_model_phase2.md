# PostgreSQL data model — Phase 2

`employees`, `trips`, `trip_participants`, and `vendors` hold trusted synthetic master context. `claims` stores the strict incoming claim form. `bills` separately retains raw and validated extraction JSON alongside normalized query fields. `claim_status_events` is append-only history used with an as-of latest-status query.

`accepted_bill_registry` is the global correctness guard. Its primary key is SHA-256 of normalized vendor, invoice, bill date, and amount. Only an approved claim enters the registry. This avoids the incorrect design of a unique constraint on all submitted bills, which would prevent a corrected resubmission after rejection.

`decisions` stores one current result per claim with primary rule and every rule result. `audit_records` stores immutable decision payloads. `trusted_approvals` is separate from employee attachments. `request_idempotency` reserves a request key and digest for a later API layer.

Phase 2 candidate indexes are limited to demonstrated access patterns:

- `(employee_id, expense_date, category)` for daily claim selection;
- `(claim_id, effective_at DESC, event_id DESC)` for as-of latest status;
- partial `(bill_date, amount)` for bounded duplicate candidates;
- approval scope and claim-audit lookup indexes.

No performance improvement is claimed yet. Phase 3 must run `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` on the actual 50,000-row load before retaining or describing optional indexes as beneficial.

