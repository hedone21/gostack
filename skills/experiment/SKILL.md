---
name: experiment
description: Prepare and run an experiment or a measurement - script, parser, smoke test, the user's approval of the settings, full run, comparison. Use for quality experiments, benchmarks, and performance baselines.
---

# experiment

Outside `/gostack:go`, if you have no task folders, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/work.py" start <slug>` (a slug of `a-z`, `0-9`, `-`) first. `<notes>`, `<big>`, and `<prereg>` are the paths that it prints.

1. **Script.** Put all settings at the top, fix the seeds, and record the commit, versions, hardware, and command. Scripts and tables go to `<notes>`, raw output to `<big>`. If you reuse a script, read it first: check that each arm sees the same data, that train and test data do not overlap, and that the metric counts every item. Run the smallest input end to end, and compare the parsed table with the raw output by eye. A run that can be silent for hours writes a progress line at least once an hour.
2. **Settings.** Before any full run, show a table of every setting that can change a result or its cost: the setting and its value in plain words, and the origin: `user` (the user's words or a loaded rule), `carried` (earlier code, designs, or runs), or `agent` (you chose it). Settings include the method and its hyperparameters, model, data and sample count, seeds and repeats, prompts and sampling, arms and baselines, metric and pass bar, batch size, precision, hardware, and the cost cap. Make it the last message of your turn, ask the user to approve or change the `carried` and `agent` rows, and end the turn. If every row is `user`, show it and go on. Only a yes to the table or to a row approves it; silence, a finished background task, or a reply on another topic does not. Do not ask again about `user` rows or approved rows. To change an approved value later, also the pass bar, ask again first. Skip this step only for settings that the user told you in words to choose yourself (list them in the report), for the saved outputs of a reference program, and for an equivalence run of a refactor.
3. **Script check.** If the full run takes more than about 10 minutes or costs money, start a `gostack:reviewer` (`model: opus`, in the background) on the script before you show the table, so that it works while the user reads. Run only after its findings are fixed. A shorter run needs no script check: the final check covers it.
4. **Verdict.** If the result will decide something, write the candidates, the metric, the pass bar, and how to choose to `<prereg>` and commit it with `git add -f <prereg>` before you read the first result. A new rule on stored results is exploratory, not a verdict. Say so.
5. **Run.** Start runs that do not share a GPU or another resource together. Put runs that must follow each other in one script, so that no run waits for you. Watch them with the `gostack:watch` skill. While they run, write the analysis and the report around the missing numbers.
6. **Compare.** Report the spread over the repeats. When a published score exists, cite it and list every setting that differs. Say what limits the number when you can show it.

For a replay of stored results, first reproduce the stored number. If it does not match, stop and report.

Keep the approved settings and the results table in `<notes>/summary-settings.md` and `<notes>/summary-results.md`: the end of the task deletes `<big>` and the other notes. A script that will run again belongs in a commit, and data for a later replay at a path that the user names.
