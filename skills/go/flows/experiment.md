# Flow: run an experiment that measures quality

Use this for accuracy, error, or any other quality metric of an algorithm or a system. For speed, use `perf.md`.

The goal must cover the data or inputs, the metric, and the published or reference result to compare with, if one exists.

1. Design: `gostack:designer`. The protocol, the settings, and how the comparison works.
2. Prepare: the `gostack:experiment` skill, prepare phase (script, parser, smoke test).
3. Review the script: the `gostack:review` skill.
4. Run: the `gostack:experiment` skill, run phase. With many settings, use the `gostack:swarm` skill with one `gostack:experimenter` per setting instead.
5. Review the results: the `gostack:review` skill.
6. If the result is far from the reference and the cause is unclear: the `gostack:root-cause` skill, then go back to the step the cause points to.
7. Report: separate what is confirmed, your opinion, and your guesses.
