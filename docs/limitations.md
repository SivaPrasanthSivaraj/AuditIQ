# Known limitations

Written from what we observed in this repository, not from a wish list.

## Evaluation and data
- All data is synthetic. Bills are generated from known facts by nine style renderers (five for DEV, four for TEST). TEST styles differ from DEV styles on purpose, but they are still templates written by the same team; real scans, OCR noise beyond a simple label-only simulation, handwriting and multi-page PDFs are not covered. See `docs/eval_set_v2.md`.
- DEV labels are the generator's intended label, computed by an oracle that applies the policy's priority lists. They test that the system agrees with the policy as written, not that the policy is right. TEST labels were proposed by an independent LLM annotator (OpenAI Codex) from the review sheet and the written policy, reviewed row by row by Member 1 for claims 1–30 only, and checked for claims 31–60 only through a seeded, non-blind 15-claim audit (`docs/labelling_protocol.md`); they are not hand-written human labels. A shared misreading of the policy by annotator and reviewer would not show up as an error, and 15 audited claims bound the label noise only loosely. The audit agreement is reported in `docs/evaluation.md`.
- The regex extractor was fixed using DEV errors, so its DEV score is optimistic. The honest generalisation estimate is the one-shot TEST score.
- The DEV and TEST claim mix is deliberately enriched with rule-violating cases and boundary amounts (about 20% within ±2% of a limit). It is not a natural prevalence, so accuracy here is not what a deployed system would see.
- n = 120 DEV and n = 60 TEST claims; confidence intervals are wide (Wilson 95% intervals are reported).
- **TEST findings (single run, not fixed afterwards).** regex-v2 found no total in 58 of 60 TEST bills (accuracy 0.600; it approved nothing), so the regex extractor is only reliable on the DEV styles it was fixed on. The LLM system had 2 false approvals out of 48 claims that should not be approved, both from engine rules: the R05 personal-purpose keyword list misses plain phrasings, and the R09 ownership check accepts a rider who is not the employee when group participants and any attached evidence exist. Rule precedence between R01, R02, R06, R07 and R14 differed from the annotator on four claims. Details: `docs/evaluation.md`.
- The LLM extractor used one prompt version (`extract-v1`) and one model; on DEV (`reports/dev_llm.md`) its two extraction errors were both TRAIN bills (a prose ticket with fields left null, and a vendor name missing its number, which defeated the duplicate key). Gemini model names change: `gemini-2.5-flash` stopped working for new keys during this project, so the cache is valid only for the model in `LLM_MODEL` / `DEFAULT_MODEL`.

## Policy engine (found on DEV)
- R05 treats a purpose as personal only when it contains a keyword from a fixed list. Purposes such as "Visiting relatives" contain none, so a personal trip with a plain phrase is not rejected (the one DEV error with gold extraction, claim CLM-841602495C0B). The TEST set has a disjoint pool of such plain phrases, so TEST accuracy will show this gap. We did not add DEV phrases to the list, because that would tune on the examples.
- R14 compares the claimed amount with the bill total. A claim correctly reduced by a refund or personal charge would be flagged as a mismatch, so the generator does not produce that case.
- `decisions.primary_rule_id` in `sql/001_schema.sql` is constrained to `R00`–`R15`; new policy rules need a migration that relaxes the check.

## Extraction
- `regex-v2` is a set of label patterns. Layouts it has not seen (different labels, languages, unlabelled totals) fall to NEEDS_MORE_INFO through R07, which is safe but costs accuracy.
- Some DEV prose styles omit fields that exist in the claim (for example the hotel city). Those fields stay empty; they are not guessed.
- The LLM extractor can only keep values that appear in the bill text, so it cannot repair a bill with a missing field.

## Retrieval
- The benchmark has 25 questions written by us; it is a sanity check of the retrieval step, not a held-out result. Full-text search and an `ILIKE` baseline are close on it (see `docs/evaluation.md`); no embedding retrieval was built.
- Retrieved passages do not influence the decision.

## System
- Attachments and internal approvals are simulated records, not authenticated documents.
- **Data layer.** Partitioning is a written design only (`docs/data_model.md`), not implemented or measured. `decisions.primary_rule_id` accepts only R00 to R15, so new policy rules need a migration. The 2–3 kickoff rules and the data-layer change announced for the hackathon are not implemented. Query-plan timings come from one laptop; the plan shapes and buffer counts are the evidence (`reports/query_plans.md`).
- **Deployment.** The repository contains a Render blueprint (`render.yaml`, `docs/deploy.md`) tested locally in a container; a live URL exists only if it is listed at the top of the README.
