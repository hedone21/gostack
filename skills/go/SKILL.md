---
name: go
description: gostack entry point. Syncs the goal with the user, picks a flow, and dispatches role agents with fixed models and effort.
disable-model-invocation: true
argument-hint: <task>
allowed-tools: Bash(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/flow_steps.py")
---

# go

Follow the gostack principles (principle.md, loaded at session start).

## 1. Sync the goal

Choose the flow from the table in section 3. Restate the goal and the finish condition in at most 3 lines, as a `Goal:` line and a `Finish condition:` line. Under them, write the intent check as one line: `Missing: <items>` or `Missing: none`.

Check the items in the flow's row of the table. An item is missing if it is not given and another reasonable value changes what the user gets. Given: the request, this conversation, or a loaded rule (CLAUDE.md, memory) states it; an approved proposal counts. A vague word that you would turn into a number or rule ("slow", "equal or better") and an open list ("etc.") are not given. Your own default does not fill a missing item.

Do not ask about your steps, what the flow lets you choose, or what a run can settle. A thing that the request points to and that a search or a run can find (a name, an earlier conversation that is not on screen) is not missing: tell the first step to find it. If it finds several candidates or nothing, ask then.

If something is missing, ask after you read the flow (section 3, step 3) and before any work: use the AskUserQuestion tool, at most 3 questions. If the tool does not exist (headless runs), ask as text and end your turn. Add the answers to the goal lines. After this, ask only at a key fork (principle.md section 1).

The user called the stack, so the work is not trivial. Always follow a flow, however small the change looks.

The text after `/gostack:go` is always the task, even when it reads like a question, a complaint, or a talk about gostack itself. Use the flow `investigate.md` for it (or `diagnose.md` if it asks for a fix). Do not answer it from your own reading.

## 2. Set up

- Work paths: choose a slug for the task (`a-z`, `0-9`, `-`; at most 40 characters). From the project folder, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/work.py" start <slug>`. It deletes the big folders of other tasks that had no change for a day, makes this task's folders, and prints the lines `notes=`, `big=`, `rust=`, `cpp=`, `prereg=`, and `rule:`. Below and in the flows, `<notes>`, `<big>`, `<rust>`, `<cpp>`, and `<prereg>` are these paths. Do not make these paths yourself. If `target` is a symlink, `<rust>` is not deleted. A repo inside `<big>` is deleted with it. If it prints `slug reused`, choose a new slug, unless you resume an earlier task. If the command exits with an error, give its output to the user and stop.

## 3. Pick a flow

Order of your first actions:

1. In your first reply, before any tool call, write the `Goal:`, `Finish condition:`, and `Missing:` lines (section 1). If nothing is missing, write the step list under them. Then run the command of section 2.
2. Read the flow file with the `Read` tool (the path is in the table below, under this skill folder). Do not list the folder.
3. After the flow Read: if something is missing, ask (section 1); after the answers, write the goal lines and the step list before any call. If not, your next call is the `Skill` or `Agent` call for the first step that is not `n/a`. Before either, you may only make the checks that the flow or section 4 names (for example, the style source check in `.gostack/style/`). Do not read the user's files, search, or run anything else.

The step list: copy the flow's lines from "Flow steps" below, unchanged, without the `[if ...]` part. If the request already shows that a step's input does not exist or its `[if ...]` does not hold, write that line as `<n>. n/a: <step> - <reason>`; a step skipped later gets its `n/a:` line then. Each call passes the model and effort of its line: decide any change (principle.md section 4) before you write the list, and write it in the line. When a later step starts, name it in one line. Do not put the list in a todo or task tool, even if the session has one.

- For each step that names a `gostack:` skill, invoke that skill with the Skill tool and follow it. Do not do the step's work yourself, even when the answer looks obvious. The agents do the work, and you read their summaries and run the checks.
- Do not drop a step. A step is `n/a` only when its input does not exist (for example, there is no reference program), or when the flow itself says it is `n/a` for this case. It is never `n/a` because the work is small, the answer is known, or you already read the files.
- Write each skipped step once, as its own line in exactly this form: `n/a: <step> - <reason>`. The line starts with `n/a:` (a list marker before it is fine). The report repeats these lines. `/gostack:audit` finds skipped steps by these lines.
- Do not repeat a step that a skill already runs.

| Task | Flow | The goal must cover |
|---|---|---|
| Build a feature (new, or one that exists in another program) | `${CLAUDE_SKILL_DIR}/flows/feature.md` | What a user can do when the work is done. With a reference program: what has to match (output values, performance, or the API). |
| Change the structure and keep the behavior | `${CLAUDE_SKILL_DIR}/flows/refactor.md` | The structure to reach, and the behavior that must stay the same. |
| Find the cause of a bug or a number below the target, and fix it | `${CLAUDE_SKILL_DIR}/flows/diagnose.md` | The expected and actual result. For a measured number: the target and the measurement conditions. |
| Run an experiment that measures quality, or replay stored results | `${CLAUDE_SKILL_DIR}/flows/experiment.md` | The data or inputs, the metric, the pass bar (the result that counts as good enough), and the published or reference result, if one exists. New run or replay; for a replay, where the stored data is. |
| Answer a question: survey papers, code, or documents | `${CLAUDE_SKILL_DIR}/flows/investigate.md` | The question, the scope, and the form of the answer: an explanation, or a recommendation between options. Choose the sources, the period, and the number of items yourself if the user does not give them. |
| Write a document from evidence (paper, report, reply to reviewers) | `${CLAUDE_SKILL_DIR}/flows/write.md` | The kind of document, the reader and what they know, and where the evidence is (data, runs, notes, reviewer comments). |
| Make a document to look at (slides, HTML page) | `${CLAUDE_SKILL_DIR}/flows/make-doc.md` | The format, the reader and what they know, the occasion and the length, the language, and where the content comes from. Do not ask for a style or an outline. |

If no flow fits, build a plan from the same agents and skills. Write it as the step list, with an agent's model and effort from the `Agents:` line, and continue.

Flow steps (made from the flow files when this skill loads):

!`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/flow_steps.py"`

If this block is not a list of steps, write the step list after the flow Read instead, before the first call.

## 4. Dispatch

Use `subagent_type: "gostack:<role>"`. Pass `model` or `effort` only when principle.md section 4 or the skill you follow says so. Write every path in a brief as an absolute path. Resolve a relative path from the task (for example `../papers`) against the session's current directory. Every brief has these parts:

```
Goal: <one line>
Finish condition: <one line>
Read: <paths>
Output: <notes>/<file>
Work: <the lines that work.py start printed, unchanged>
Constraints: <scope; anything the flow adds>
```

For a step that runs checks on a device, host, or other setup: if `.gostack/verify/index.md` exists, put its path in `Read:`; if not, add to `Constraints:` `If a check works only after a failed try, record it with the gostack:verify-notes skill.`

## 5. Report

Follow principle.md section 5. Write the report to `<notes>/summary.md`. Only files whose names start with `summary` stay in `<notes>`. If the finish condition is met, or the user ends the task, then from the same folder as `start`, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/work.py" end <slug> --apply`. It deletes `<big>`, `<rust>`, `<cpp>`, and the other files in `<notes>`. If it exits with an error, give its output to the user. If you stop before the finish condition (a third failure, a cause not found, a question to the user), do not run `end`: say that the big folders and the notes stay, so the task can continue. Do not delete these folders yourself. Give the path of `summary.md`.
