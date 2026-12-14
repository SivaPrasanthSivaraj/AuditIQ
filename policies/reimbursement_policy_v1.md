# ClaimGuard fictional reimbursement policy v1.0

Effective 1 January 2026. Currency: INR. Business timezone: Asia/Kolkata.

This is a fictional synthetic-data policy for the ValueHealth AI Track A exercise. It is not a ValueHealth policy, legal advice, tax guidance, or a promise that an attachment is authentic. The machine-readable source of truth is `policies/v1.yaml`; this document restates it for human review. All decisions must record every applicable rule result. A reliable established rejection takes precedence over unrelated missing evidence according to the priority lists in the YAML. Otherwise unresolved material evidence produces `NEEDS_MORE_INFO`. `R00` is used only when every mandatory applicable rule passes or is not applicable.

## Numbered rules

### R00 — Eligible claim

Approve only when every mandatory applicable rule has passed or is not applicable and no material evidence remains unresolved. Cite the relevant passed checks in the audit record. R00 never overrides another rule.

### R01 — Daily meal allowance

The total of approved or reimbursed FOOD claims for one employee on one local service date, including the current tax-inclusive claim, must be at most INR 800. A known excess is rejected. An unavailable amount or historical balance requires more information; history failure must never be treated as a zero balance. For v1 group meals, the cap applies to the claimant's full eligible paid amount.

### R02 — Hotel nightly room cap

Divide the tax-inclusive room-only HOTEL total by checkout-exclusive nights. A nightly rate above INR 4,000 requires a trusted approval specifically covering the over-limit hotel amount, granted before check-in. An established denied approval is rejected. Missing, late, fabricated, or unverifiable approval requires more information. The approval limit must cover the actual nightly rate.

### R03 — Cab time or airport eligibility

CAB service is eligible when the ride begins strictly after 21:00 local time, or when pickup/drop evidence proves an airport-related authorised business route. Exactly 21:00 is not after the threshold. If both conditions are known false, reject. If time or route evidence could change the outcome, request that specific information.

### R04 — Grade-based train class

Use the trusted employee grade. G1 permits SL, 2S, and CC. G2 also permits 3A and 3E. G3 also permits 2A and EC. Class 1A is ineligible in v1. A known ineligible class is rejected; unknown grade or class requires more information.

### R05 — Business authorisation

Every expense needs an approved business trip or verified local business authorisation and a business purpose. A confirmed personal purpose or denied authorisation is rejected. Missing or unverifiable authorisation requires more information. Claim-form assertions cannot approve their own trip.

### R06 — Duplicate reimbursement

Do not reimburse a bill already approved or reimbursed anywhere in the company. The exact normalized key comprises vendor, invoice reference, bill date, and amount; identical accepted document bytes may corroborate it. A confirmed duplicate is rejected across employees. A previous rejected attempt does not itself block a corrected resubmission. Other conflicts require review.

### R07 — Required bill fields

The bill must provide the common and category fields required to decide the applicable rules, a positive amount, INR currency, a covered policy version, and resolvable trusted identity context. GSTIN must be extracted when shown but is optional in v1. A displayed syntactically invalid GSTIN requires clarification; no external GST authenticity is claimed.

### R08 — Personal charges excluded

Minibar, alcohol, personal shopping, and other identified personal costs are ineligible. If the submitted claim includes known personal charges, reject it. A correctly reduced claim may proceed when the eligible net cost is clear. V1 does not automatically issue partial reimbursement; unclear itemisation requires more information.

### R09 — Traveller ownership

HOTEL and TRAIN claims require the eligible traveller to be identified by normalized exact name or by a corroborated name variant or booking. HOTEL company bookings need a guest list or equivalent trusted link. A named contradictory FOOD or CAB receipt also needs clarification. Fuzzy name similarity alone is never identity proof.

### R10 — Anonymous receipt evidence

Anonymous FOOD or CAB receipts up to and including INR 500 may rely on self-declaration plus matching authorised context. Above INR 500, require claimant-linked payment or booking evidence. A local cab without a ride/receipt reference requires corroborating payment evidence or a trusted authorised exception at any amount.

### R11 — Group claim evidence

Group claims require approved participants, documented eligible costs, and evidence that the claimant paid. A known unauthorised participant or cost is rejected; absent evidence requires more information. V1 permits one eligible payer to claim the full eligible group bill and does not support split-cost reimbursement.

### R12 — Trip date city and route alignment

FOOD and CAB service date and city must match approved trip or local context. HOTEL stay nights must be within the authorised interval; v1 permits checkout on the trip end date only. TRAIN route must be the authorised outbound or return route and journey date must fall within the trip. Unexplained mismatch requires clarification.

### R13 — Refund and cancellation net amount

A fully refunded or cancelled TRAIN, CAB, or HOTEL expense with no unrecovered eligible cost cannot be claimed. A partial refund reduces the eligible claim. A known recovered cost still claimed is rejected; contradictory or unclear refund evidence requires more information.

### R14 — Arithmetic and claimed amount reconciliation

The visible total must reconcile with available line items, subtotal, tax, discounts, and refunds within INR 0.01 after rounding. Claimed amount must equal the documented eligible net cost. Unexplained arithmetic or form-to-bill mismatch requires more information. Known personal or refunded costs are handled by R08 or R13.

### R15 — Near duplicate and overlap review

Similar vendor, reference, date, and amount combinations or overlapping HOTEL stays are review signals, not proof of fraud. Unresolved evidence produces `NEEDS_MORE_INFO`; fuzzy scores are not fraud probabilities and do not automatically reject a claim.

## Evidence and version notes

Employee attachments are submitted evidence, not independently authenticated proof. Trusted approvals and trip records are synthetic internal context in this prototype. Apply the policy version effective on the service date; for a multi-day hotel, v1 uses the check-in date. Missing facts remain unknown rather than being fabricated. Kickoff rules are intentionally absent from v1 and must be introduced as a separately reviewed v2 after the organisers announce them.

