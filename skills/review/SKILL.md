---
name: review
description: One independent check of finished work, by the gostack reviewer agent and Gemini at the same time, and how to act on the findings. Use after code, an experiment, an answer, or a document, before you report it as done. Outside /gostack:go, not for trivial work.
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gemini_review.py":*)
---

# review

## 1. Before

If you have no task folders, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/work.py" start <slug>` (a slug of `a-z`, `0-9`, `-`). `<notes>` is the path that it prints.

Run the tests and the linter, save the output, and look at the diff for files that should not have changed. Commit code. A failure here is yours to fix; do not spend a review on it.

## 2. Two reviewers at once

In one message, start both. Gemini reads copies, so only the first one binds you: do not edit the work until it ends.

- `gostack:reviewer` with `model: opus`, with the goal, the finish condition, the commit range or the paths, the saved test output, what you did not prove, for an experiment the approved settings, and `<notes>` as the folder for its scripts.
- Gemini, with Bash and `run_in_background: true`, from the project folder: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gemini_review.py" --out <notes>/gemini.json --goal '<goal>' --finish '<finish condition>'`, with `--range <first task commit>^..HEAD` for code and `--path <file>` for each other file that the result depends on (document, script, results table, the local sources that an answer cites). Never a file that holds secrets. Skip Gemini for slides and HTML pages. On `unreachable` or `not run`, go on and say so in the report. On `usage`, fix the command. If it names changed files that you did not change, look at them and tell the user.

## 3. Fix

When the reviewer ends, start. Do not wait for Gemini: take its findings when they come, with the fix you are working on or as the next one. Before the report, wait for Gemini too.

Findings are claims: run the check of each one. Fix every proven finding yourself, in one pass, with a failing test first for code. Concerns do not need a fix: put the ones that matter to the user in the report. In the report, list each finding that you reject, with the output that disproves it.

## 4. Check the fix

- The fix changed logic, a number, or a factual claim: start one new `gostack:reviewer` (`model: opus`) with the same goal and folder, the earlier findings, and the range or the places of the fix. No second Gemini run.
- It changed only wording, layout, or a label: look at it yourself.

If that check fails, fix it with a failing test, without patching the last patch: replace that part with a simpler design. Then stop checking and report that the last fix has only its tests as proof. One more check is right only if the failure loses data, opens a security hole, or gives a wrong number.
