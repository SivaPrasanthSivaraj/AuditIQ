# Synthetic data card — Phase 1

## Scope and lineage

All records are fictional and generated locally from root seed `20261214`. There are no real people, employers, vendors, bills, GST registrations, bank details, or organiser data. A single private master CSV, `data/generated/private/expense_claims.csv`, is the authoritative generator artifact. Runtime JSONL and bill TXT/PDF files are derived from that CSV; they are not independent datasets.

Fixed RNG streams are SHA-256-derived for employees, vendors, trips, history, evaluation, split, and rendering. IDs are opaque UUID5-derived values. The time interval is fixed to 2026-01-01 through 2026-11-30 and timestamps use UTC+05:30. Amounts are sampled in integer paise and serialized to two decimal places.

## Frozen sizes

| Object | Count | Assumption |
|---|---:|---|
| Employees | 1,000 | G1/G2/G3 target mix 55%/35%/10%; eight synthetic base cities; no self-manager |
| Vendors | 500 | FOOD 225, CAB 125, HOTEL 100, TRAIN 50; deliberately similar name tokens |
| Trips/authorisations | 10,000 | 80% business trip, 20% local target; 1–5-day away trips; 85% approved, 10% pending, 5% denied target |
| HISTORY claims | 50,000 | FOOD 22,500; CAB 12,500; HOTEL 10,000; TRAIN 5,000 |
| DEV claims | 110 | FOOD 35; CAB 27; HOTEL 28; TRAIN 20 |
| TEST claims | 40 | FOOD 13; CAB 10; HOTEL 10; TRAIN 7 |

These proportions create a useful synthetic workload; they are not empirical estimates of any company. Frequent employee-day and vendor reuse occurs naturally, while opaque invoice references are unique unless a scenario intentionally points to an accepted historical anchor.

## Amount and evidence assumptions

- FOOD normally samples INR 100–650 with breakfast/lunch/dinner, 5% tax arithmetic, frequent anonymous customer names, and cash/card/UPI payment.
- CAB normally samples INR 150–900 with app/local provider type, route, time, 3–35 km, and mixed rider-name presence. Accepted history is policy-conditioned on an airport route or a start strictly after 21:00.
- HOTEL samples 1–5 nights constrained by the trip and INR 1,500–4,000 per night for ordinary accepted history. Periodic over-limit records become pending/rejected rather than being forced into accepted status.
- TRAIN fare is correlated with class using fixed class bases plus bounded variation. Accepted class choices are conditioned on trusted grade; periodic 1A cases are rejected.
- Approved/reimbursed HISTORY food totals are accumulated during generation and never exceed INR 800 per employee/service date. Accepted invoice keys are unique.
- Final HISTORY status is derived from trip approval and policy validity first, then from a target operational mix. Invalid records are never assigned an accepted status merely to hit a quota.
- Missing/ambiguous evaluation fields, arithmetic conflicts, duplicates, boundary amounts/times, ownership conflicts, refunds, group evidence, and prompt-like bill text are explicit mutations of otherwise linked base facts.

## Documents

Only the 150 evaluation claims receive documents. Each receives UTF-8 bill text and a text-based PDF. There are two layouts per category (eight total). TEST uses the `*_b` layout family and DEV uses `*_a`, creating a layout holdout. Every document is marked `SYNTHETIC - NOT VALID FOR REIMBURSEMENT`; filenames and content omit scenario names, split labels, expected decisions, and rule labels.

The primary renderer is pinned ReportLab invariant mode. This workspace could not install packages under its approval policy, so the recorded verification run used the existing pypdf deterministic text-PDF fallback. Both produce extractable text; the seal hashes the actual bytes. Faker is likewise primary, with a deterministic built-in fictional-name fallback for restricted offline verification.

## Split and sealed labels

The split script sorts opaque case groups by a seeded SHA-256 key and selects exact per-category TEST quotas. No case group crosses DEV/TEST. Current Phase 1 cases use one evaluation claim per group; the grouping contract prevents future paired attempts from splitting. TEST runtime exports contain claim forms and document paths only. Generator/evaluator metadata and labels remain in the private master.

An independent custodian reviews the frozen policy and visible TEST facts, writes exactly 40 private labels, and merges them with a command that prints only a count. The implementation agent does not inspect label rows or class distribution. The seal records SHA-256 hashes of policy, split assignments, private labels, master, history fingerprint, and all public TEST files.

## Known gaps and bias

Synthetic rules make labels cleaner than real finance review. Attachments and internal approvals are simulated and not authenticated. Anonymous stolen receipts with no visible contradiction remain undetectable. The city list, fare ranges, tax arithmetic, grades, names, and travel patterns are narrow assumptions. PDFs contain text and do not test OCR. Scenario coverage is deliberately enriched and is not a natural prevalence distribution. No conclusion from this data should be treated as real-world fraud accuracy.

Kickoff changes are intentionally absent. The team must add v2 policy/data assumptions and independently seal new cases only after the organisers announce the actual changes.

