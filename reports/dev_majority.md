### dev_majority

n = 120

| metric | value |
|---|---|
| decision accuracy | 0.375 (95% CI 0.293 to 0.464) |
| decision and rule accuracy | 0.092 |
| macro-F1 | 0.182 |
| false-approval rate | 0.000 (0 of 80 claims that should not be approved) |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| APPROVE | 0.000 | 0.000 | 0.000 | 40 |
| REJECT | 0.000 | 0.000 | 0.000 | 35 |
| NEEDS_MORE_INFO | 0.375 | 1.000 | 0.545 | 45 |

Confusion matrix (rows = label, columns = prediction)

| label \ predicted | APPROVE | REJECT | NEEDS_MORE_INFO |
|---|---|---|---|
| APPROVE | 0 | 0 | 40 |
| REJECT | 0 | 0 | 35 |
| NEEDS_MORE_INFO | 0 | 0 | 45 |

Accuracy by category

| group | n | accuracy |
|---|---|---|
| CAB | 30 | 0.433 |
| FOOD | 40 | 0.375 |
| HOTEL | 28 | 0.393 |
| TRAIN | 22 | 0.273 |

Accuracy by bill style

| group | n | accuracy |
|---|---|---|
| dev_invoice | 24 | 0.333 |
| dev_narrative | 24 | 0.458 |
| dev_pos | 24 | 0.417 |
| tpl_a | 24 | 0.458 |
| tpl_b | 24 | 0.208 |
