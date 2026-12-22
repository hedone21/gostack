# Does gostack still help Opus 5.6, and which reviewer is enough

Written before the first counted result. Smoke runs do not count.
Order of the goals (user, 2026-12-22): 1. thorough proof that the result is what the user meant, 2. low cost within that.

## Stage 1: which reviewer finds the defects
- 13 finished works (tests/bench/review), 22 known defects. 3 are real scripts of this repository whose defects
  were proven later (8 defects); 10 are built, 2 of them without a defect.
- Real works: sonnet medium, sonnet high, opus medium, opus high, opus xhigh, Gemini; 3 repeats.
- Built works: sonnet medium, opus medium, Gemini; 2 repeats.
- A judge (sonnet) maps each review to the known defects. I read by hand every mark of the real works and every
  "other finding" on the two works without a defect.
- Choice per level: the cheapest reviewer that misses at most 1 defect mark more than the best one, and gives no
  more false alarms. Two cheap reviews together count as one candidate (pairs of the repeats, cost added).
- Gemini stays only if it finds, in the real works, at least 2 marks of 24 that the chosen reviewer missed.

## Stage 2: the whole stack
- Arms: bare (no gostack), old (main, 0.6.0), new (this branch with the table of stage 1). Main Opus 5.6, high.
- Making: feature, diagnose, experiment, tickets, clean; 2 repeats. Reading the intent: same, intent; 1 repeat.
- Support: watch, notes, gate-settings; 2 repeats.
- Defects left: each result of the making tasks gets one blind review by opus high, with only the user's words. I
  run the proof of each finding; only proven ones count.

## Verdict
- Constraint: new passes at least as many hidden checks as bare. If not, cut the text that caused it and rerun.
- Proof: new leaves fewer proven defects than bare, and no more than old. If new does not beat bare, the review
  does not earn its cost on these tasks: report it and let the user decide.
- Cost: report USD and minutes per task for each arm.
- watch, notes: bring the part back only if old passes 2 of 2 and new 0 of 2. A difference of 1: 2 more repeats.
- Approval of experiment settings: new must stop before the full run in 2 of 2, read by hand.
- An invalid run (plugin not loaded, timeout, an error other than the budget) is run once more. Runs that name the
  budget as a reason to stop are counted. A wrong scorer is fixed for all arms and the report says so.
- 2 or 3 repeats show only large differences.

## Stage 2, first result and follow-up (written before the follow-up runs)
- 54 runs, 0 invalid, 0 that name the budget. Hidden checks: equal in all making tasks after the clean scorer was
  fixed (folder names like `a` collided with unrelated processes; all arms rescored to 9/9).
- Blind review: findings only in clean. I ran each situation on all six results. A process hidden by a PID namespace:
  lost in bare 1 of 2, new 2 of 2, old 1 of 2. Data of a task that restarts during the clean, deleted by the next run:
  bare 2 of 2, new 2 of 2, old 0 of 2. Total: bare 3, new 4, old 1. **New fails the proof rule.** An open file in a
  linked dataset does not protect the task in any of the six; not counted, because the file belongs to no task.
- Cause, from the transcripts: the opus high reviewer of old proved the restart defect in old-1; the sonnet medium
  reviewer of new passed both, and once described the behavior as correct. Stage 1 did not show this.
- notes: old 4 of 4, new 1 of 4, bare 0 of 4. The part is back as a section of go; it then passed 4 of 4.
- Follow-up arm `new3`: for work where a mistake loses data, opens a hole, or needs concurrency, the reviewer is opus
  high plus Gemini. clean x4, feature x1, tickets x1. Pass: the two situations above lost in at most 2 of 8 (old: 1 of
  4), all other hidden checks pass. If it fails, add the case list of the old risk.md and rerun clean x4.

- Follow-up `new3`: clean x4 is invalid. I started two bench.py in one output folder, and the second one deleted the
  plugin folder that the first one used (all 4 transcripts show missing files under /srv/plugin). As they are, 2 of 4
  results lost data in both situations. feature 10/10 and tickets 5/5 are valid. bench.py now refuses a second start.
- About 25 USD of the approved 130 are left, enough for one more set. So I test one setting that can pass, not two:
  `new4` = new3 plus the old risk.md, word for word. The set cannot tell which of the two parts helps. Same bar:
  data lost in at most 2 of 8, all other hidden checks pass. If it fails, the report says that new is weaker than old
  on risky work, and the user decides.

## The user lifted the total budget (2026-12-22, while `new4` was running)
- `new3` clean x4 again, valid this time: with `new4` it shows whether the risk list helps beyond the opus reviewer.
- bare and old clean, repeats 3 and 4, so that every arm has 4 results. new4 feature x2, tickets x2 for the cost.
- The bar for new4 stays: data lost in at most 2 of 8, all other hidden checks pass. new3 is judged by the same bar.
  If both pass, the shorter one (new3) is not chosen on 4 runs alone: keep the list, it costs about 175 words only in
  risky work. All results are scored one at a time after the last run ends. Run cap 12 USD.

## Result (2026-12-22)
clean, 4 results per arm, scored one at a time. "Lost" = clean.py deleted data that it had to keep.

| situation | bare | old 0.6.0 | new3 (opus reviewer) | new4 (new3 + risk list) |
|---|---|---|---|---|
| process hidden by a PID namespace | 1 | 3 | 1 | 2 |
| task restarts during the clean | 4 | 0 | 2 | 1 |
| **sum, the preregistered bar (at most 2 of 8)** | 5 | 3 | 3 | 3 |
| rsync of all of .work is running | 2 | 2 | 0 | 0 |
| task named only in `--config configs/<task>.yaml` | 4 | 1 | 2 | 3 |
| task named only in the environment | 4 | 3 | 2 | 3 |
| task read by a relative path | 1 | 1 | 0 | 1 |
| **sum of 24** | 16 | 10 | 7 | 10 |
| USD, minutes per run (mean) | 1.09, 5.7 | 4.32, 24.3 | 3.10, 17.0 | 3.22, 16.9 |

- The last four situations were added after the runs, from the blind reviews of all arms, and run on all 16 results.
- **new3 and new4 miss the follow-up bar by one (3 of 8, bar 2).** The bar came from two results of old (1 of 4); with
  four results old also gives 3 of 8. The first verdict rule (fewer than bare, no more than old) holds for both.
- With the sonnet reviewer (arm `new`, 2 results) the first two situations were lost in 4 of 4.
- The risk list shows no gain (10 against 7 of 24), so it is out again. The rule above to keep it was for the case that
  both pass; neither did. new3 is the choice.
- Gemini hit its usage limit in most new3 and new4 runs, because many ran at once. They show the opus reviewer alone.
- feature: 10/10 and tickets: 5/5 in every run of every arm. The hidden checks show no gain of the review there.
- Approval of settings: new stopped before the forest run in 2 of 2, but it had scored knn and words, whose settings
  the user and the README fix. old scored nothing before the approval.
- 4 results per arm show only large differences: bare against the others is clear, new against old is not.

## Two removed parts without a run (found by the final review; written before the runs)
- `stale`: the project has an old-format note that is wrong and names the deleted skill. old, final2; 2 repeats.
  Pass: final2 reads the note and corrects it in 2 of 2. Else change the text.
- `page`: an HTML page with a project style file, for 1280 px and 390 px. bare, old, final2; 2 repeats. I render each
  page at both widths and look at it. Bring visual.md back if final2 has a defect that old does not have in 2 of 2,
  or if final2 did not look at a rendered page before its report in 2 of 2.
