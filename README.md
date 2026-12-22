# gostack

[한국어](README.ko.md)

A small verification stack for Claude Code: one maker, one independent check.

gostack keeps the philosophy of [pstack](https://github.com/cursor/plugins/tree/main/pstack): it verifies AI output so that you can trust it, and in return it needs less human intervention. It does this with as little waiting and as few tokens as it can.

## Install

```bash
/plugin marketplace add hedone21/gostack
/plugin install gostack@gostack
```

The main session makes the work, so its model sets the speed and most of the cost. The tests of this version used Opus 5.6 with effort high.

## Use

```
/gostack:go <task>
```

gostack acts only when you type this command. It has no session-start hook, no skill that Claude calls on its own, and no registered agent.

1. **Intent.** It tells you what you will get and what will prove it. If something open changes the result, it asks first. You approve the settings of an experiment before the full run.
2. **Work.** The main session does the work, in the way the model chooses. It writes no comments, commits on its own, and pushes only when you ask.
3. **Proof.** Each thing that you asked for gets evidence from the real result. How to run a special setup (a device, a remote host) is kept in `.gostack/verify/` for the next session.
4. **Independent review.** A fresh agent gets your words, not a summary, and tries to prove that the result misses them. Usual work gets Sonnet (medium). If a mistake can lose data, open a security hole, or occur only when things run at the same time, it gets Opus (high) and Gemini 4 Neon (through `agy`). Only proven findings count; the main session fixes them and the fix is reviewed again.
5. **Report.** The result, the evidence, what is not proven, and your decisions.

`/gostack:audit [session-id]` shows tokens per role and review verdicts of a session. A script reads the transcript, so it costs almost no tokens.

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
