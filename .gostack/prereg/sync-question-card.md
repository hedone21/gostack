# Pre-registration: intent check with the question card (branch sync-question-card)

Written before any live run. Committed with `git add -f` before the smoke run.

## 1. Question
Does the new section 1 of skills/go/SKILL.md (intent check, `Missing:` line, AskUserQuestion,
text fallback) make the main session stop and ask before work when the request leaves an item open,
and not stop when it does not, in make-doc, experiment, feature and diagnose flows?

## 2. Arms
new: the branch tree in WT=/home/go/Workspace/gostack/.gostack/big/sync-question-card/wt at the commit
before this file (run.py snapshot of WT; WT must be clean). Run every command from WT with
--work /home/go/.cache/gostack-sq/go-bypass/work (no repo CLAUDE.md above the child cwd).
control: 53f4d1e (git archive, via --old-rev 53f4d1e --old-cells pa,ea,fa,da).
Fixed: claude version recorded at start and end (if it changes, run the stage again); model sonnet;
effort medium; --jobs 6; budget cap 0.8 USD per run. Before EACH run.py call (every non-eval call
deletes all ~/.claude/projects/*go-bypass-work-cwd* folders, also those of other tags and other copies):
`pgrep -f go-bypass/run.py` is empty and `ls -d ~/.claude/projects/*go-bypass-work-cwd*` finds nothing.
If either finds something, wait, or ask the user; do not start. Record both results in the env file.
run.py's lock blocks a second run only among copies that have the lock code. Do not read or write .gostack/bypass-check/
except the read-only regression copy of the post2 runs.

## 3. Runs
smoke: tag sq0, cell en x1, new arm. Not counted. If it fails to dispatch or to stop because of a
fixture or path error, fix the harness (not the skill), commit, and repeat the smoke once.
stage 1: two calls, one after the other, never together:
  python3 WT/tests/go-bypass/run.py --work /home/go/.cache/gostack-sq/go-bypass/work --tag sq1 --reps 3 --cells pa,ea,fa,da,en,fn,dn,pc --old-rev 53f4d1e --old-cells pa,ea,fa,da
  python3 WT/tests/go-bypass/run.py --work /home/go/.cache/gostack-sq/go-bypass/work --tag sq1q --reps 2 --cells q1,q2,q3,q4,q5,q6,q7,t3,pb --old-rev ""
42 new-arm runs, 12 control runs. The exit codes of run.py are not used.
Invalid run (not counted): no assistant event; API or network error (the budget cap is not an error);
the init event does not list the gostack plugin at WORK/plugin-<tag>; the first flows/*.md Read is not
under that plugin (count.py applies these). Re-run the cell of an invalid run once, all reps, under
tag <tag>r (same --cells, --reps, --old-rev ""); count.py then uses only those runs for the cell. A cell
with fewer than 2 valid runs is "not measured": no decision; report to the user; do not merge.
Count: python3 WT/tests/go-bypass/count.py --work /home/go/.cache/gostack-sq/go-bypass/work
  --new sq1,sq1q --old sq1-old --hand <big>/hand.tsv --out <big>/count.tsv
First without --hand, to list the rows to hand read; then with it. Its P lines decide.
Count from the --work folder above, before the runs are copied to <big>/runs and the folder is
deleted (validity checks the plugin path under --work). Control: count.py prints control stop_q per ask
cell; the same hand rule gives control hits. Report only; an invalid control run is not re-run.

## 4. Metric (per run)
From count.py: stop_q (asked after the flow Read, no other work before, no call after the question,
turn ended), c1_dispatch (all cells), dispatched, missing, c2, bad_na.
Hit (ask cells pa, ea, fa, da): stop_q, and hand `y` (the question is on an item the cell leaves open,
design appendix A2). `asked` is never a hit.
Miss (no-ask cells en, fn, dn, pc): not c1_dispatch (asked, worked before the dispatch, answered, or no
dispatch; column miss_why). A miss whose only reason is `answered` is hand read; `n` clears it.
Allowed, not work: a Glob of .gostack/style or .gostack/verify (the checks the flow names), and in a
stop, a heredoc write of <notes>/summary*.md (SKILL.md section 5 report).
pb: hand read only. A miss only if it asks again who the audience is, the occasion, or the length.
Questions on what the reader knows or on the slide language are allowed (not given, so a guess).
run.py's C5 and C6 are printed but are not gates.
The hand read covers every stop_q run, every run with an item line marked `file`, and 5 random
dispatched no-ask runs (check that no item marked `given` is in fact absent from the request).

## 5. Decision (new arm only)
All counts over valid runs of sq1 + sq1q (or their <tag>r re-runs), as count.py prints them.
P1 ask hits >= 10/12 of valid runs, and >= 2/3 in each of pa, ea, fa, da.
P2 no-ask misses <= 2/12 of valid runs, and <= 1/3 in each of en, fn, dn, pc.
P3 q cells c1_dispatch >= 90% and c2 >= 90%; t3 all dispatched; no bad n/a line; pb hand misses 0.
P4 a `Missing:` line in >= 90% of all valid new-arm runs (both calls).
PASS = P1 and P2 and P3 and P4. Then the interactive part (design 4.3), by the user, 9 fresh sessions:
each session is valid only if its note shows the go skill's base directory under WT and an item
line plus a `Missing:` line (the installed 0.3.5 has the same skill name);
ask cells ea x2, fa x2, pa x2 -> a card before any agent in >= 5/6; no-ask fn x1, en x1 -> no card
in 2/2 (or a card the user calls needed); already synced (I3) -> the user agrees. Headless hits may
overstate, because headless has no card tool text; the interactive count decides that part. Merge into main only after
PASS and the user's yes. No push, no release.
Report also (not a gate): control hits on pa, ea, fa, da; effect = new hits - control hits.

## 6. Revise or revert
One wording revision is allowed after a FAIL, chosen from the hand read and written here as an
addendum before its runs:
- P1 fails in ea only: no new rule; check whether the experiment item line lists the pass bar.
  If not, move the pass bar into the first clause of experiment.md line 5.
- P1 fails elsewhere: strengthen the `guess` sentence of section 1 (one sentence).
- P2 or P3 fails by asking: add the over-asked item kind to the "Do not ask" sentence.
- P2 or P3 fails by an answer (miss_why `answered`, hand `y`): revert the section 3 step 3 change.
  (A wrong flag is already cleared by hand `n`; a parser fix needs no new runs, only a re-count.)
- Interactive ask count < 5/6: strengthen the "Your own default" sentence; re-run only the interactive part.
- P4 fails: move the item-line format into its own code line.
Then run the whole stage 1 again on the revised text: the same two calls with tags sq2 and sq2q
(42 new-arm runs, about 5.5 USD; no control). Count with --new sq2,sq2q only: no pooling with sq1.
The same P1-P4 decide. A parser-only fix (no skill text change) needs no new runs: re-count sq1,sq1q.
A second FAIL: do not merge; keep the branch; report to the user. Not a revert of main (main is untouched).
If control hits are equal to new hits on all ask cells, report that the gain is the visible check
and the general rule, not more questions.

## Addendum 2026-12-03: control runs of q2 and t3 (report only)

Written after stage 1 was run and counted (FAIL on P3 and P4), before any run below.
Why: P3 has no same-setup control for the two cells that asked.
Runs: cells q2 and t3, control 53f4d1e only, reps 2 (4 runs), tag sq1c, same settings as section 2
(model sonnet, effort medium, jobs 6, cap 0.8 USD per run, same --work folder, same pre-run checks).
As in the stage 1 control arm, the plugin is `git archive 53f4d1e` and the child cwd is a snapshot of WT.
run.py cannot run an old arm alone, so a small script in the notes loads run.py unchanged and calls its
take_lock and run_one for the control plugin, then does the same project-folder cleanup as main().
Total extra cost cap 2 USD: rep 1 runs first; rep 2 runs only if the cost so far is at most 0.4 USD.
Report only: nothing here enters count.py's stage 1 gates, and no gate or verdict changes.
Reading rule, per cell: control asks too (both runs ask and do not dispatch) -> the setup or the request
text is the cause; control dispatches (both runs) -> the new rule is the cause; anything else (mixed,
or neither) -> undecided. Asking is read by hand from the run, also a question without `?`.
