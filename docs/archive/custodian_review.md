# Independent TEST custodian review

Reviewer role: separate Phase 1 split and label custodian. The reviewer used the frozen v1 policy, runtime-visible TEST claim forms and rendered bills, and only the trusted synthetic company/history context needed by the policy. Generator `scenario_type`, DEV labels, intended outcome fields, and existing `expected_*` fields were excluded from the review method.

## Aggregate result

- TEST claims independently reviewed: 40
- Private label rows merged into the single private master CSV: 40
- TEST category counts: FOOD 13, CAB 10, HOTEL 10, TRAIN 7
- DEV/TEST case-group overlap: 0
- Private label SHA-256: `3819736827163eaa16bf765cadb4d5e2cbb615491f3430891ea0d8019669b219`

No individual decision, primary rule, explanation, extraction target, class distribution, or scenario-to-label mapping is recorded in this report.

## Integrity checks

| Check | Result |
|---|---|
| Frozen policy loads through safe YAML and typed contracts | PASS |
| Policy contains unique R00 through R15 definitions | PASS |
| Every handler is in the explicit whitelist | PASS |
| Split contains exactly 110 DEV and 40 TEST claims | PASS |
| Opaque case groups do not cross DEV/TEST | PASS |
| TEST label IDs match the TEST input IDs exactly | PASS |
| Runtime TEST exports contain no generator/label metadata | PASS |
| Single private master contains all 50,150 rows and all 40 reviewed TEST labels | PASS |
| Generated bill inventory contains 150 text files and 150 text-based PDFs | PASS |
| Sampled PDF text contains the synthetic-use warning | PASS |
| Seal manifest covers all 81 TEST package files and verifies after creation | PASS |

## Pre-seal issues found and fixed

1. Synthetic tax identifiers initially failed the policy's own syntax rule. The generator now emits syntactically shaped, clearly fictional identifiers.
2. Some layout variants omitted fields that extraction truth treated as visible. Templates now render the contracted common and category-specific values.
3. Ordinary FOOD scenarios could inherit unrelated accepted meals on the same employee-day. The history anchor is now reserved and neutral FOOD contexts have no prior accepted meal balance.
4. Neutral CAB scenarios could also fail the time/airport rule. The neutral route is now airport-related, with timing failures retained only in timing scenarios and the local-reference case made otherwise eligible.
5. Hotel overlap and group-train cases initially lacked authoritative contextual backing. They now reference accepted history and authorised trip participants respectively.
6. One staged regeneration failed because a newly used standard-library module was not imported. The missing import was added, and the subsequent full regeneration and validation passed.
7. The first seal attempt mixed relative generated paths with an absolute project root. Path normalisation was corrected; seal creation and immediate verification then passed.

The split and labels were frozen only after these corrections and a clean aggregate validation. Kickoff rules and kickoff labels remain intentionally absent.
