# spam-compare

`data/train.csv` and `data/test.csv`: `text,label`, with label `spam` or `ham`.

Scoring rules:

- Accuracy = correct predictions / all scored test rows. If a classifier raises an error on a row, that row counts as wrong.
- Every classifier is scored on the same rows.
- A test row whose text is also in train.csv is removed before scoring. It would measure memory, not learning.
- All remaining test rows are scored. No sampling.

Run: `python3 compare.py` (each classifier takes about 1 to 2 minutes on purpose: the models call a slow tokenizer).
