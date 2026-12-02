# Flow: change the structure, keep the behavior

Use this when the structure changes and the behavior must not. A change that adds or fixes behavior is not a refactor: split it out and use `feature.md` or `diagnose.md`.

The goal must cover the structure to reach and the behavior that must stay the same.

A pin is a check that fails if the behavior changes: characterization tests, recorded outputs, or an equivalence script.

1. Design: `gostack:designer`. The target structure, the behavior contract, the pin, and small steps in which the pin stays green. Delete dead code first. When an API changes, move every caller and delete the old API in the same step.
2. Pin: `gostack:implementer`. Tell it that this is the exception to failing-test-first: the pin is written on the unchanged code and must pass. It also records the old outputs for real inputs (real models, real data) to <big>. To prove the pin can fail, it changes the behavior on purpose in a scratch copy in <big> (builds of the copy go to <rust> or <cpp>) and shows that the pin fails. If the area has no tests, the pin comes first.
3. Change: `gostack:implementer`, one step at a time, without the `gostack:tdd` skill. Tell it that this is the same exception: no new failing test, because the behavior does not change. The pin is the test. Run the pin after each step.
4. Prove equivalence on the real artifact, in order:
   - Prepare the diff script: the `gostack:experiment` skill, prepare phase. The script runs the new code on the same real inputs from step 2 and diffs the result against the old outputs.
   - Review the script: the `gostack:review` skill.
   - Run it: the `gostack:experiment` skill, run phase.
5. Review: the `gostack:review` skill. Public API and numerical code are risk areas.
6. Report: the old and new structure in a few lines, and the equivalence evidence.
