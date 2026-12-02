# Flow: find why performance is below the target

The goal must cover the target number and the measurement conditions.

1. Prepare the measurement: the `gostack:experiment` skill, prepare phase (script, profiling, smoke test).
2. Review the measurement method: the `gostack:review` skill.
3. Baseline: the `gostack:experiment` skill, run phase.
4. Cause: the `gostack:root-cause` skill. The analyst asks what limits the number and checks each hypothesis with a measurement.
5. If a change is needed: a structural change goes to `gostack:designer` first. Then the `gostack:tdd` skill and the `gostack:review` skill.
6. Measure again: continue the same experimenter (SendMessage), with the same conditions as the baseline. Then review the results with the `gostack:review` skill.
7. Report: the numbers before and after, and what limits the number now.
