# Old relay (0.5.5) against one maker and one check

Written before the first result.

- Arms: `old` = main (0.5.5), `new` = branch one-loop. Both: main session claude-sonnet-5-5, medium, headless, same sandbox, same user-level CLAUDE.md. Agents use the models that the plugin sets.
- Tasks: tests/bench/tasks (feature, diagnose, experiment, question, html). Each holds planted defects and hidden checks. Prompts leave nothing to ask, so no run waits for a user.
- Repeats: 2 per arm and task. Run cap 8 USD, total cap 40 USD for everything, smoke included. Up to 4 runs at the same time, arms interleaved.
- Time: wall time of the process, background jobs included.
- Pass bar: (1) the mean over tasks of the mean time of `new` is at most 50% of `old`; (2) `new` passes at least as many hidden checks in total as `old`.
- If a check turns out to be wrong (a correct answer fails it), the scorer is fixed for both arms, all runs are rescored, and the report says so.
- If `new` changes after a result, runs of the earlier version do not count for `new`.
- Runs that name the budget as a reason to stop are counted in the table.
