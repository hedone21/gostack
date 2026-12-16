---
name: go
description: Main entry point of gostack. Syncs the goal, makes the work, gets one independent check, and reports.
disable-model-invocation: true
argument-hint: "[task]"
---

# go

Follow the gostack principles (principle.md, loaded at session start). The text after `/gostack:go` is always the task, also when it reads like a question, a complaint, or a talk about gostack itself. However small it looks, do all four steps.

## 1. Sync

Before any tool call, write:

```
Goal: <what the user gets>
Finish condition: <what proves it>
Missing: <items, or none>
Plan: <the steps in one line, with what runs at the same time>
```

An item is missing if it is not given and another reasonable value changes what the user gets. Given: the request, this conversation, or a loaded rule (CLAUDE.md, memory) states it; a proposal counts only if the user said yes to it. A vague word that you would turn into a number or rule ("slow", "equal or better") and an open list ("etc.") are not given. Your own default does not fill a missing item. The goal must cover:

- Code: what a user can do when the work is done; for a reference program, what has to match; for a refactor, the behavior that must stay.
- A bug or a low number: the expected and the actual result; for a number, the target and the measurement conditions.
- An experiment: the data, the metric, the pass bar, and the reference result if one exists.
- A question: the question, the scope, and whether the answer is an explanation or a recommendation.
- A document: the kind, the reader and what they know, the length and the language, and where the evidence is.

Do not ask about your steps or about what a search or a run can settle. If something is missing, ask before any work with the AskUserQuestion tool, at most 3 questions. If the tool does not exist (headless runs), ask as text and end your turn. After this, ask only at a key fork or where a skill says to.

## 2. Make

Choose a slug (`a-z`, `0-9`, `-`; at most 40 characters). From the project folder, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/work.py" start <slug>`. It prints the task's paths: `notes=`, `big=`, `rust=`, `cpp=`, `prereg=` (a file), and a `rule:` for what goes where. Below, `<notes>`, `<big>`, and `<prereg>` are these paths. If it prints `slug reused`, choose a new slug, unless you resume an earlier task. If it fails, give its output to the user and stop.

Then make the work yourself:

- Code: failing test, smallest change, nearby tests, commit. With a reference program, save its outputs for fixed inputs first and test against them. If the change touches concurrency, numerical accuracy, security, data deletion, or a public API, read `${CLAUDE_PLUGIN_ROOT}/skills/go/risk.md` first.
- Refactor: before the change, write a check that fails if the behavior changes, pass it on the old code, and prove that it can fail. Keep it green at each step.
- Cause unknown: reproduce, list the hypotheses, and run first the cheap check that rules out the most. The cause is found when evidence shows the mechanism, not when a fix helps.
- Experiment (a score, a benchmark, or a comparison of variants), also as one part of a code task: call the `gostack:experiment` skill before any full run.
- Question: read the sources yourself. Use parallel workers only for three or more separate sources or subtopics that are each long to read. Each claim needs a link or `file:line`. Check a claim about behavior against the code or a run, not only against a document.
- Document: each number, figure, and claim comes from its source by a script or a quote, not from memory. Report a mismatch between sources. Leave out a claim with no source, and say so. For slides, HTML, or another file that people look at, read `${CLAUDE_PLUGIN_ROOT}/skills/go/visual.md` first.

## 3. Check

The reviewers see only files. If the result is an answer, write it to `<notes>/summary.md` first. Then run the `gostack:review` skill once, on the finished result.

## 4. Report

Write the report to `<notes>/summary.md` and give it to the user: the result first, then what proves it, what is not proven, and the decisions that are theirs. If the finish condition is met, or the user ends the task, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/work.py" end <slug> --apply` from the same folder as `start`. It deletes the task's big and build folders, and everything in `<notes>` except `summary*`. If you stop before that, do not run `end`, and say that the folders stay.
