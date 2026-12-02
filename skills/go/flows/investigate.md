# Flow: investigate a question

Use this to answer a question without changing the project. Sources can be papers, code, documents, or the web. If the answer shows that a change is needed, report it and start `feature.md` or `diagnose.md`.

The goal must cover the question, the scope, and the form of the answer: an explanation, or a recommendation between options. Choose the sources, the period, and the number of items yourself if the user does not give them, and report your choice.

1. Search: the `gostack:swarm` skill. Use one `general-purpose` worker per subtopic or source, with `model: sonnet, effort: medium`. Each worker returns its findings with a link or `file:line` and one claim per finding, quoted from the source. The aggregator checks that each link or path opens and that each claim matches its source.
2. If a run can settle an open question, use the `gostack:experiment` skill (prepare phase, the `gostack:review` skill on the script, then run phase) instead of guessing. If no run is needed, mark this step `n/a: <step> - <reason>`.
3. Report: the key items, the answer, or the recommendation with a table of trade-offs. Give the source for each claim. Mark each claim confirmed, inferred, or guess. Say what could not be confirmed.
