---
name: go
description: Main entry point of gostack. Agrees on the intent, leaves the work to the model, and proves the result against the user's own words.
disable-model-invocation: true
argument-hint: "[task]"
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gemini_review.py":*)
---

# go

The text after `/gostack:go` is the task. Two things matter: the result is what the user meant, and that is proven. How you get there is yours to choose.

## Intent

Before you change anything, tell the user in a few lines what they will get and what will prove it. If the request, the conversation, the loaded rules, and the project leave open something that changes what the user gets, ask before you build on it. A vague word ("slow", "better") or an open list ("etc.") leaves it open; your own default does not close it.

The user approves the settings of an experiment (data, models, seeds, repeats, metric, pass bar, cost) before the full run, unless they told you to choose them.

## Proof

Each thing that the user asked for needs evidence from the real result: a run, a value that you read, a page that you looked at. Never weaken a test to make it pass.

## Setup notes

Before you run something on a device, a remote host, or another special setup, read `.gostack/verify/index.md` in the project, if it exists, then only the topic you need. When a run works only after a failed try, or proves a note wrong, fix the notes: `<topic>.md` with the commands that work and what fails, and one line in the index that says when to read it. Write only what a run proved, and never a secret. Keep a new `.gostack/` out of git with the file that `git rev-parse --git-path info/exclude` prints. An old index may name a `verify-notes` skill: it is gone, and this section replaces it.

## Independent review

An agent that did not make the finished result tries to prove that it misses the user's intent. Commit code first. In a new folder from `mktemp -d`, write `brief.md`: the user's request and later answers word for word, the paths or the commit range, how to run it, and what you did not prove. Add the result itself if it is only an answer in the chat. Do not add your own reading of the goal.

Start two reviewers at the same time:

- A `general-purpose` agent with the description `gostack review` and the prompt: follow `${CLAUDE_PLUGIN_ROOT}/skills/go/reviewer.md`, the brief is `<folder>/brief.md`. Give it `model: opus` and `effort: medium`, or `effort: high` if a mistake can lose data, open a security hole, or happen only when things run at the same time.
- Gemini, with Bash in the background, from the project folder: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gemini_review.py" --out <folder>/gemini.json --goal '<the user's words>' --finish '<what proves it>'` with `--range <first task commit>^..HEAD` for code and `--path <file>` for each other file, or the brief if the result is only an answer. Never a file that holds secrets. If it cannot be reached, say so in the report.

Do not edit the work until the agent ends. Gemini reads a copy: fix the agent's findings while it runs, but wait for it before the report.

A finding counts when its proof holds: run it. Fix the cause, then have a new agent of the same model and effort review the fix (no second Gemini), until no proven finding is left. If a part fails twice, replace its design; do not patch it again. If you cannot close a finding, tell the user.

Give large mechanical parts and bulk reading to a cheaper agent when that saves more than the handoff costs.

## Preferences of the user

- No comments or docstrings in new code, and leave existing ones, except docs of a public API and what the project requires.
- Commit on your own in small verified units. Push only when the user asks.
- `.gostack/style/<format>.md` in the project, if it exists, sets the look of slides, HTML, and similar files. Save a lasting style that the user gives there.

## Report

The result first, then the evidence for each thing that the user asked for, what is not proven, findings that you rejected and why, and the decisions that are the user's.

Last, delete the files that you made in `/tmp`, except those that the report names.
