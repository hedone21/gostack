# Flow: implement a feature from another program

The goal must cover what has to match: output values, performance, or the API.

A golden output is the output that the original program gives for a fixed input.

1. In parallel:
   - Survey: a `general-purpose` agent with `model: sonnet, effort: medium`. It reads the original code and writes a summary of the behavior and the data shapes to the work folder.
   - Golden outputs: the `gostack:experiment` skill, prepare and run phases. It runs the original program and saves the input/output pairs. Review the capture script with the `gostack:review` skill before the run phase.
2. Design: `gostack:designer`. The test plan uses the golden outputs.
3. Build: the `gostack:tdd` skill. The golden tests come first.
4. Review: the `gostack:review` skill. Numerical code is a risk area, so the review uses opus.
5. Report: what matches, with evidence, and what does not.
