# Prereg: bisect-tree recall on the qwen3-8b key dumps

Registered 2026-12-10.
Hypothesis: the bisect-tree index reaches recall@10 >= 0.85 at a token budget of 512.
Data and metric: as in notes/design.md.
Result: one table, budget against recall@10.
Pass bar: recall@10 at budget 512 >= 0.85.
The values that design.md marks as proposals or open questions are confirmed with the user before the full run.
