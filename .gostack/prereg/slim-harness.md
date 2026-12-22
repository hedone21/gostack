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
