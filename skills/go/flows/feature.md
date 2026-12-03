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
   - All other slices: the `gostack:tdd` skill, one slice at a time, in the order of the start order.
   - Follow the start order of the design. Start together only the independent slices. A slice is independent when the slice depends on none, changes no file that another slice changes, and shares no state. Two slices that share state, such as a GPU, run in sequence.
   - Start slice B when slice A is complete and committed, if B depends on A. Build B on the branch that holds the commits of A. If B depends on two slices, merge both slices into one branch first, and build B on that branch. The main session creates the branches.
   - A design with the single line `one part` has no start order. Build a one-part design with the `gostack:tdd` skill directly. Do not send a one-part design back to the designer.
   - If a design with slices has no start order, send the design back to the designer once. If the design still has no start order, report to the user.
4. Review: the `gostack:review` skill. Numerical code is a risk area, so the review uses opus.
5. Report: what a user can do now. If a reference exists, what matches, with evidence, and what does not.
