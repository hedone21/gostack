---
name: experiment
description: Run one phase of an experiment or measurement with the gostack experimenter agent - prepare (script, parser, smoke test) or run (full run, collect, parse, compare). Use for quality experiments, benchmarks, and performance baselines. Reviews are separate steps.
---

# experiment

If `.gostack/verify/index.md` exists, read it and the topic you need, and run that topic's doctor first. If a note is wrong, or a check works only after a failed try, fix or add it with the `gostack:verify-notes` skill.

Give the agent the `Work:` lines of this task. Outside `/gostack:go`, if you have none, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/work.py" start <slug>` first.

- **Prepare**: dispatch `gostack:experimenter` to write the script and the parser, run the smoke test only, and write `<notes>/settings.md`: each setting that can change a result or its cost, with its value and source. Settings include the method and its hyperparameters, model, data and sample count, seeds and repeats, prompts and sampling, arms and baselines, metric and pass bar, batch size, precision, hardware, and the cost cap per run and in total. Read the smoke output yourself and check that the parser read it correctly.
  - Effort: pass `effort: "high"` when the experimenter writes the metric or the method under test itself, or must match a published setup in detail (data split, prompt format, tokenizer). Errors there give silently wrong numbers. Otherwise keep the default (medium), for example when the script only wraps a trusted tool or takes a performance baseline.
  - Decide it here: the run phase continues this agent, and SendMessage cannot change effort.
- **Settings**: before any full run, also one that `gostack:swarm` fans out, show the settings as a table: the setting and its value in plain words, and the origin: `user` (the user's words or a loaded rule), `carried` (earlier code, designs, or runs), or `agent` (chosen by you or an agent, also the design's open questions). Make it the last message of your turn, ask the user to approve or change the `carried` and `agent` rows, and end the turn. If there are none, show the table and go on. Only a yes to the table or to a row approves it; silence or a reply on another topic does not. Do not ask again about `user` rows or rows the user approved earlier in this task. Write the approved values into `<prereg>` if it exists, and commit it. To change an approved value later, also the pass bar, ask again first. Skip this step for the settings that the user told you in words to choose yourself, and list those choices in the report. Also skip it for a golden output capture of the feature flow and an equivalence run of the refactor flow.
- **Run**: only after the script review passed and the user approved the settings or the Settings step was skipped. Continue the same experimenter (SendMessage), say what allows the run (the approved settings, or why the step was skipped), and have it do the full run, collect and parse the results, and compare them with the published or reference result. If it returns a follow line, run it (`gostack:watch`) and continue the experimenter when the run ends.
