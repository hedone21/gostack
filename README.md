# gostack

[한국어](README.ko.md)

A small verification stack for Claude Code: one maker, one independent check.

gostack keeps the philosophy of [pstack](https://github.com/cursor/plugins/tree/main/pstack): it verifies AI output so that you can trust it, and in return it needs less human intervention. It does this with as little waiting and as few tokens as it can.

## Install

```bash
/plugin marketplace add hedone21/gostack
/plugin install gostack@gostack
```

The main session makes the work, so its model sets the speed and most of the cost. `/model sonnet` is enough for most tasks.

## Use

```
/gostack:go <task>
```

1. **Sync.** `go` writes the goal, the finish condition, and what your request leaves open. If something is missing, it asks with a question card before any work.
2. **Make.** The main session does the work itself, test first. It starts independent things at the same time and keeps working while a job runs.
3. **Check.** A fresh reviewer (opus, high) and Gemini 4 Neon (through `agy`) check the finished result at the same time. A finding counts only if a run or a source proves it. The main session fixes all proven findings in one pass. A fix that changes logic, numbers, or claims gets one more look.
4. **Report.** The result, the proof, what is not proven, and the decisions that are yours.

An experiment stops once more: you approve the table of settings before a full run.

The rules are in [principle.md](principle.md), loaded at every session start.

## Skills

| Skill | Job |
|---|---|
| `go` | The entry point above. |
| `review` | The independent check. You can call it on any finished work. |
| `experiment` | Script, smoke test, approval of the settings, run, comparison. |
| `watch` | Follows a long run (background, launcher, remote) and reports its success, failure, or hang. |
| `verify-notes` | Keeps short, proven notes on how to verify (device id, doctor command) in `.gostack/verify/`. The lint does not scan for secrets, so never write one. |
| `audit` | `/gostack:audit [session-id]`: tokens per role and review verdicts of a session. A script reads the transcript, so it costs almost no tokens. |

If `agy` is not reachable, the check runs without Gemini and the report says so.

## Development

```bash
tests/check.sh
```

This validates the plugin, checks references between files, limits the size of the instructions, and runs the script tests.

`tests/bench/bench.py` runs whole tasks with planted defects and hidden checks, and compares two revisions by time, cost, and defects caught. It costs real tokens:

```bash
python3 tests/bench/bench.py <out> --arm old=main --arm new=HEAD --run-cap 8 --total-cap 40
```

## Acknowledgments

gostack is inspired by [pstack](https://github.com/cursor/plugins/tree/main/pstack) (MIT License, Copyright (c) 2026 Lauren Tan). Some rules are adapted from it.

## License

MIT
