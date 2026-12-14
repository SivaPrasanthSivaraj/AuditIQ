### dev_llm

n = 120

| metric | value |
|---|---|
| decision accuracy | 0.983 (95% CI 0.941 to 0.995) |
| decision and rule accuracy | 0.975 |
| macro-F1 | 0.983 |
| false-approval rate | 0.000 (0 of 80 claims that should not be approved) |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| APPROVE | 1.000 | 1.000 | 1.000 | 40 |
| REJECT | 1.000 | 0.943 | 0.971 | 35 |
| NEEDS_MORE_INFO | 0.957 | 1.000 | 0.978 | 45 |

Confusion matrix (rows = label, columns = prediction)

| label \ predicted | APPROVE | REJECT | NEEDS_MORE_INFO |
|---|---|---|---|
| APPROVE | 40 | 0 | 0 |
| REJECT | 0 | 33 | 2 |
| NEEDS_MORE_INFO | 0 | 0 | 45 |

Accuracy by category

| group | n | accuracy |
|---|---|---|
| CAB | 30 | 1.000 |
| FOOD | 40 | 1.000 |
| HOTEL | 28 | 1.000 |
| TRAIN | 22 | 0.909 |

Accuracy by bill style

| group | n | accuracy |
|---|---|---|
| dev_invoice | 24 | 0.958 |
| dev_narrative | 24 | 1.000 |
| dev_pos | 24 | 1.000 |
| tpl_a | 24 | 1.000 |
| tpl_b | 24 | 0.958 |
