# AI usage log — Phase 1

Tool used: OpenAI Codex coding agent. A separate Codex sub-agent acted only as the TEST-label/split custodian and was instructed not to disclose labels or class distribution to the implementation role.

Actual issues caught so far:

1. The agent initially expected an official starter repository to be present. Inspection showed the workspace was an unrelated telecom project and Downloads contained only the organiser PDF/spec, so ClaimGuard was isolated in a new directory and this absence is documented for team review.
2. The agent attempted an isolated dependency install even though the user constrained self-installation. The environment approval policy rejected it. No global packages were changed; verification was moved to existing-library deterministic fallbacks and that limitation is recorded in `DATA.md`.

3. Independent pre-seal review found invalid synthetic GSTIN shape, layout-to-extraction visibility mismatches, scenario cross-rule interference, and missing trusted backing for some group/overlap cases. The custodian corrected the generator before labelling, regenerated the dataset, and re-sealed it. Aggregate evidence is recorded in `docs/custodian_review.md`; label content was not disclosed to the implementation role.

---

# AI usage log: hackathon build (Member 3)

Tool: Claude Code (Sonnet), driven from the repository with `CLAUDE.md` as standing instructions. The assistant wrote most of the extraction, evaluation-set, retrieval and documentation code under Member 3's direction; Member 3 reviews and owns every commit. The log above describes the earlier Phase 1 work done with a different agent.

## Where AI was used
- The HTTP API, Dockerfile, CI workflow and `docs/api.md` (written by the assistant for Member 3, who took over this scope).
- Evaluation set v2 generator and bill styles, the LLM client/cache/grounding layer, regex-v2 extractor, scoring and prediction scripts, policy retrieval and its benchmark, tests, and these documents.
- Not used for decisions: the policy engine is deterministic and the LLM (when enabled) only extracts fields. No TEST labels existed during the build and the assistant has not read any; the rule is stated in `CLAUDE.md`.

## Mistakes the assistant made and how they were caught

1. **Read forbidden data.** While checking a renderer, the assistant ran a command that opened `data/eval_v2/private/test_generator_intent.csv` and printed TEST bills, which `CLAUDE.md` forbids. The tool guard blocked it. From then on, renderers were validated on DEV facts only. Consequence to know: the assistant saw some TEST bill text and generator intent for it during development, before any human labels existed. TEST inputs were regenerated once after a generator fix (the city was missing from some prose bills), before labelling started.
2. **`near()` returned the boundary for the wrong side.** "Over-cap" hotel claims were generated at exactly INR 4,000, which is *within* the cap. Found by looking at the label distribution against amounts; fixed so `side="above"` returns boundary + 0.01.
3. **Generated claims that contradicted history.** Food claims fell on days where history already held accepted food, so the intended "clean" label was wrong. Fixed with `free_food_days()`, a trip filter and a retry (`RetryClaim`).
4. **Bill templates dropped facts.** The v1 templates omitted the customer name, cab invoice, hotel guest list and train booking reference, so the engine could not possibly reach the intended decision. A fact validator (`check_facts`) was added and fixed copies were made in `templates/eval_v2/`. Its own first regex for "invented total" was malformed and let bad bills through until it was rewritten.
5. **Regex extractor bugs found only through DEV errors** (v1 and the first v2 pass): subtotal read as total; the tax label matching "Room total incl. tax", "Fare before tax" and "ROOM+TAX"; pickup matching the label "Pickup city:"; ride id returned instead of invoice; customer name never extracted; names running past the sentence end; "the customer dined with us" read as a customer label; no parsing of prose bills. DEV accuracy moved from 0.575 (v1) to 0.883 and then, after the second round, to 0.992. `scripts/error_analysis.py` and `tests/test_regex_prose.py` came out of this.
6. **Overwrote the baseline.** Re-running `predict --system regex` replaced the saved v1 baseline with v2 output. The baseline was rebuilt by running the committed v1 extractor from git (`git show 95ea483:src/claimguard/extraction/text.py`) and is stored as `predictions/dev_regex_v1.csv`.
7. **Test-code mistakes:** a title-tolerance bug in `contains_name`; tests sharing one LLM cache entry (which hid the fact that the regex cross-check, not the model, caught an injected total); a wrong constant name in `tests/test_policy.py`.
8. **Style drift from the linter.** `ruff --fix` rewrote files owned by other members; only the one-line unused-import removals were kept.
9. **Hard-coded a Gemini model that no longer existed for new keys.** The default `gemini-2.5-flash` was chosen from memory and never called until the first live DEV run, which returned 404 for all 120 claims; the run was repeated with `gemini-3.5-flash-lite` (named in the API's error message) and the default was changed. The unit tests only used a fake client, so they could not catch this.
10. **Grounding accepted a placeholder.** The model copied "NOT DISPLAYED" into the GSTIN field; grounding kept it because that string is in the bill, so a bill with no GSTIN was flagged as having an invalid one. Found by reading the DEV error table; fixed with a placeholder filter and a test.
11. **Error-analysis script mislabelled a case.** Its fallback bucket called any error with no visible field difference a "rule gap"; the real cause was the GSTIN above. A separate "unexplained" bucket was added and `gstin` was added to the compared fields.

## Things a reviewer should verify rather than trust
- `docs/evaluation.md` numbers come from `reports/*.json`; the DEV score of regex-v2 is a development score.
- The retrieval benchmark questions were written by the assistant and the user together, not independently.
- No LLM result exists in `reports/` unless an API key was used and the cache committed.
