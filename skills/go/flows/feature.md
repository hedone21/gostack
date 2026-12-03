# Flow: build a feature

Use this for new behavior. The behavior may be new, or it may exist in another program.

The goal must cover what a user can do when the work is done. If a reference program exists, the goal must also cover what has to match: output values, performance, or the API.

A golden output is the output that the reference program gives for a fixed input.

1. If a reference program exists, in parallel:
   - Survey: a `general-purpose` agent with `model: sonnet, effort: medium`. It reads the reference code and writes a summary of the behavior and the data shapes to <notes>.
   - Golden outputs: the `gostack:experiment` skill, prepare and run phases. It runs the reference program and saves the input/output pairs. Pairs that tests use go in the project's test fixtures and are committed with the tests. Other captures go to <big>. Review the capture script with the `gostack:review` skill before the run phase.
2. Design: `gostack:designer`. If golden outputs exist, the test plan uses them.
3. Build:
   - One part: the `gostack:tdd` skill. Golden tests come first.
   - Independent slices in the design: the `gostack:swarm` skill with one `gostack:implementer` per slice. The aggregator integrates the code.
   - Follow the start order of the design. Start together the slices that depend on none. Start a slice that depends on another one after it, on its branch. If the design has no start order, send it back to the designer.
4. Review: the `gostack:review` skill. Numerical code is a risk area, so the review uses opus.
5. Report: what a user can do now. If a reference exists, what matches, with evidence, and what does not.
