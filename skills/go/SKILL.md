---
name: go
description: gostack entry point. Syncs the goal with the user, picks a flow, and dispatches role agents with fixed models and effort.
disable-model-invocation: true
argument-hint: <task>
---

# go

Follow the gostack principles (principle.md, loaded at session start).

## 1. Sync the goal

Pick the flow first (step 3), because each flow lists what the goal must cover. Restate the goal and the finish condition in at most 3 lines. If anything that the flow lists is unclear, ask the user: at most 3 questions, about intent only. Otherwise continue. After this, ask only at a key fork (principle.md section 1).

The user called the stack, so the work is not trivial. Always follow a flow, however small the change looks.

## 2. Set up

- Work folder: `.gostack/<short-slug>/` in the project, for design notes, logs, and results. Write it as an absolute path in every brief. In a git repository, add `.gostack/` to `.git/info/exclude` if it is not there.

## 3. Pick a flow

Read the flow file (an absolute path under this skill folder, not the project). Before any other work, copy its steps into the todo list verbatim. A flow lists skills in order.

- For each step that names a `gostack:` skill, invoke that skill with the Skill tool and follow it. Do not do the step's work yourself, even when the answer looks obvious. The agents do the work, and you read their summaries and run the checks.
- Do not drop a step. If a step does not apply, keep it and mark it `n/a: <step> - <reason>`.
- In your reply, write each skipped step as its own line in exactly this form: `n/a: <step> - <reason>`. The line starts with `n/a:` (a list marker before it is fine). `/gostack:audit` finds skipped steps by these lines.
- Do not repeat a step that a skill already runs.

| Task | Flow |
|---|---|
| Build a feature (new, or one that exists in another program) | `${CLAUDE_SKILL_DIR}/flows/feature.md` |
| Change the structure and keep the behavior | `${CLAUDE_SKILL_DIR}/flows/refactor.md` |
| Find the cause of a bug or a number below the target, and fix it | `${CLAUDE_SKILL_DIR}/flows/diagnose.md` |
| Run an experiment that measures quality, or replay stored results | `${CLAUDE_SKILL_DIR}/flows/experiment.md` |
| Answer a question: survey papers, code, or documents | `${CLAUDE_SKILL_DIR}/flows/investigate.md` |
| Write a document from evidence (paper, report, reply to reviewers) | `${CLAUDE_SKILL_DIR}/flows/write.md` |
| Make a document to look at (slides, HTML page) | `${CLAUDE_SKILL_DIR}/flows/make-doc.md` |

If no flow fits, build a plan from the same agents and skills. Show the plan in 3 lines and continue.

## 4. Dispatch

Use `subagent_type: "gostack:<role>"`. Pass `model` or `effort` only when principle.md section 4 or the skill you follow says so. Every brief has these parts:

```
Goal: <one line>
Finish condition: <one line>
Read: <paths>
Output: <absolute work folder>/<file>
Constraints: <scope; anything the flow adds>
```

For a step that runs checks on a device, host, or other setup: if `.gostack/verify/index.md` exists, put its path in `Read:`; if not, add to `Constraints:` `If a check works only after a failed try, record it with the gostack:verify-notes skill.`

## 5. Report

Follow principle.md section 5. Give the path of the work folder.
