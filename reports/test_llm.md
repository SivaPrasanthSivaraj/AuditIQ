### test_llm

n = 60

| metric | value |
|---|---|
| decision accuracy | 0.917 (95% CI 0.819 to 0.964) |
| decision and rule accuracy | 0.833 |
| macro-F1 | 0.913 |
| false-approval rate | 0.042 (2 of 48 claims that should not be approved) |

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| APPROVE | 0.857 | 1.000 | 0.923 | 12 |
| REJECT | 1.000 | 0.789 | 0.882 | 19 |
| NEEDS_MORE_INFO | 0.903 | 0.966 | 0.933 | 29 |

Confusion matrix (rows = label, columns = prediction)

| label \ predicted | APPROVE | REJECT | NEEDS_MORE_INFO |
|---|---|---|---|
| APPROVE | 12 | 0 | 0 |
| REJECT | 1 | 15 | 3 |
| NEEDS_MORE_INFO | 1 | 0 | 28 |

Accuracy by category

| group | n | accuracy |
|---|---|---|
| CAB | 15 | 0.867 |
| FOOD | 20 | 0.950 |
| HOTEL | 14 | 0.857 |
| TRAIN | 11 | 1.000 |

Accuracy by bill style

| group | n | accuracy |
|---|---|---|
| email_confirmation | 15 | 0.933 |
| handwritten | 15 | 0.867 |
| regional_dmy | 15 | 1.000 |
| thermal_ocr | 15 | 0.867 |
