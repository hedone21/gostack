# Flow: find the cause and fix it

Use this when something is wrong and the cause is unknown: a bug, or a number below the target (performance, or another measured value).

The goal must cover the expected result and the actual result. For a measured number, it must also cover the target and the measurement conditions.

1. If the problem is a measured number, in order:
   - Prepare the measurement (script, profiling, smoke test): the `gostack:experiment` skill, prepare phase.
   - Review the method: the `gostack:review` skill.
   - Take the baseline: the `gostack:experiment` skill, run phase.
   A bug needs no measurement. Mark this step `n/a: <step> - <reason>`.
2. Cause: the `gostack:root-cause` skill. It reproduces a bug first. For a number, it asks what limits the number and checks each hypothesis with a measurement.
3. If a change is needed:
   - A structural change goes to `gostack:designer` first.
   - Then the `gostack:tdd` skill. For a bug, the repro is the first failing test. For a number, the measured limit is the check.
   - Then the `gostack:review` skill. For a bug, the repro test is the oracle.
4. If the problem is a measured number: measure again with the same experimenter (SendMessage), with the same conditions as the baseline. Review the results with the `gostack:review` skill.
5. Report: the cause, the fix, and the evidence. For a bug, the failing-then-passing output. For a number, the values before and after, and what limits the number now.
