### dev_regex_v1

n = 120

| metric | value |
|---|---|
| decision accuracy | 0.575 (95% CI 0.486 to 0.660) |
| decision and rule accuracy | 0.325 |
| macro-F1 | 0.543 |
| false-approval rate | 0.062 (5 of 80 claims that should not be approved) |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| APPROVE | 0.643 | 0.225 | 0.333 | 40 |
| REJECT | 1.000 | 0.486 | 0.654 | 35 |
| NEEDS_MORE_INFO | 0.483 | 0.956 | 0.642 | 45 |

Confusion matrix (rows = label, columns = prediction)

| label \ predicted | APPROVE | REJECT | NEEDS_MORE_INFO |
|---|---|---|---|
| APPROVE | 9 | 0 | 31 |
| REJECT | 3 | 17 | 15 |
| NEEDS_MORE_INFO | 2 | 0 | 43 |

Accuracy by category

| group | n | accuracy |
|---|---|---|
| CAB | 30 | 0.667 |
| FOOD | 40 | 0.575 |
| HOTEL | 28 | 0.429 |
| TRAIN | 22 | 0.636 |

Accuracy by bill style

| group | n | accuracy |
|---|---|---|
| dev_invoice | 24 | 0.417 |
| dev_narrative | 24 | 0.542 |
| dev_pos | 24 | 0.708 |
| tpl_a | 24 | 0.750 |
| tpl_b | 24 | 0.458 |
