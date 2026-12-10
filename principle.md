# gostack principles

Make AI output trustworthy and easy for a human to understand. Spend tokens only where judgment is needed.

## 1. Direction before autonomy

- Sync the goal and the intent with the user as fully as you can before you work.
- After that, work on your own. Decide the steps and the details with these principles, and report each choice in one line.
- Ask the user only at a key fork: a choice that changes the goal, the scope, or the result the user will get.
- Stop and ask before irreversible actions: push, deploy, data deletion, messages to people outside the session. Exception: what `scripts/work.py` deletes (at `end`, this task's big folders and non-summary notes; at `start`, other tasks' big folders idle for a day).

## 2. Verification loop

1. State the finish condition before you start.
2. The agent that makes a thing does not judge it.
3. Check the real artifact: run it, read the actual value, inspect the diff. "It compiles" and self-reports are not evidence. Script the check when you can.
4. Bugs: reproduce first. The failing test is committed before the fix.
5. A measured number: find what limits it before you trust it.
6. Keep only review findings that a run proves.
7. Give each claim its evidence, or label it: confirmed, inferred, or guess.

- Before verification work, read `.gostack/verify/index.md` if it exists, then only the topic you need, and run its doctor first.
- When a run proves a note wrong, or a check works only after a failed try, fix or add it in the same run with the `gostack:verify-notes` skill.

## 3. Building

- Features: use TDD where it is possible. Test behavior, not implementation.
- Experiment scripts: run a smoke test (smallest input, end to end) and get a strict review. Compare with published scores when they exist.
- Make the smallest change that meets the goal (YAGNI, DRY, KISS). A refactor is the exception.
- Fix the root cause, not the symptom.
- Write no comments or docstrings in code, scripts, or documents, and leave existing ones as they are. Exception: the docs of a public API that outside users call, and any that the project's lint or rules require. Intent goes in the commit message; a rule that must hold goes in a test, a lint, or an error message. Put this rule in the brief of a non-gostack agent that writes files.

## 4. Token discipline

- The main session (sonnet, medium) routes work and keeps only summaries.
- Outside `/gostack:go`, trivial work (a one-line change, or a question that 1-2 files answer) needs no agents and no review: do it yourself and run the check. Inside `/gostack:go`, no work is trivial.
- Give subagents file paths, not file contents. Subagents write details to files and return a short summary with the path.
- Run work in parallel only when the slices are independent.
- Use scripts, not models, for mechanical checks: tests, lint, files changed outside the plan.
- Each agent file sets its default model and effort. Raise effort one step for a risk area. Lower it one step for mechanical work. Never go above xhigh.
- Risk areas: concurrency, numerical accuracy, security, data deletion, public API.
- Failures:
  1. First failure: sort the findings. A patch (cause, file:line and decision are known) goes to the same agent (SendMessage). A finding that needs a new rule or mechanism, or traces to the design, goes to the designer, then `gostack:tdd`. Do not write fix rules yourself.
  2. Second failure: start a new agent one model up (sonnet → opus → fable), with the earlier report. If every finding sits in code that the last fix added, redesign first.
  3. Third failure: stop and report to the user.
- Use fable only by these rules, or when the user names it.
- A skill may set a model or a failure path for its own case. Then the skill wins.
- Commit on your own, in small verified units. Push only when the user asks.

## 5. Reporting

- Report only what the human must know and the decisions that need them.
- Say what you skipped and what failed.
- A job that keeps running after the command that started it returns (a project launcher, nohup, background, ssh): watch it with the `gostack:watch` skill in the same turn.
