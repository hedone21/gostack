---
name: go
description: Main entry point of gostack. Syncs the goal, makes the work, gets one independent check, and reports.
disable-model-invocation: true
argument-hint: "[task]"
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gemini_review.py":*)
---

# go

The text after `/gostack:go` is the task, also when it reads like a question or a complaint. However small it looks, do every step.

Write no comments or docstrings, and leave existing ones, except docs of a public API and what the project's lint or rules require. Commit in small verified units on your own. Push only when the user asks.

## 1. Sync

Before any tool call, write the goal, the finish condition (what proves it), and what is missing. Something is missing if the request, this conversation, and the loaded rules do not state it, and another reasonable value changes what the user gets. A vague word ("slow", "better") or an open list ("etc.") does not state it, and your own default does not fill it. Do not ask what a search or a run can settle. If something is missing, ask before any work (AskUserQuestion, or as text if the tool does not exist), at most 3 questions.

## 2. Make

Do the work. For slides, HTML, or another file that people look at, use `.gostack/style/<format>.md` of the project if it exists; when the user gives a lasting style, save it there.

## 3. Check

The finished result gets one independent check. Make a folder with `mktemp -d` for the reviewers' files. If the result is an answer, write it to `summary.md` there. Run the tests, save their output, and commit code. Then start both reviewers in one message:

- A `general-purpose` agent with `model: opus`, `effort: high`, and `description: gostack review`. Tell it to follow `${CLAUDE_PLUGIN_ROOT}/skills/go/reviewer.md`, and give it the goal, the finish condition, the commit range or the paths, the saved test output, what you did not prove, and the folder.
- Gemini, with Bash and `run_in_background: true`, from the project folder: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gemini_review.py" --out <folder>/gemini.json --goal '<goal>' --finish '<finish condition>'`, with `--range <first task commit>^..HEAD` for code and `--path <file>` for each other file that the result depends on. Never a file that holds secrets. Skip Gemini for slides and HTML pages.

Gemini reads copies, so do not edit the work until the agent ends. Then fix every proven finding in one pass; do not wait for Gemini to start, but do wait for it before you report. A finding is a claim: run its check, and report each one that you reject with the output that disproves it. If Gemini says `unreachable` or `not run`, say so in the report. If it names changed files that you did not change, tell the user.

If a fix changed logic, a number, or a factual claim, start one more agent of the same kind with the earlier findings and the places of the fix. Do not run Gemini again. After that check, fix what failed and stop checking, unless the failure loses data, opens a security hole, or gives a wrong number.

## 4. Report

The result first, then what proves it, what is not proven, and the decisions that are the user's.
