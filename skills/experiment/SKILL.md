---
name: experiment
description: Run one phase of an experiment or measurement with the gostack experimenter agent - prepare (script, parser, smoke test) or run (full run, collect, parse, compare). Use for quality experiments, benchmarks, and performance baselines. Reviews are separate steps.
---

# experiment

- **Prepare**: dispatch `gostack:experimenter` to write the script and the parser and run the smoke test only. Read the smoke output yourself and check that the parser read it correctly.
- **Run**: only after the script review passed. Continue the same experimenter (SendMessage): do the full run, collect and parse the results, and compare them with the published or reference result.
