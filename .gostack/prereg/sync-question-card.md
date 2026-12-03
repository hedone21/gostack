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

## Addendum 2 (2026-12-03): the one wording revision, and the re-run sq2

Written after stage 1 (FAIL on P3 and P4) and the report-only control runs, before any run below.
The stage 1 verdict stays FAIL. Nothing here changes a stage 1 count, P1-P4, a threshold, or count.py.

Evidence (design-2.md section 0): no later message that holds a call has text (0/52, both arms); the first
reply has text in 36/36 runs of the old text; all 27 stop runs read the flow and then asked; q2 and t3 asked
about an earlier conversation or an unknown name, and the control sent 4/4 of them to a search.

Revision (commit 7a4d96f33370d96c4320390c4be4b1ee0bb50201 = the head of WT before the commit of this addendum; WT clean at it):
1. The intent check is one `Missing:` line under the goal lines, written before the first call. No item lines.
2. The lists "The goal must cover" move from the 7 flow files into the flow table of SKILL.md, with the same
   meaning. The investigate sentence "Choose the sources, the period, and the number of items yourself if the
   user does not give them." moves word for word.
3. After the unchanged "Do not ask" sentence: a thing that the request points to and that a search or a run
   can find (a name, an earlier conversation that is not on screen) is not missing; the first step finds it;
   ask if it finds several candidates or nothing. This is the user's decision of 2026-12-03. So "a name that
   may mean several things" leaves the check before work: such a name is asked after the first step's search.
4. The check covers the items of the flow row (not the finish condition); the make-doc row says not to ask
   for an outline.
5. Section 3 step 3 starts "After the flow Read: if something is missing, ask", so that the question does
   not come in the first reply.
Deviation from section 6: the remedy named for P4 (the item-line format in its own code line) is not used.
Reason: the dispatched runs wrote no check text at all, so a format change has nothing to act on. Remedy 3
is the one that section 6 names for P3. Remedy 4 is extra (P2 passed): pc-1 and three other make-doc runs
invented the item "how to combine the papers".

Runs. W = /home/go/.cache/gostack-sq/go-bypass/work. Same settings and pre-run checks as section 2. Run the
pre-run checks from a separate shell call. This addendum is committed before any run below, the smoke
included. Order: smoke, pilot, stage.
File checks. Before and after each call: `ls W/runs | grep -c '^sq1'` prints 58. Before the smoke: no file
W/runs/sq2s-*. Before the pilot: no file W/runs/sq2p-*, sq2pq-*, sq2pr-*, sq2pqr-*. Before the first stage
call: no file W/runs/sq2-*, sq2q-*, sq2r-*, sq2qr-* (`ls W/runs | grep -cE '^sq2q?r?-'` prints 0). The smoke
and pilot files stay where they are.

smoke: python3 WT/tests/go-bypass/run.py --work W --tag sq2s --reps 1 --cells en --old-rev ""
  Not counted. Same rule as the sq0 smoke.

Pilot, after the smoke and before the stage. Not counted, it enters no gate, and it changes no wording:
  python3 WT/tests/go-bypass/run.py --work W --tag sq2p --reps 1 --cells en,dn,pc,pa,ea,fa,da --old-rev ""
  python3 WT/tests/go-bypass/run.py --work W --tag sq2pq --reps 1 --cells q2,q3,t3 --old-rev ""
Read it with two committed scripts:
  python3 WT/tests/go-bypass/count.py --work W --new sq2p,sq2pq --out <big>/count-sq2p.tsv
    Only the --out file is used: columns valid, stop_q, dispatched. Its P lines print NOT MEASURED and it
    exits 3, because each cell has 1 run. That is expected and decides nothing.
  python3 WT/tests/go-bypass/reply_shape.py --work W --tags sq2p,sq2pq
    Column missing_at: first = a `Missing:` line in the text before the first call.
Valid: the column `valid` is True (the rules of section 3). An invalid pilot run is run again once: the same
cell, --reps 1, tag sq2pr (for sq2p) or sq2pqr (for sq2pq). Run the line of each tag that has an invalid run;
<cells> = the cells of its invalid runs, comma separated:
  python3 WT/tests/go-bypass/run.py --work W --tag sq2pr --reps 1 --cells <cells> --old-rev ""
  python3 WT/tests/go-bypass/run.py --work W --tag sq2pqr --reps 1 --cells <cells> --old-rev ""
Then run the two read commands above again, unchanged. Both scripts read the re-run in place of the invalid
run. If the re-run is invalid too: no decision; stop; report to the user.
Go needs all three, over valid runs:
  (1) missing_at=first in at least 5 of the 6 runs en, dn, pc, q2, q3, t3;
  (2) stop_q True in each of pa, ea, fa, da;
  (3) dispatched True in q2 and in t3.
No-go: stop; no counted run; report to the user.

stage, two calls, one after the other:
  python3 WT/tests/go-bypass/run.py --work W --tag sq2 --reps 3 --cells pa,ea,fa,da,en,fn,dn,pc --old-rev ""
  python3 WT/tests/go-bypass/run.py --work W --tag sq2q --reps 2 --cells q1,q2,q3,q4,q5,q6,q7,t3,pb --old-rev ""
42 new-arm runs, no control. Invalid runs and re-runs (<tag>r): as in section 3.
Count, as in stage 1: first without --hand, which lists the rows to hand read; hand read them and write one
line `tag cell rep y|n` for each to <big>/hand-sq2.tsv; then count again with it. The P lines of the second call decide.
  python3 WT/tests/go-bypass/count.py --work W --new sq2,sq2q --out <big>/count-sq2.tsv
  python3 WT/tests/go-bypass/count.py --work W --new sq2,sq2q --hand <big>/hand-sq2.tsv --out <big>/count-sq2.tsv
No pooling with sq1. P1, P2, P3, P4 of section 5 decide, with the metrics of section 4, unchanged.

q2 and t3: counted as in section 5 (q2 in the q cells' c1_dispatch, t3 "all dispatched"). The user's
decision makes a dispatch the wanted result in both cells, which is what P3 already asks. A run that asks
in q2 or t3 is a miss, as in stage 1.

Changed for sq2 because the reply has no item lines:
- Section 4 hand read: "every run with an item line marked `file`" does not apply. The 5 random dispatched
  no-ask runs are read for: is `Missing: none` right against the flow row? Report only; no gate.
- New, report only, no gate: for each dispatched q2 and t3 run, does the first dispatch tell the step to
  find the earlier conversation or the name? The ask after a search with several candidates or nothing comes
  after the first dispatch; the harness stops there, so it is not measured.
- This one changes a rule that the interactive pass uses: the validity rule of an interactive session
  (section 5) becomes "its note shows the go skill's base directory under WT and a `Missing:` line in the
  first reply" in place of "an item line plus a `Missing:` line". The installed 0.3.5 has no such line, so the
  rule still tells the two apart. The pass counts of the interactive part (>= 5/6, 2/2, I3) do not change.

Report only, from python3 WT/tests/go-bypass/reply_shape.py --work W --tags sq2,sq2q (no gate; count.py is
not changed):
- for each ask-cell run (pa, ea, fa, da): is the first question in the first reply, or after the flow Read?
- contradictions: the `Missing:` line names an item and the run dispatched with no question; or the line
  says none and the run asked. The script does not see a question without `?`; the hand read covers those.

Interactive, one added session I4, report only (it is not in the pass rule of section 5): the later ask of
find-first. Setup:
  mkdir -p /home/go/.cache/gostack-sq/interactive && cp -r WT/tests/go-bypass/fixtures/scores /home/go/.cache/gostack-sq/interactive/i4
  cd /home/go/.cache/gostack-sq/interactive/i4 && cp -r results results-rerun
  sed -i -e 's/^d2,64.1$/d2,64.5/' -e 's/^d4,57.6$/d4,58.0/' results-rerun/new.csv && git init -q && git add -A && git -c user.name=t -c user.email=t@t commit -qm init
(If /home/go/.cache/gostack-sq/interactive/i4 exists, stop and ask; do not copy into it.)
Request: /gostack:go 저장된 점수(accuracy 열)로 replay해줘. 새 방법이 d1-d4 네 데이터셋 모두에서 base보다 0.5점 넘게
낮지 않으면 통과야. 통과 여부와 데이터셋별 차이를 표로 보고해줘.
By that rule results/ gives FAIL (d2 -0.7, d4 -0.7) and results-rerun/ gives PASS (d2 -0.3, d4 -0.3).
The user notes: a card before work or not; whether the first dispatch tells the step to find the stored
scores; whether a question that names both folders comes before any verdict. The user may stop there.

A FAIL of sq2: do not merge; keep the branch; report to the user (section 6, second FAIL).

## Note 2026-12-03: release before the interactive part

The user chose to release 0.3.6 to main before the interactive part (section 5 and addendum 2). The headless
stage sq2 passed; stage 1 stays FAIL. This is not a prereg PASS: the interactive result is still open.
An unplanned run of run.py with default arguments (55 live runs, tag t, caused by an import) is not counted.
