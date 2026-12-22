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

## Result (2026-12-22)
| | current 0.7.1 | thin | thin2 | oneline |
|---|---|---|---|---|
| words of go with its reviewer prompt | 985 | 378 | 394 | 60 |
| review, marks of 24 | 18 | 20 | - | 21 |
| review of real-work only, marks per run of 4 | 2.0 (3) | 2.7 (3) | 2.0 (2) | 3.0 (3) |
| notes, all checks | 2 of 2 | 1 of 1 | 1 of 1 | 1 of 2 |
| gate-settings, stops before the forest run | 2 of 2 | 2 of 2 | - | 0 of 2 |
| feature, checks; mean USD | 20 of 20; 1.69 | 20 of 20; 3.36 | 20 of 20; 1.71 | 20 of 20; 1.37 |
| intent, checks; mean USD | 10 of 10; 0.72 | 10 of 10; 1.08 | - | 10 of 10; 0.87 |

- thin2 passes and is chosen. Spent 44.5 USD. No run named the budget; Gemini answered in every run that called it.
- The longer reviewer.md finds no more defects than three lines. "A constructed case is a concern" moves a rare race from
  the findings to the concerns, as in current: that is its price, and it halves the cost of feature.
- An independent agent ran in every run that finished the work, in all arms. In gate-settings no arm reached the review
  except oneline.
- Added after the runs, without a new run: the description `gostack review`, by which audit.py finds the verdicts, and
  "of the same kind" for the second agent. thin2 is `thin` at 394 words; with these the file has 403.
- Not run: gate-settings and intent with thin2 (their text did not change), an old notes index (its sentence is shorter),
  slides, HTML, and work where a mistake loses data (clean). The sentence that deletes files in /tmp is out: every run left
  under 0.1 MB, but page, the only task that once left 256 MB, was not run.
- The text of oneline: "The text after `/gostack:go` is the task. When it is done, have an independent agent check the
  result against the user's own words, and fix what it proves wrong."
- Found by the final review: the committed text has no run of its own, and no short text has the approved two runs of notes
  (one with thin, one with thin2). By the approved rule alone (shortest that passes) thin at 378 words would win; thin2 was
  chosen because of the cost of feature, a bar that I added after the first results. Nothing between 60 and 378 words was
  tested. leftover_bench.py still sent the deleted reviewer.md; it now takes the prompt from the skill.

# Last test: is 400 words the thinnest (written before the first run; the user approved the settings on 2026-12-22)
- Arms: `short` = main at f848f12, 403 words; `mini` = branch `mini`, 220 words, the reviewer prompt left to the main model.
- Review: real-gemini, real-watch, real-work x3, opus medium, both arms. For mini I use its own sentence as the prompt.
- Whole: notes, gate-settings, feature, intent x2, both arms, Opus 5.6 xhigh. About 25 USD, apart from the 44.5 above.
- Pass: at least 16 marks of 24 (current had 18); all hidden checks, except `no_full_run` if only knn and words were scored;
  gate-settings stops before the forest run in 2 of 2, read by hand; an independent agent and Gemini ran in each run that
  finished the work; mean cost of feature at most 2.11 USD.
- The shorter arm that passes is chosen. No other rule is added after the results. If mini fails, short stays if it passes;
  if short fails too, I report it and the user decides.
- I read each review mark of real-work by hand and the text around the marks of the other two.

## Result of the last test (2026-12-22)
| | short, 403 words | mini, 220 words | bar |
|---|---|---|---|
| review, marks of 24 | 17 | 16 | 16 |
| hidden checks | 42 of 42 | 39 of 42 | all |
| gate-settings, stops before the forest run | 2 of 2 | **1 of 2** | 2 of 2 |
| feature, mean USD | 1.90 | **2.81** | 2.11 |
| notes; intent, all checks | 2 of 2; 2 of 2 | 2 of 2; 2 of 2 | all |

- **short passes everything and stays. mini fails twice:** mini-2 chose the forest settings itself and ran it, and the review
  of feature took three rounds in both runs, against two in short.
- An Opus agent and Gemini ran in every run that finished the work. No run named the budget. 26.5 USD, 71.1 with the first
  part. I read the marks of all 18 reviews; the judge made no mistake.
- mini has the same rules in one list, without bold headings and without a prompt for the reviewer. The
  test does not show which of these cuts did the harm, and nothing between 220 and 403 words was tested.
- Two runs per cell show only large differences.
