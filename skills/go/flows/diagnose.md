# Flow: find the cause and fix it

Use this when something is wrong and the cause is unknown: a bug, or a number below the target (performance, or another measured value).

1. Measure: if the problem is a measured number, in order:
   - Prepare the measurement (script, profiling, smoke test): the `gostack:experiment` skill, prepare phase.
   - Review the method: the `gostack:review` skill.
   - Take the baseline: the `gostack:experiment` skill, run phase.
   A bug needs no measurement. Mark this step `n/a: <step> - <reason>`.
2. Cause: the `gostack:root-cause` skill.
3. Fix: if a change is needed:
   - A structural change goes to `gostack:designer` first.
   - Then the `gostack:tdd` skill. For a bug, the repro is the first failing test. For a number, the measured limit is the check.
   - Then the `gostack:review` skill. For a bug, the repro test is the oracle.
4. Measure again: if the problem is a measured number, measure again with the same experimenter (SendMessage), with the same conditions as the baseline. Review the results with the `gostack:review` skill.
5. Gemini review: if step 3 changed code, the `gostack:gemini-review` skill.
6. Report: the cause, the fix, and the evidence. For a bug, the failing-then-passing output. For a number, the values before and after, and what limits the number now.
