# Phase 2 status

Implemented as code:

- bounded local TXT/PDF extraction with evidence quotes and warnings;
- Decimal/date/GSTIN normalization and prompt-like-text isolation;
- deterministic mandatory R00–R15 handlers and documented precedence;
- typed trusted context, history evidence, rule results, and decision result;
- PostgreSQL schema, narrow candidate indexes, and parameterized as-of queries;
- global accepted-bill registry for cross-employee duplicate correctness;
- employee/day advisory lock, savepoint duplicate-race recovery, audit/status transaction, and idempotent result retrieval;
- HISTORY-only loader, migrations, one-claim CLI, unlabelled DEV smoke command;
- unit, SQL-contract, leakage-boundary, and opt-in PostgreSQL integration tests;
- Phase 2 architecture, data model, and runbook.

Not implemented in this phase:

- HTTP API or frontend;
- LLM provider or RAG retrieval;
- fuzzy-threshold tuning or sealed evaluation;
- query-plan performance claims;
- predictions or scoring;
- kickoff v2 rules/data change.

## Team-run verification evidence — 2026-12-14

The coding agent did not execute the Phase 2 commands. The team ran the documented commands and supplied these results:

- complete pytest suite: **29 passed**;
- PostgreSQL migrations: `001_schema.sql` and `002_indexes.sql` applied;
- bulk HISTORY load: 50,000 claims, 50,000 bills, 126,284 status events, and 33,560 accepted-bill keys committed;
- live integration checks: as-of history isolation, global accepted-key uniqueness, and nullable document-hash query passed;
- unlabelled DEV smoke: `APPROVE / R00`, with no missing evidence or extraction warning;
- idempotent retry counts remained one decision and one audit record;
- post-smoke database totals: 50,001 claims, 50,001 bills, 1 decision, 1 audit, 126,285 status events, and 33,561 accepted keys.

Execution status: **VERIFIED BY TEAM-RUN COMMANDS**. Phase 2 is complete. TEST predictions, private label inspection, sealed scoring, frontend/API, LLM/RAG, performance tuning, and kickoff v2 changes remain intentionally out of scope.
