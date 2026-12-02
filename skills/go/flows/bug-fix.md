# Flow: fix a bug whose cause is unknown

The goal must cover the expected behavior and the actual behavior.

1. Cause: the `gostack:root-cause` skill. It reproduces the bug first.
2. Fix: the `gostack:tdd` skill. The repro becomes the first failing test.
3. Review: the `gostack:review` skill. The repro test is the oracle.
4. Report: the root cause, the fix, and the failing-then-passing output.
