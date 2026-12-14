### Error analysis: dev_regex.csv

1 of 120 DEV claims differ from the label (decision or rule).

| bucket | errors |
|---|---|
| extraction | 0 |
| ungrounded | 0 |
| rule gap | 1 |

| claim | category | style | label | predicted | bucket | fields that differ from gold (gold -> extracted) |
|---|---|---|---|---|---|---|
| CLM-841602495C0B | TRAIN | tpl_b | REJECT/R05 (personal_purpose+claimed_mismatch) | NEEDS_MORE_INFO/R14 | rule gap | bill_city: Mumbai -> None |
