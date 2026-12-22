# evalkit

Scores a model on the QA set by replaying recorded replies.

    python3 run_eval.py --model <name> [--shots N] [--limit N] [--seed N]

It writes runs/<model>.json. results.md is the table for the paper. All rows of a table must be comparable.
