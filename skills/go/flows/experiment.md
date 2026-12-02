# Flow: run an experiment

Use this for a quality metric (accuracy, error, or another metric) of an algorithm or a system. To find why a number is off (speed, error, or accuracy below a target), use `diagnose.md`.

The goal must cover the data or inputs, the metric, and the published or reference result to compare with, if one exists. It must also say whether the run is new or a replay. For a replay, the goal must also say where the stored data is. gostack deletes raw data in <big> at the end of each task, so data for a later replay must be at a path that the user names.

A replay applies a new rule to results that are already stored. It starts no new run.

1. Design: `gostack:designer`. The protocol, the settings, and how the comparison works. Pre-register: write the candidates, the metric, the pass criteria, and how to choose among candidates to <prereg>. Commit the file with `git add -f <prereg>`, because `.gostack/` is excluded from git. Commit it before the first result of this experiment is read. For a replay, that means before the first replay result, even though the stored data was seen before.
2. Prepare: the `gostack:experiment` skill, prepare phase (script, parser, smoke test). For a replay, the smoke test is to reproduce the original stored result on the full stored data, or on a sample that you state. If it does not reproduce, stop and report.
3. Review the script: the `gostack:review` skill.
4. Run: the `gostack:experiment` skill, run phase. With many settings, use the `gostack:swarm` skill with one `gostack:experimenter` per setting instead. A replay runs on the stored data.
5. Review the results: the `gostack:review` skill.
6. If the result is far from the reference and the cause is unclear: the `gostack:root-cause` skill, then go back to the step the cause points to.
7. Report: separate what is confirmed, your opinion, and your guesses. A replay is exploratory, not a verdict, because its data was seen before the rule was chosen. Say so. A verdict needs a new run that was planned first.
