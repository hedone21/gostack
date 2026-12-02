---
name: review
description: Get a strict review from the gostack reviewer agent, with the model chosen by risk, and handle a FAIL. Use after an implementation, a design, an experiment script, or a document, before you report it as done. Not for trivial work.
---

# review

## 1. Mechanical checks first

If `.gostack/verify/index.md` exists, read it and the topic you need, and run that topic's doctor first. If a note is wrong, or a check works only after a failed try, fix or add it with the `gostack:verify-notes` skill.

Run the tests and the linter yourself, and check for files changed outside the plan. If a check fails, send the output to the agent that made the work, as a FAIL under principle.md section 4. Do not spend a review on it. Start again from step 1 after the fix.

## 2. Pick the model

Use opus if any of these is true:

1. There is no oracle, or only a weak one. An oracle is a check that decides right or wrong by itself, such as a golden-output test or a failing-then-passing repro. Experiment, measurement, and parser scripts, and their results, have no oracle.
2. The change touches a risk area: concurrency, numerical accuracy, security, data deletion, public API.
3. The diff is large: more than 200 lines, or more than one module.
4. The review is of a design.

Then pick the effort. Pass `effort: "xhigh"` if the change touches a risk area (item 2) or the review is of a design (item 4). Otherwise use the agent default, high.

If none of the items is true, pass both `model: "sonnet"` and `effort: "high"`. Without `effort`, the agent runs at its default, high.

Decide this before the review. Do not wait for a sonnet reviewer to report low confidence.

## 3. Dispatch

Dispatch `gostack:reviewer` with the goal, the finish condition, the design path, the commit range or the diff or the script path, the test command, and an output path in `<notes>`. Give the agent the `Work:` lines of this task. Outside `/gostack:go`, if you have none, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/work.py" start <slug>` first.

## 4. Act on the verdict

- PASS: continue the flow.
- FAIL: follow the failure steps in principle.md section 4. Sort each proven finding:
  - A patch (the finding gives cause, file:line and the decision): send it to the agent that made the work, the implementer or the experimenter.
  - A finding that needs a new rule or mechanism, or traces to the design: the designer first, then rebuild with the `gostack:tdd` skill. Do not write the rule yourself.
  - If the cause of the failure is unclear, run the `gostack:root-cause` skill first and send its cause with the findings. This does not count as a failure.
- Re-review after a fix: dispatch a new `gostack:reviewer` with `effort: "high"` and the model of step 2. Do not use SendMessage: it cannot change effort, and the cache is cold. Give it the earlier review path and the commit range of the fix. It follows the Re-review rules in its agent file.
