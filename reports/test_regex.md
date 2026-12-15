### test_regex

n = 60

| metric | value |
|---|---|
| decision accuracy | 0.600 (95% CI 0.474 to 0.714) |
| decision and rule accuracy | 0.333 |
| macro-F1 | 0.436 |
| false-approval rate | 0.000 (0 of 48 claims that should not be approved) |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| APPROVE | 0.000 | 0.000 | 0.000 | 12 |
| REJECT | 0.769 | 0.526 | 0.625 | 19 |
| NEEDS_MORE_INFO | 0.553 | 0.897 | 0.684 | 29 |

Confusion matrix (rows = label, columns = prediction)

| label \ predicted | APPROVE | REJECT | NEEDS_MORE_INFO |
|---|---|---|---|
| APPROVE | 0 | 0 | 12 |
| REJECT | 0 | 10 | 9 |
| NEEDS_MORE_INFO | 0 | 3 | 26 |

Accuracy by category

| group | n | accuracy |
|---|---|---|
| CAB | 15 | 0.533 |
| FOOD | 20 | 0.650 |
| HOTEL | 14 | 0.643 |
| TRAIN | 11 | 0.545 |

Accuracy by bill style

| group | n | accuracy |
|---|---|---|
| email_confirmation | 15 | 0.467 |
| handwritten | 15 | 0.467 |
| regional_dmy | 15 | 0.733 |
| thermal_ocr | 15 | 0.733 |
