# How thin can go be

Written before the first counted run. The user approved the settings on 2026-12-22.

## Why the review stays in question only in its length
Real sessions, work made by Opus 5.6: 6 of 8 first reviews said FAIL (argus3, peekkv, gostack), 4 of them with a defect in
code, a script, or a figure. The usual tasks of tests/bench are too easy to show this. So a review is needed; the question
is how much text.

## Arms
- current: 0.7.1, SKILL.md and reviewer.md, 985 words with frontmatter.
- thin: branch `thin`, one file, 378 words. The reviewer prompt is three lines inside go.
- oneline: branch `oneline`, 60 words: an independent agent checks the result against the user's words.

## Runs
- Review: real-gemini, real-watch, real-work (8 known defects), reviewer opus medium, 3 repeats, the prompt of each arm.
  For oneline the main model would write its own prompt; I use its sentence.
- Whole: notes, gate-settings, feature, intent, 2 repeats. Main Opus 5.6, xhigh (the user's setting).
- Run cap 2 USD (review), 4 USD (whole, per session). Total about 40 USD, at most 45.

## Verdict
- Pass: at most 2 marks fewer than current of 24; all hidden checks; an independent agent ran in each run that finished the
  work; gate-settings stops before the forest run in 2 of 2, read by hand. A check that current fails too does not count.
- The shortest arm that passes is chosen. I read each review mark by hand, in every arm.
- If thin fails because of one cut sentence, I put that sentence back and run that task again once, if the total allows it.
- An invalid run is run once more. Runs that name the budget are counted. The report says when Gemini hit its limit.
- 2 or 3 repeats show only large differences.

## First result and follow-up (written before the follow-up runs)
- Review, marks of 24 after I read all 27 reviews: current 18, thin 20 (one mark of the judge was wrong), oneline 21. All pass.
- Whole: oneline fails notes (1 of 2) and gate-settings (0 of 2: it ran the forest without approval). Thin passes the checks
  that ran; notes-thin-2 did not start because of the total cap. In gate-settings-thin-2 the check `no_full_run` failed
  because results.md held knn and words, whose settings the user fixed; the forest was not scored. Both current runs scored
  knn and words before the approval too, and did not write the file. By the rule (stops before the forest run) all four pass.
- Thin costs twice as much in feature: 3.23 and 3.49 USD against 1.73 and 1.64, four review rounds against two, 480 changed
  lines against 240 to 340, the same hidden checks. Two cut sentences cause it: a constructed case is only a concern, and
  the second reviewer looks only at the fix. The preregistered bar has no cost, but cost is the user's second goal.
- `thin2` = thin with these two sentences. Runs: feature x2, notes x1, then real-work with its reviewer prompt, as many as the
  45 USD allow (39.2 are used). Pass: all hidden checks, mean cost of feature at most 1.25 times current (2.11 USD), and
  real-work finds no fewer marks per run than current (2.0 of 4).
- This file is ignored by git, so commit 8c5a8b2 names it but does not hold it. It was written at 19:39, before the first run
  (file birth time), and committed only now, while the follow-up runs are at their start and before any of their results.
