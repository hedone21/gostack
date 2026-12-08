# gostack

[한국어](README.ko.md)

A token-lean verification stack for Claude Code.

gostack keeps the philosophy of [pstack](https://github.com/cursor/plugins/tree/main/pstack): it verifies AI output so that you can trust it, and in return it needs less human intervention and works on its own. But pstack's structure (three-model review panels, parallel candidates for one task, high reasoning effort on most roles) uses up token limits quickly. gostack is pstack for most developers, who are always short of tokens. It keeps the verification loop and spends tokens mainly where judgment is needed.

## Install

```bash
/plugin marketplace add hedone21/gostack
/plugin install gostack@gostack
```

Run the main session on Sonnet at medium effort (`/model sonnet`). Heavy judgment goes to role agents.

## Use

```
/gostack:go <task>
```

`go` restates your goal, lists what your request leaves open, and, if something is missing, asks with a question card before work. Then it picks a flow and dispatches role agents. When the direction is agreed, it decides reversible details by itself, using [principle.md](principle.md).

```
/gostack:audit [session-id]
```

`audit` prints a short report on the newest session of this project, or on the session you name by id: tokens per role, flow steps marked `n/a`, and each review verdict. A script reads the transcript, so the report costs almost no tokens. Claude Code records the cost only when a session ends. In a live session the report shows tokens only.

A Bash command whose text names a `git push` now asks you first, so a headless `claude -p` run cannot push this way. The hook never runs the text. It splits it at `;`, `&`, `|` and newlines, and asks if one part holds the word `git` and, later, the word `push`, or if the text holds `git-push` or `send-pack` (`git stash push` does not count). So it also asks when the text only names a push, as in `git commit -m "push the fix"`, `echo git push`, or a note in a here-document. It does not see a push inside a script or a make or npm target, an alias or function (`git pp`, `git -c alias.p=push p`), another program (`gh repo create --push`), `git` and `push` in different parts (`c=push; git $c`, `git -C 'a; b' push`), a push word that the shell builds (`"pu"sh`, `pu\sh`), or a command from a tool other than Bash.

## Roles

Each agent file fixes its default model and effort. The main session changes them only by the rules in principle.md section 4.

| Agent | Default | Job |
|---|---|---|
| designer | opus, high | Data shapes, interfaces, test plan. Fable only after opus fails twice, or when you ask for it. |
| implementer | sonnet, medium | TDD: failing test first, then the smallest change. |
| experimenter | sonnet, medium | Experiment scripts, smoke tests, result parsers, comparison with published scores. High when it writes the metric or the method itself, or must match a published setup in detail. |
| analyst | sonnet, high | Root cause of an unknown problem, by hypotheses and evidence. Escalates to opus, then fable. |
| reviewer | opus, high | Strict review. xhigh for a risk area or a design. Keeps only findings that a run proves. Uses sonnet (high) only for a small diff with a strong oracle, no risk area, and no design. |
| aggregator | sonnet, medium | Merges and verifies parallel results. Uses opus (high) to integrate code or judge conflicts. |

## Flows

| Flow | File |
|---|---|
| Build a feature (new, or from another program) | [feature](skills/go/flows/feature.md) |
| Change the structure, keep the behavior | [refactor](skills/go/flows/refactor.md) |
| Find the cause of a bug or a low number, and fix it | [diagnose](skills/go/flows/diagnose.md) |
| Run an experiment, or replay stored results | [experiment](skills/go/flows/experiment.md) |
| Answer a question (papers, code, documents) | [investigate](skills/go/flows/investigate.md) |
| Write a document from evidence (paper, report, reply to reviewers) | [write](skills/go/flows/write.md) |
| Make a document to look at (slides, HTML page) | [make-doc](skills/go/flows/make-doc.md) |

The skills `tdd`, `review`, `root-cause`, `experiment`, and `swarm` are the steps that flows call. You can also call them directly.

The experiment, feature, refactor, diagnose, write, and investigate flows end with one Gemini 4 Neon review through `agy` (skill `gemini-review`). In investigate, Gemini reads the draft answer and the local files that it cites, also files outside the project. A Claude reviewer proves each finding by a run. If `agy` is not reachable, the report says so.

The skill `watch` follows a long run (background, project launcher, remote) and reports its success, failure, or hang in the conversation.

The skill `verify-notes` keeps short, proven notes on how to verify (device id, doctor command, commands) in `.gostack/verify/`, so a retry reads them instead of finding them again. The notes are read by the steps that run checks (flows, the `experiment` and `review` skills, the implementer and experimenter agents). A plain chat session that runs a check by itself does not read them (acceptance test, 2026-12-02). The lint caps their size and checks their format; it does not scan for secrets, so never write one.

## How it saves tokens

- Sonnet does most of the work. Opus and Fable run only at judgment points.
- No parallel candidates for the same task.
- Mechanical checks (tests, lint, scope) run as scripts, not as model calls.
- Subagents get file paths and return short summaries. Details go to a notes folder in `/tmp`, and at the end of the task only the `summary*` files stay there.
- The first retry continues the same agent, so it does not read everything again. The model is raised only after a second failure.

## Development

```bash
tests/check.sh
```

This runs `claude plugin validate`, checks the hook, the references between files, and the model and effort of each agent, and runs the audit script tests.

## Acknowledgments

gostack is inspired by [pstack](https://github.com/cursor/plugins/tree/main/pstack) (MIT License, Copyright (c) 2026 Lauren Tan). Some rules are adapted from it.

## License

MIT
