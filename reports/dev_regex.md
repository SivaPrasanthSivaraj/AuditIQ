### dev_regex

n = 120

| metric | value |
|---|---|
| decision accuracy | 0.883 (95% CI 0.814 to 0.929) |
| decision and rule accuracy | 0.825 |
| macro-F1 | 0.886 |
| false-approval rate | 0.000 (0 of 80 claims that should not be approved) |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| APPROVE | 1.000 | 0.700 | 0.824 | 40 |
| REJECT | 1.000 | 0.943 | 0.971 | 35 |
| NEEDS_MORE_INFO | 0.763 | 1.000 | 0.865 | 45 |

Confusion matrix (rows = label, columns = prediction)

| label \ predicted | APPROVE | REJECT | NEEDS_MORE_INFO |
|---|---|---|---|
| APPROVE | 28 | 0 | 12 |
| REJECT | 0 | 33 | 2 |
| NEEDS_MORE_INFO | 0 | 0 | 45 |

Accuracy by category

| group | n | accuracy |
|---|---|---|
| CAB | 30 | 0.867 |
| FOOD | 40 | 0.975 |
| HOTEL | 28 | 0.714 |
| TRAIN | 22 | 0.955 |

Accuracy by bill style

| group | n | accuracy |
|---|---|---|
| dev_invoice | 24 | 1.000 |
| dev_narrative | 24 | 0.750 |
| dev_pos | 24 | 1.000 |
| tpl_a | 24 | 0.875 |
| tpl_b | 24 | 0.792 |
