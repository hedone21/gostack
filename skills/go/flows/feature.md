# Flow: build a feature

Use this for new behavior, also behavior that exists in another program.

A golden output is the output that the reference program gives for a fixed input.

1. Reference: if a reference program exists, in parallel:
   - Survey: a `general-purpose` agent with `model: sonnet, effort: medium`. It reads the reference code and writes a summary of the behavior and the data shapes to <notes>.
   - Golden outputs: the `gostack:experiment` skill, prepare and run phases. It runs the reference program and saves the input/output pairs. Pairs that tests use go in the project's test fixtures and are committed with the tests. Other captures go to <big>. Review the capture script with the `gostack:review` skill before the run phase.
2. Design: `gostack:designer`. If golden outputs exist, the test plan uses them.
3. Build:
   - `one part`: the `gostack:tdd` skill directly. Golden tests come first. Do not send it back to the designer.
   - Independent slices (depend on none, change no file that another slice changes, share no state such as a GPU): start them together with the `gostack:swarm` skill, one `gostack:implementer` each. The aggregator integrates the code.
   - Other slices: the `gostack:tdd` skill, one at a time in the start order, each on a branch that holds the commits of the slices it depends on (merge them first if there are two), after those slices are complete. The main session creates the branches.
   - A design with slices but no start order goes back to the designer once; if it still has none, report to the user.
4. Review: the `gostack:review` skill.
5. Gemini review: the `gostack:gemini-review` skill.
6. Report: what a user can do now. If a reference exists, what matches, with evidence, and what does not.
