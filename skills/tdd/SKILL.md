---
name: tdd
description: Implement a designed change test-first with the gostack implementer agent. Use for feature work and bug fixes. The review is a separate step.
---

# tdd

Dispatch `gostack:implementer` with the goal, the finish condition, the design path or the exact scope, and the test command. For a bug fix, the repro is the first test, and it is committed before the fix.

If the design lists adversarial cases, tell it to write each as a test first.

If the design links an appendix, give the implementer the appendix path in the brief. The implementer reads the parts that its own slice needs. A design with one part has no slices, so the implementer reads the parts that the work needs.

Its report is not evidence. The `gostack:review` skill runs the tests.
