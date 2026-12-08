---
name: experiment
description: Run one phase of an experiment or measurement with the gostack experimenter agent - prepare (script, parser, smoke test) or run (full run, collect, parse, compare). Use for quality experiments, benchmarks, and performance baselines. Reviews are separate steps.
---

# experiment

If `.gostack/verify/index.md` exists, read it and the topic you need, and run that topic's doctor first. If a note is wrong, or a check works only after a failed try, fix or add it with the `gostack:verify-notes` skill.

Give the agent the `Work:` lines of this task. Outside `/gostack:go`, if you have none, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/work.py" start <slug>` first.

- **Prepare**: dispatch `gostack:experimenter` to write the script and the parser and run the smoke test only. Read the smoke output yourself and check that the parser read it correctly.
  - Effort: pass `effort: "high"` when the experimenter writes the metric or the method under test itself, or must match a published setup in detail (data split, prompt format, tokenizer). Errors there give silently wrong numbers. Otherwise keep the default (medium), for example when the script only wraps a trusted tool or takes a performance baseline.
  - Decide it here: the run phase continues this agent, and SendMessage cannot change effort.
- **Run**: only after the script review passed. Continue the same experimenter (SendMessage): do the full run, collect and parse the results, and compare them with the published or reference result. If it returns a follow line, run it (`gostack:watch`) and continue the experimenter when the run ends.
