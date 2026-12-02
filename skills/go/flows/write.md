# Flow: write a document from evidence

Use this for a paper, a report, a design note, or a reply to reviewers. For a reply that needs a new result, use `experiment.md` first.

The goal must cover the kind of document, the reader, and where the evidence is (data, runs, notes, reviewer comments). If the user did not give the reader, ask before step 1. Do not assume it.

1. Plan: a `general-purpose` agent with `model: opus, effort: high`. The outline, and for each claim, number, and figure, its source (file, run id, or citation). Do not include a claim that has no source. Ask the user for the source, or leave the claim out.
2. Draft: a `general-purpose` agent with `model: sonnet, effort: medium`. Numbers, tables, and figures come from scripts that read the stored data, not from memory. Keep a copy of the data with its source next to the figure. Do not change text that the user did not ask to change. Report a mismatch between the data and the text instead of fixing it.
3. Check: the `gostack:review` skill. The reviewer compares each claim with its source and keeps only the mismatches that it proves by opening the source or re-running the script.
   If the review fails, send the findings to the drafter (SendMessage). Do not use the `gostack:tdd` skill. Then ask the same reviewer to check again.
4. Report: the path of the document, the mismatches found, and the claims that have no source.
