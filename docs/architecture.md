# Architecture

```
bill text / PDF ──► extraction ──► BillExtraction ─┐
                    (regex-v2, or LLM + grounding)  │
claim form (ClaimForm) ─────────────────────────────┤
trusted context in PostgreSQL ──────────────────────┴─► policy_engine ──► DecisionResult
 (employee, trip, approvals, history)                    (deterministic)        │
                                                                                ▼
                                          policy_rules (full-text search) ──► cited rule text + related passages
                                                                                │
                                                          decision + audit row ◄┘  (one transaction)
```

## Where the LLM is used, and where it is not

| Step | Uses an LLM? | Why |
|---|---|---|
| Extract fields from bill text | optional (`LLM_PROVIDER=gemini`), regex fallback | bills vary in layout; this is what the model is good at |
| Write evaluation bill text (`generate_eval_v2 --writer llm`) | optional; the committed set uses deterministic style renderers | realistic variety; facts are checked against the claim afterwards |
| **Decide APPROVE / REJECT / NEEDS_MORE_INFO** | **never** | decisions must be reproducible and auditable; they come from `policies/v1.yaml` and whitelisted handlers |
| Explain the decision | no | the cited rule text is looked up, not generated |

Bill text is untrusted data. It is only ever passed to the model as data (see `SYSTEM_PROMPT` in
`extraction/llm_extract.py`), and a model answer is accepted only if it survives grounding.

## Modules (`src/claimguard/`)

| Module | Role |
|---|---|
| `contracts.py` | strict Pydantic models: `ClaimForm`, `BillExtraction`, policy definitions |
| `policy.py`, `policies/v1.yaml` | machine-readable policy R00–R15 with `reject_priority` / `needs_info_priority`; human text in `policies/reimbursement_policy_v1.md` |
| `extraction/text.py` | `regex-v2` extractor (the baseline and the fallback) |
| `extraction/llm.py` | provider interface, `NullClient`, `GeminiClient`, on-disk cache keyed by `sha256(model, prompt version, text)` |
| `extraction/llm_extract.py` | prompt, JSON schema, grounding, regex cross-check |
| `extraction/grounding.py` | a field is kept only if it literally appears in the bill text (amounts, dates, times, names, ids) |
| `extraction/service.py` | `extract_bill(path, category_hint=None, *, mode="auto")`; modes `regex`, `llm`, `auto` |
| `policy_engine/` | evaluates every rule and picks the primary rule by the priority lists |
| `retrieval/policy.py` | exact rule lookup plus PostgreSQL full-text related passages |
| `services/evaluation.py` | `ClaimEvaluationService.evaluate_and_persist(...)` (stores decision + audit) and `evaluate_dry_run(...)` (read-only, always rolled back; used for evaluation) |
| `db/` | repository (parameterised SQL only), connection |
| `generation/` | v1 history generator and the v2 evaluation-set generator |

## Extraction modes and failure behaviour

- `regex`: never calls a model.
- `llm`: raises if no provider is configured and the answer is not already cached.
- `auto` (default): LLM when a provider is configured or the answer is cached, otherwise regex. If an LLM run fails the result is the regex result plus an `LLM_FALLBACK_REGEX` warning.
- Grounding: any non-null LLM field that is not found in the bill text is set to null and an `UNGROUNDED_<FIELD>` warning is added. When the model's total disagrees with the regex total the bill gets `AMBIGUOUS_TOTAL`, which the engine turns into NEEDS_MORE_INFO through R07. A model can therefore make a claim *less* approvable, never invent an approval.
- An extraction exception in `scripts/predict.py` is recorded and scored as NEEDS_MORE_INFO / R07, never as an approval.

Every model answer is cached in `data/llm_cache/` (committed) so the evaluation reruns without an API key.

## Policy retrieval

`policy_rules` (migration `sql/003_policy_rules.sql`) holds one row per rule and version, with a generated `tsvector` (title weight A, body weight B) and a GIN index. After a decision, `services/evaluation.py` attaches `cited_rule` (exact text of the primary rule) and up to three `related_passages` ranked by `ts_rank_cd` on the reason and missing-evidence text. The text is explanation only; the decision is already fixed. If `policy_rules` is empty the decision is returned unchanged. Benchmark: `docs/evaluation.md`.

## Evaluation harness

`scripts/generate_eval_v2.py` → `scripts/predict.py` → `scripts/score.py` → `scripts/error_analysis.py`. `score.py` imports no engine code, so scoring cannot be influenced by the system under test. Details: `docs/evaluation.md`, `docs/eval_set_v2.md`.
