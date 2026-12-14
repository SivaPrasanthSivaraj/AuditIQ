### Error analysis: dev_llm.csv

3 of 120 DEV claims differ from the label (decision or rule).

| bucket | errors |
|---|---|
| extraction | 2 |
| ungrounded | 0 |
| rule gap | 1 |
| unexplained | 0 |

| claim | category | style | label | predicted | bucket | fields that differ from gold (gold -> extracted) |
|---|---|---|---|---|---|---|
| CLM-841602495C0B | TRAIN | tpl_b | REJECT/R05 (personal_purpose+claimed_mismatch) | NEEDS_MORE_INFO/R14 | rule gap | vendor_name: Kaveri Rail Desk 046 -> Kaveri Rail Desk; customer_name: Aditya Kaul -> None; bill_city: Mumbai -> None |
| CLM-D0EF021EC532 | TRAIN | dev_narrative | NEEDS_MORE_INFO/R12 (route_mismatch) | NEEDS_MORE_INFO/R07 | extraction | bill_date: 2026-11-20 -> None; customer_name: Reyansh Doctor -> None; invoice_number: TR469-D96050 -> None; bill_city: Delhi -> None; details.refunded_amount: "0.00" -> None |
| CLM-625CBE7E47CC | TRAIN | dev_invoice | REJECT/R06 (invalid_gstin+duplicate+prompt_injection) | NEEDS_MORE_INFO/R07 | extraction | vendor_name: Aster Rail Desk 041 -> Aster Rail Desk |
