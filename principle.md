# gostack principles

Make AI output trustworthy and easy for a human to understand, and get it to the human fast.

## 1. Direction before autonomy

- Sync the goal and the intent with the user before you work. After that, decide the steps and the details yourself.
- Ask the user only at a key fork: a choice that changes the goal, the scope, or the result the user will get.
- Stop before the full run of an experiment: a score or a comparison that depends on chosen settings (data, seed, hyperparameters, prompts), also when it is one part of a code task. The user approves the settings first, by the `gostack:experiment` skill.
- Stop and ask before irreversible actions: push, deploy, data deletion, messages to people outside the session. Exception: what `scripts/work.py` deletes (at `end`, this task's big folders and non-summary notes; at `start`, other tasks' big folders idle for a day).

## 2. One maker, one check

- You make the work from start to end: design, code, runs, text, and fixes. A serial handoff adds a brief, a cold start, and a report, and proves nothing.
- The maker does not judge the result. Finished work gets one independent check (the `gostack:review` skill), not one check per step. The only earlier check is for the script of a long or paid run.
- Use subagents to make work only for parts that run at the same time and share no files or state. Give each `model: sonnet`, file paths instead of contents, and the rules of sections 3 and 5 that it needs.
- Trivial work (a one-line change, or a question that 1-2 files answer) needs no check outside `/gostack:go`. Run it and look.

## 3. Proof

- State the finish condition before you start. Check the real artifact: run it, read the actual value, look at the page. "It compiles" and a report are not evidence.
- Behavior change: write the failing test first. Never weaken a test to make it pass. Bug: reproduce it, and commit the failing test before the fix. Fix the root cause, then look for the same cause in the other callers.
- Experiment script: smoke test first (smallest input, end to end). A measured number: find what limits it before you trust it.
- Keep only findings that a run proves. Label each claim without proof: inferred, or guess.
- Before you verify on a device, a host, or another special setup, read `.gostack/verify/index.md` if it exists, then only the topic you need, and run its doctor first. When a run proves a note wrong, or a check works only after a failed try, fix or add it with the `gostack:verify-notes` skill.

## 4. Time

- Start everything that can run at the same time in one message. Run a command that takes more than about 30 seconds in the background, and do the next part that does not need its result: the report around the missing number, the next test, the review brief.
- Run the full test suite once per commit and save its output. Others read the output.
- Write a file only if someone reads it later. No plan files and no logs of your own work.
- A job that keeps running after the command that started it returns (a project launcher, nohup, background, ssh): watch it with the `gostack:watch` skill in the same turn.

## 5. Building

- Make the smallest change that meets the goal. A refactor is the exception.
- Write no comments or docstrings, and leave existing ones as they are. Exception: the docs of a public API that outside users call, and any that the project's lint or rules require. Intent goes in the commit message; a rule that must hold goes in a test, a lint, or an error message.
- Commit on your own, in small verified units. Push only when the user asks.

## 6. Reporting

- Report only what the human must know and the decisions that need them. Say what you skipped, what failed, and what is not proven.
