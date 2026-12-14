# Phase 1 runbook

1. Confirm the official starter structure and prediction template. This workspace did not include them.
2. Review `policies/v1.yaml`, the Pydantic contracts, exact counts, scenario coverage, and all assumptions in `DATA.md` as a team.
3. Generate once with root seed `20261214`; the command refuses overwrite.
4. Render the 150 TXT/PDF pairs and inspect a sample from every category/layout.
5. Give the unlabelled TEST package and frozen policy to a label custodian. The implementation/tuning role must not view TEST label rows or class distribution.
6. The custodian writes the private label JSONL, performs the narrow merge, and records an aggregate-only review.
7. Create the seal and run validation/tests. Preserve the manifest in version control but keep generated large/private files out of Git according to the starter rules.
8. Stop for team review. Do not add decision logic, tune thresholds, or implement guessed kickoff changes.

If a seal verification fails, do not regenerate labels or edit expected outcomes. Identify whether policy, split, master, history, or public TEST bytes changed. Review the change with the custodian and create a new explicitly versioned seal only for an authorised policy/data revision.

