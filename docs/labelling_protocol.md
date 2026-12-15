# TEST v2 labelling protocol

The 60 TEST labels were proposed in six batches by isolated OpenAI Codex reviewers using only the frozen human-readable policy and public TEST review sheet. The reviewers were not given private generator intent, DEV labels, predictions, reports, implementation code, or decision-engine output.

Member 1 reviewed claims 1-30 batchwise. Claims 31-60 were not exhaustively reviewed row by row. Instead, Member 1 completed the repository's deterministic 15-claim audit sampled with seed `20261215`. Because Member 1 had previously seen proposed labels during batch review, this is recorded as a non-blind human audit rather than an independent blind audit. One sampled claim (`CLM-7F3042D3975E`) also received a disclosed AI-assisted cross-check.

The audit compared one final decision and primary rule per sampled claim against the proposed labels:

- claims audited: 15
- decision agreement: 15/15
- decision-and-primary-rule agreement: 15/15
- disagreements requiring resolution: 0

The audit evidence is preserved in `data/eval_v2/test/audit_sample.txt`, `audit_sheet.md`, `audit_human.csv`, `labels_audit.csv`, and `audit_summary.json`.

No private data, generator intent, TEST predictions, TEST scores, or model outputs were used to revise these labels. No TEST prediction had run when the labels were sealed. These labels must therefore be described as **AI-proposed and human-audited**, not as fully human-labelled.

- Record and seal date: 2026-12-15 (Asia/Kolkata)
- Batch 1: claims 1-10; AI-proposed and batchwise human-confirmed
- Batch 2: claims 11-20; AI-proposed and batchwise human-confirmed
- Batch 3: claims 21-30; AI-proposed and batchwise human-confirmed
- Batch 4: claims 31-40; AI-proposed
- Batch 5: claims 41-50; AI-proposed
- Batch 6: claims 51-60; AI-proposed
