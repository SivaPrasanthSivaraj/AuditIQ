# Phase 2 architecture — code handoff

Phase 2 adds an offline extraction and deterministic decision path. It does not add a frontend, HTTP API, LLM, RAG, tuning, sealed scoring, or kickoff-policy guesses.

```text
ClaimForm + TXT/PDF
        |
        v
bounded offline extractor ----> grounded BillExtraction + warnings
        |
        v
PostgreSQL trusted context/history (as-of submitted_at)
        |
        v
mandatory R01-R15 handlers ----> deterministic precedence ----> DecisionResult
        |                                                        |
        +---------------- atomic transaction --------------------+
                     claim + bill + status + decision + audit
                     + accepted-bill registry on APPROVE
```

The bill text is never treated as an instruction. Prompt-like phrases become warnings. YAML chooses only a whitelisted handler; it cannot execute code or SQL. Every mandatory applicable rule runs—there is no top-k retrieval gate.

History is read before evaluation while holding an employee/day advisory transaction lock. The daily-food query selects each prior claim's latest status as of the new claim's `submitted_at`, preventing future-event leakage. Global exact duplicate identity is reserved in `accepted_bill_registry` only for approved claims, so rejected corrections do not consume a key. A concurrent uniqueness violation rolls back to a savepoint, re-reads accepted history, and re-evaluates as a duplicate.

Database unavailability raises an error from the connection boundary; it never becomes an empty history or silent approval.

Status: code written but not executed by the coding agent at the user's request. The team must run the commands in `docs/runbook_phase2.md` and return the complete output before Phase 2 is considered verified.

