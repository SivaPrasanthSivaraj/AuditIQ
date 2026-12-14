# AI usage log — Phase 1

Tool used: OpenAI Codex coding agent. A separate Codex sub-agent acted only as the TEST-label/split custodian and was instructed not to disclose labels or class distribution to the implementation role.

Actual issues caught so far:

1. The agent initially expected an official starter repository to be present. Inspection showed the workspace was an unrelated telecom project and Downloads contained only the organiser PDF/spec, so ClaimGuard was isolated in a new directory and this absence is documented for team review.
2. The agent attempted an isolated dependency install even though the user constrained self-installation. The environment approval policy rejected it. No global packages were changed; verification was moved to existing-library deterministic fallbacks and that limitation is recorded in `DATA.md`.

3. Independent pre-seal review found invalid synthetic GSTIN shape, layout-to-extraction visibility mismatches, scenario cross-rule interference, and missing trusted backing for some group/overlap cases. The custodian corrected the generator before labelling, regenerated the dataset, and re-sealed it. Aggregate evidence is recorded in `docs/custodian_review.md`; label content was not disclosed to the implementation role.
