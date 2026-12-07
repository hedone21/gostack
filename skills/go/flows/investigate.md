# Flow: investigate a question

Use this to answer a question without changing the project. If the answer shows that a change is needed, report it and start `feature.md` or `diagnose.md`.

1. Search: the `gostack:swarm` skill. Use one `general-purpose` worker per subtopic or source, with `model: sonnet, effort: medium`. Each worker returns its findings with a link or `file:line` and one claim per finding, quoted from the source. The aggregator checks that each link or path opens and that each claim matches its source.
2. Run: if a run can settle an open question, use the `gostack:experiment` skill (prepare phase, the `gostack:review` skill on the script, then run phase). If no run is needed, mark this step `n/a: <step> - <reason>`.
3. Draft: write to `<notes>/summary.md` the key items, the answer, or the recommendation with a table of trade-offs. Give the source for each claim. Mark each claim confirmed, inferred, or guess. Say what could not be confirmed.
4. Gemini review: the `gostack:gemini-review` skill, with `--path` for the draft and each local file that it cites, also outside the project, and no other file. Give the file path only: no `:line`, folder, or web link. Leave out files that hold secrets. For a file that a running job still writes, give a copy in `<big>`. If the review fails, fix the draft yourself, see the write succeed, then in a later message re-review as the review skill says, with the draft path in place of a commit range.
5. Report: the draft, with the fixes of step 4.
