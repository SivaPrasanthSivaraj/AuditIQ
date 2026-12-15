### test_majority

n = 60

| metric | value |
|---|---|
| decision accuracy | 0.483 (95% CI 0.362 to 0.607) |
| decision and rule accuracy | 0.167 |
| macro-F1 | 0.217 |
| false-approval rate | 0.000 (0 of 48 claims that should not be approved) |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| APPROVE | 0.000 | 0.000 | 0.000 | 12 |
| REJECT | 0.000 | 0.000 | 0.000 | 19 |
| NEEDS_MORE_INFO | 0.483 | 1.000 | 0.652 | 29 |

Confusion matrix (rows = label, columns = prediction)

| label \ predicted | APPROVE | REJECT | NEEDS_MORE_INFO |
|---|---|---|---|
| APPROVE | 0 | 0 | 12 |
| REJECT | 0 | 0 | 19 |
| NEEDS_MORE_INFO | 0 | 0 | 29 |

Accuracy by category

| group | n | accuracy |
|---|---|---|
| CAB | 15 | 0.533 |
| FOOD | 20 | 0.450 |
| HOTEL | 14 | 0.571 |
| TRAIN | 11 | 0.364 |

Accuracy by bill style

| group | n | accuracy |
|---|---|---|
| email_confirmation | 15 | 0.467 |
| handwritten | 15 | 0.200 |
| regional_dmy | 15 | 0.600 |
| thermal_ocr | 15 | 0.667 |
