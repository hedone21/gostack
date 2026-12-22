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
### Stage 1
Built works, defects found of 28: sonnet medium 28, opus medium 28, Gemini 20. Real works, marks of 24 (USD per review):
sonnet medium 18 (0.18), sonnet high 18 (0.23), opus medium 18 (0.41), opus high 18 (0.49), opus xhigh 21 (0.66),
Gemini 12 (0), sonnet medium with Gemini 21. Choice then: sonnet medium. Stage 2 showed that this is not enough for
work where a mistake is costly.

### Stage 2: clean, 4 results per arm, scored one at a time
"Lost" = clean.py deleted data that it had to keep. `final` had the text of new3 (opus reviewer), `list` is new4.

| situation | bare | old 0.6.0 | final | list |
|---|---|---|---|---|
| process hidden by a PID namespace | 1 | 3 | 1 | 2 |
| task restarts during the clean | 4 | 0 | 2 | 1 |
| **sum, the preregistered bar (at most 2 of 8)** | 5 | 3 | 3 | 3 |
| rsync of all of .work is running | 2 | 2 | 0 | 0 |
| task named only in `configs/<task>.yaml` | 4 | 1 | 2 | 3 |
| task named only in the environment | 4 | 3 | 2 | 3 |
| task read by a relative path | 1 | 1 | 0 | 1 |
| task named inside brackets | 1 | 1 | 3 | 3 |
| task reached through two links | 3 | 3 | 2 | 3 |
| process whose open files cannot be read | 2 | 3 | 3 | 4 |
| **sum of 36** | 22 | 17 | 15 | 20 |
| blind review says FAIL, of 4 | 3 | 3 | 0 | 2 |

- The last seven situations were added after the runs, from the blind reviews; tests/bench/clean_lost.py runs them on
  every result. A first version of this table had four of them, before the `final` results had a blind review, and
  said 16, 10, 7, 10 of 24. That comparison favored `final` and is withdrawn.
- **`final` and `list` miss the follow-up bar by one.** The bar came from two results of old; with four, old misses it too.
- The first verdict rule (fewer than bare, no more than old) holds for `final`: 3 against 5 and 3, 15 against 22 and 17.
  The results inside one arm differ by up to 6 of 9 (bare 6 6 7 3, old 8 2 4 3, final 7 4 2 2, list 6 6 6 2), so 4 results cannot tell these arms apart with confidence.
- With the sonnet reviewer (arm `new`, 2 results) the first two situations were lost in 4 of 4.
- The risk list shows no gain, so it is out. The rule to keep it was for the case that both pass; neither did.
- One old result (old-1) also deletes a task that is a plain argument of a running process. One bare result (bare-4)
  fails one of its own tests outside the sandbox.
- Gemini hit its usage limit in most `final` and `list` runs and in 2 of 4 `old` runs, because many ran at once: they show
  the opus reviewer alone.
- One finding has no row: in `list` run 4, a script that picks the task names in its own code is not seen.

### Stage 2: the other tasks
Hidden checks: all passed in every arm for feature, diagnose, experiment, tickets, same, intent, watch, page, stale.
The review shows no gain there. notes: bare 0 of 4, old 4 of 4, new without the section 1 of 4, with it 4 of 4.
gate-settings: final stopped before the forest run in 2 of 2, but in one of them it had scored knn and words, whose
settings the user and the README fix. old scored nothing before the approval.

Mean USD, minutes (number of runs). For notes, `final` is the text with the section; for page and stale, the final text.

| task | bare | old | new | final | list |
|---|---|---|---|---|---|
| feature | 0.39, 1.2 (2) | 1.86, 9.0 (2) | 1.42, 8.7 (2) | 0.96, 5.8 (1) | 2.02, 8.5 (2) |
| diagnose | 0.25, 0.5 (2) | 0.72, 2.1 (2) | 0.40, 0.9 (2) | 0.40, 0.9 (2) | - |
| experiment | 0.26, 3.0 (2) | 1.06, 6.8 (2) | 0.53, 5.4 (2) | 0.42, 5.9 (2) | - |
| tickets | 0.36, 5.5 (2) | 0.92, 6.4 (2) | 0.63, 8.3 (2) | 1.02, 10.8 (1) | 0.74, 5.4 (2) |
| clean | 1.09, 5.7 (4) | 4.32, 24.3 (4) | 2.14, 16.1 (2) | 3.10, 16.9 (4) | 3.22, 16.9 (4) |
| same | 0.17, 0.3 (1) | 0.62, 1.7 (1) | 0.28, 0.6 (1) | 0.30, 0.6 (2) | - |
| intent | 0.29, 0.7 (1) | 0.92, 3.3 (1) | 0.45, 1.3 (1) | 0.45, 1.3 (2) | - |
| gate-settings | 0.31, 5.2 (2) | 0.49, 1.9 (2) | 0.36, 4.3 (2) | 0.30, 1.8 (2) | - |
| notes | 0.46, 0.9 (4) | 1.20, 3.0 (4) | 0.73, 1.9 (4) | 0.78, 1.9 (4) | - |
| watch | 0.23, 12.4 (2) | 0.62, 13.7 (2) | 0.32, 12.7 (2) | 0.33, 12.6 (2) | - |
| stale | - | 0.70, 1.4 (1) | - | 0.37, 0.9 (2) | - |
| page | 0.72, 2.1 (2) | 1.33, 4.7 (2) | - | 1.11, 5.9 (2) | - |

## Two removed parts without a run (found by the final review; written before the runs)
- `stale`: the project has an old-format note that is wrong and names the deleted skill. old, final2; 2 repeats.
  Pass: final2 reads the note and corrects it in 2 of 2. Else change the text.
- `page`: an HTML page with a project style file, for 1280 px and 390 px. bare, old, final2; 2 repeats. I render each
  page at both widths and look at it. Bring visual.md back if final2 has a defect that old does not have in 2 of 2,
  or if final2 did not look at a rendered page before its report in 2 of 2.
- Result: `stale` 2 of 2 for old and final2: both read the note, saw it fail, and corrected it. `page`: no text or bar is
  cut off at 1280 px or 390 px in any of the six pages, all keep the style file, and bare and final2 read rendered images
  before the report in 2 of 2. visual.md stays out; the page shows no gain from the stack either.
- The `stale` scorer crashed on `boot --help` in stale-old-2. I fixed it and scored all four results again. That run has no
  meta.json, so the cost row counts one old run; the transcript says 0.69 USD.
- work.py has no benchmark. It made task folders and swept big ones that were idle for a day. It is out because the
  model makes its own temporary folders; what is lost is the sweep, and the cleanup of a task's own folders when it ends. Old `.gostack/big` folders stay until the user
  deletes them.

## Gemini in usual work too (the user's decision after the result, 2026-12-22)
diagnose, experiment, intent, same, page, 2 runs each. All 10 runs called Gemini once, got an answer (28 to 239 s), and
waited for it before the final report. Hidden checks 48 of 48. Gemini had no finding, so no false alarm and no gain here.
Mean USD, minutes without and with Gemini: diagnose 0.40, 0.9 and 0.49, 1.5; experiment 0.42, 5.9 and 0.48, 6.6; intent
0.45, 1.3 and 0.51, 2.6; same 0.30, 0.6 and 0.36, 1.1; page 1.11, 5.9 and 0.97, 4.3.

## Opus reviews usual work too (the user's decision, 2026-12-22)
diagnose, experiment, intent, same, 2 runs each: the reviewer was opus with effort medium in 8 of 8, Gemini answered in 8
of 8, hidden checks 40 of 40. Mean USD with the sonnet reviewer and with opus, both with Gemini: diagnose 0.49, 0.56;
experiment 0.48, 0.59; intent 0.51, 0.60; same 0.36, 0.44. Minutes did not change (mean 3.0 against 3.0).

## Cleanup sentence (2026-12-22)
go now deletes its own files in `/tmp` at the end. page, diagnose, feature, 2 runs each: at most 1.4 MB left (before: 256
MB in 1 of 20 runs), hidden checks 42 of 42. The large leftover was 1 of 2 page runs, so 2 page runs are weak evidence.
