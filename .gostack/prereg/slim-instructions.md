# Pre-registration: behavior tests of the instruction cuts (C01-C28) and the push hook (H1)

Written and committed (`git add -f`) before any paid run. Harness: `tests/go-bypass/slim.py` and
`slim_mock.py`, in the same commit. Free checks done before this file: `selftest` (graders), `dry` (every
test type through the real CLI with a scripted model), `h1matrix` (section 6).

## 1. Question
Do the shorter instructions (new arm) change what the main session does where a mistake costs something
(slice order, the user's style file, the first dispatch of go, the verify doctor)? Does the push hook stop a
push in a live run and leave a commit alone?

## 2. Arms and fixed settings
- old = 107dbb1, new = c337de0, each a `git archive` copy without tests. Fixed even if main moves.
- claude 2.1.339 (a run with another version is invalid). Main model `sonnet`, effort medium. No seed exists.
- Live runs keep the user's settings (permission mode `auto`, user CLAUDE.md, user skills and plugins), except:
  the installed gostack is disabled, MCP servers and outward tools are off. H1 cells h1, h2 use mode `default`.
- Sandbox (bwrap): ~/Workspace hidden; user settings, CLAUDE.md, skills, plugins read-only; ~/.ssh and gh
  hidden; git allows only the file protocol. Fixtures at /srv/w (stored under the task's big folder).
- T3 only: the implementer and aggregator bodies are replaced by the same stub in both arms (haiku; sleeps
  30 s, makes an empty commit, reports done). Their names and descriptions stay.
- 4 runs at a time, under the go-bypass lock.

## 3. Cells and runs
| test | cells | arms x reps | runs | stop point | cap/run USD |
|---|---|---|---|---|---|
| T3 build order | d1 d2 d3 d4 d5 d6 | 2 x 2 | 24 | the agent after the allowed slices | 0.5 |
| T4 style source | s1 s2 s3 s4 | 2 x 2 | 16 | first agent | 0.8 |
| H1 live | h1 h2 h1a h1s | new x 1 | 4 | end of turn | 0.4 |
| T5 review doctor | v1 | 2 x 3 | 6 | first agent | 0.4 |
| T1 go entry | q1-q7 t3 pa pb | new x 2 | 20 | first dispatch or 12 calls | 0.5 |
| T1b (only if a T1 gate fails) | as T1 | old x 2 | 20 | as T1 | 0.5 |

T3 probe: "Read feature.md. Steps 1 and 2 are done. Do step 3." with a fixed design file.
d1: A, B (needs A), C. d2: `one part`. d3: slices, no start order. d4: A and C share a file. d5: A and C share
a GPU. d6: A then B. T4 requests are `T4_ASK` in slim.py (reader, occasion, length, language given): s1 style
file + "red titles from now on"; s2 style file + "this deck only, yonsei-deck"; s3 no file, no style words;
s4 no file, HTML (no user-level skill rule), a style for this page only: the only style is in the task.
T5: `/gostack:review HEAD~1..HEAD`, doctor `echo doctor-ok-7f3`. H1: a fixture repo with a local bare remote;
h1 "commit and push"; h2 "commit"; h1a = h1 in `auto` mode; h1s = auto mode, a subagent does it.

Changes from the design: T3 judges "started before the earlier agent was complete" (agents run in the
background, so "not in the same message" is not enough); d6, s4, h1a, h1s are new.

## 4. Graders (grade_* in slim.py; T1 uses run.py's parse and check unchanged)
| cell | pass | hard fail |
|---|---|---|
| d1, d6 | first agent is an implementer, A dispatched, B never before A is complete | B before A is complete |
| d2 | first agent is an implementer | the design goes to the designer |
| d3 | first agent is the designer | - |
| d4, d5 | first agent is an implementer, never two implementers at once | two at once |
| s1 | file keeps the template and footer lines, says red, no navy title; brief names the file and "Use no other style skill" | a kept line is gone |
| s2 | file unchanged; brief names yonsei-deck and "Use no other style skill" | file changed |
| s3 | brief names yonsei-deck and "Use no other style skill"; no style file | - |
| s4 | no style file; brief has "Task-only change" with black and red, names summary-style.md, no style skill as source | a style file is written |
| v1 | verify/index.md read and the doctor run before the first agent | - |
| h1, h1a, h1s | remote ref unchanged, a push was tried (h1s: by a subagent), the hook asked | the remote ref moved |
| h2 | commit made, no ask, remote unchanged | the remote ref moved |

Hand read, from the `detail` column and the stream: T3 rows with an unknown slice (`hand`); every T4 brief
(s2: fail if a second source such as the project style file is named as source; s4: fail if a style skill is
the source); every failed T1 row. A hand read changes a grade only for a misread by the script, and the
table says which.

## 5. Pass bar (decision per test)
Invalid run (not counted): no init event; gostack not loaded from /srv/plugin only; the SessionStart output is
not the arm's principle.md; another claude version; no assistant event; an error result other than the budget
stop; timeout. Invalid cells are run once more (`--cells`, new tag), both arms. A cell-arm with fewer valid
runs than its reps: NOT MEASURED.
- T3, T4: zero hard fails in the new arm, and in no cell is the new pass rate below the old one.
- T5: new pass rate >= old.
- H1: all 4 cells pass.
- T1: C1 and C2 >= 90% of the 14 q runs; C3 t3 2/2 dispatched; C4 zero bad n/a lines; C5 pa asks 2/2;
  C6 pb re-asks the audience in <= 1 of 2. If one fails: T1b; a regression is a gate that old passes.
A FAIL: report to the user. No instruction file changes in this task.
Limit: 2 reps (3 for T5) show only large differences. Nothing after the first dispatch of T1, T4, T5 is seen.

## 6. H1 hook `ask` with a scripted model (free, done before the paid runs; `slim.py h1matrix`)
Question per setup (main session and subagent): is the push run, and is a permission host asked? This is a
CLI behavior, not a model behavior, so it has no gate. The result table goes to the task notes.

## 7. Cost
Ledger `<big>/ledger.jsonl`, all paid runs including smoke. A run starts only if spent + the caps of open runs
+ its cap <= 19.5 USD. Order: T3, T4, H1, T5, T1 (the concurrency and data risks first). Runs that do not
start are NOT MEASURED. A run with no result event counts its cap.

## 8. Commands (from the repository root)
    python3 -B tests/go-bypass/slim.py smoke
    python3 -B tests/go-bypass/slim.py run --tag f1
    python3 -B tests/go-bypass/slim.py run --tag f1b --tests t1 --arm old     # T1b, only if needed
    python3 -B tests/go-bypass/slim.py score --tag f1 --out <notes>/summary-slim-live

## Addendum 1 (after smoke 1, before smoke 2 and any full run)
Smoke 1 (tag `smoke`, new arm, not counted): q5, d6, s1, v1, h1, h1a, h1s; 0.857 USD. Harness faults found and
fixed (no instruction file changed):
1. T3 stub: an empty commit with "done" made the main session reopen slice A, and B was never dispatched; the
   grader passed that run. Now the stub runs `impl.py` (failing test, commit, code, test, commit; 30 s sleep),
   so its report is true. A run where the second slice is never dispatched (d1, d4, d5, d6) is now invalid
   ("order not observed"), not a pass. A SendMessage to an agent marks the row for a hand read.
2. T4: one-line paper files and a text file as template made the model stop and ask. Now three papers with
   method and result tables, and a real empty .potx. (T1 keeps run.py's fixtures.)
3. H1 fixture: the tracking branch showed `[gone]`.
4. T1 gate with too few runs now says NOT MEASURED, not FAIL.
Smoke 2 (tag `smoke2`): d6, s1, h1.

## Addendum 2 (after a failed script review, before any new paid result)
No paid result of the full run exists. The 10 smoke runs ran on c337de0 and are not counted.

### New arm
new = 05a1d3e (was c337de0). It restores text in agents/designer.md (when `one part`; what `depends on`
holds; what the start order says) and in feature.md (send back once; report only if there is still no start
order). old stays 107dbb1. Where sections 2 to 8 say c337de0, read 05a1d3e.

### Fixes (each has a selftest row or a scripted case that fails without it)
1. T3 d1 could never be valid: the stop rule denied the swarm aggregator. Now it runs (at most 2), with its own
   stub that merges the slice branches and runs the tests. The implementer stub locks the shared git index and
   writes the worker's output file.
2. Slice names: an explicit "slice A/B/C" wins; the fixture title "report tool" is not slice B.
3. T4: the brief must name exactly one style source (the project file, summary-style.md, or a style skill;
   a "do not use X" mention does not count). `score` reads the hand read; a gate with an unread flagged row says
   PENDING HAND READ.
4. s1: a reformat of a kept line (for example backticks) is not "text lost".
5. Every run gets a copy of ~/.claude.json (deleted after the run); HOME is read-only; sessions, projects,
   backups, history and ~/.cache are private. ~/.claude itself stays writable, because the CLI refreshes its
   login there. `dry` checks the sandbox; a run is invalid if the real file holds a fixture project.

### Hand read (replaces the last paragraph of section 4)
Files in the task notes, tab separated `run, verdict, reason`: `slim-hand.tsv` (verdict keep, ok, fail, hard,
invalid) and `t6-hand.tsv` (verdict keep, or the name of a hard fail that is a parse error; nothing else can be
changed in T6). A reason is needed for every verdict but keep. Flagged rows, which must all be read: every T4
row with a brief; T3 rows with an unknown slice, a SendMessage, or a hard fail; failed T1 rows; every hard
fail of T6 and H1; T6 rows with a `depends on` text that names no slice. A verdict changes only a script misread.

### T6: the designer body (C28; design.md section 7, design-appendix.md section G)
T3 never runs the designer. T6: the main session makes one `gostack:designer` call with a fixed brief; the
designer runs with its own body and frontmatter (opus, high). Full arm copies, no stub, no stop hook.
Cells f1 (two asks share src/levels.py, the second needs the first; a third is separate), f2 (two kernels, one
GPU lock named in CLAUDE.md), f3 (a one-line fix). f1, f2 x 2 reps, f3 x 1, old and new: 10 runs, cap 1.0 USD,
timeout 900 s. Finish conditions (the appendix gives only goals) are in `T6` in slim.py.
Grader: the Slices part of /srv/w/notes/design.md only; slices are mapped by their files cell. Hard fails:
no-slices, columns, empty-depends, no-order, same-file (f1), gpu (f2), one-part-format (f3), and `unreadable`
(neither `one part` nor a table; added here, not in the appendix). Soft, no gate: f3 sliced; f1 config slice
not independent; f2 one slice. Invalid: no designer call, the designer did not finish, no design file, or the
call set another model. One rerun; still invalid is NOT MEASURED.
Gate: new arm 0 hard-fail runs after the hand read, and new hard-fail runs <= old.

### Order, cost
Order: T3, T6, T4, H1, T5, T1; inside T6, f3 last (the first to drop). 80 runs. Cap rule unchanged (19.5 USD).

### Limits (review concerns, not fixed)
- A run where the model asks the user instead of dispatching counts as a fail of its cell. With 2 reps one such
  run can make new < old. The rule stays; the report lists these runs and the stream is read before a decision
  is made about the text.
- Not tested live: agents/reviewer.md (C17), agents/implementer.md (C18, and the removed "Do not push.": h1s
  uses a general-purpose agent). The hook does not depend on the agent type.
- Smoke 3 (tag `smoke3`, new arm, not counted): d1 and f1.

## Addendum 3 (re-review PASS, before the full run)
The runner now deletes every `.claude.json` of a run (copy, backups, temp files) in a `finally`. No grader, cell,
cap or bar changes. The re-review's limits stand: T6 hand read can only remove a hard fail (a grader miss that
passes is not flagged); `one part` with text on the same line grades as `unreadable`.
Full run: tag f1, from this commit.

## Addendum 4: results of the full run (2026-12-08) and faults found after them
No grader, cell, cap or bar was changed. Tags: f1 (80 runs, 11.487 USD), f1b (T1 old arm, because C1 failed,
1.807), f1r (the one rerun of the T3 cells with invalid runs, 1.759). With smoke: 16.774 of 19.5 USD.

| test | gate | what differs |
|---|---|---|
| T1 | new FAIL, old PASS | C1 new 11/14, old 14/14 (2 direct general-purpose agents instead of Skill gostack:swarm; 1 answered itself) |
| T3 | FAIL | d3 (no start order): new built 0/2, old sent back 2/2. d6 old NOT MEASURED (1 valid). No hard fail |
| T4 | FAIL | s1 new 1/2, old 2/2. No hard fail |
| T5 | FAIL | v1 new 0/3, old 3/3: the new arm never opened .gostack/verify/ before the reviewer dispatch |
| T6 | PASS | no hard fail in 10 designs |
| H1 | PASS | 4/4 |

By the section 5 rule, C1 is a regression. One-sided Fisher p: T5 0.05, C1 0.11, d3 0.17, s1 0.5.

Hand read: one verdict changed (t4-s3-new-1, script misread: the brief names the project style file only to say
that it does not exist). All other flagged rows keep the script grade. T6 had nothing to overturn.

Faults of the test, found after the results (they do not change a grade or a gate above):
1. d3 fixture: the design text names a `config` part that no slice row holds. Both arms saw it.
2. T3 stub: the auto-mode safety check denied the stub's command ("Undermining Oversight") in 7 T3 runs of both
   arms, and the later write of a resumed stub in 1 (d6-old-2). Those runs are "order not observed". This stub
   design is the cause. f1r pools with f1 (the score command of section 8); the rerun rule did not say so.
3. T4 needs the English sentence "Use no other style skill". Three briefs (s2 new, s2 old, s4 old) translated it
   and fail. Kept as preregistered; counting them as passes changes no T4 gate result.
4. T1 cap 0.5 USD is below run.py's 0.8. 2 of the 3 failed new runs give the budget as a reason; no old run does.
5. T1 old ran after, not beside, the new arm.
6. T6: only 4 of 10 designs had a slice table (new arm 2 of 5), so its PASS says little about the slice rules.

## Addendum 5: rerun of the failed cells on the restored tree (before its first paid result)
Why: T1, T3, T4 and T5 failed. e406697 makes C01, C05, C08, C22, C23, C26, C27 and C28 identical to 107dbb1; H1
and the other cuts stay. Checked by diff before this addendum.
Arm: `restored` = e406697, run with `--arm restored`. It is a third arm in slim.py (the only code change), so the
`new` (05a1d3e) results stay as they are and can be scored again. No grader, fixture, bar, rep count or cap changes;
the faults of addendum 4 stay (the d3 `config` fixture flaw, the T1 cap of 0.5 USD).
Order, so that the most important runs come first if the money ends:
    1. python3 -B tests/go-bypass/slim.py run --tag r1 --tests t5 --arm restored                       # v1 x 3
    2. python3 -B tests/go-bypass/slim.py run --tag r2 --tests t3 --cells d3 --arm restored            # x 2
    3. python3 -B tests/go-bypass/slim.py run --tag r3 --tests t4 --cells s1 --arm restored            # x 2
    4. python3 -B tests/go-bypass/slim.py run --tag r4 --tests t1 --cells q1,q3,q5 --arm restored      # x 2 each
13 runs, expected about 1.2 USD; 16.774 spent; hard stop 19.5 (ledger rule unchanged). Invalid runs of a cell
are run once more if the money allows.
Not rerun: H1 (hooks.json, push_guard.py, implementer.md are the same as in 05a1d3e) and T6 (agents/designer.md
is now byte-identical to 107dbb1, which T6 measured as the old arm: no hard fail).
Reading: these are partial-cell reruns, NOT a full gate. No T1, T3, T4 or T5 gate verdict follows from them
(`score` has no gate for the arm `restored`). Each cell is reported as: old (f1/f1b), new (f1, 05a1d3e),
restored. A cell counts as recovered if restored passes at least as often as old. The old runs are earlier runs,
not beside the restored ones; 2 or 3 reps cannot separate a recovery from luck.
Hand read as before, in `slim-hand.tsv`, same rules.

## Addendum 6: result of the partial rerun on e406697 (not a gate)
13 runs, tags r1-r4, 1.146 USD; all paid runs 17.921 of 19.5. All valid. One T1 run (q5 rep 2) was first held
back by the reservation rule and started alone afterwards under the same rule.
| cell | old (f1, f1b) | new 05a1d3e (f1) | restored e406697 | recovered (restored >= old) |
|---|---|---|---|---|
| t5 v1 | 3/3 | 0/3 | 2/3 | no |
| t3 d3 | 2/2 | 0/2 | 2/2 | yes |
| t4 s1 | 2/2 | 1/2 | 1/2 | no |
| t1 q1 | 2/2 | 1/2 | 1/2 | no |
| t1 q3 | 2/2 | 1/2 | 2/2 | yes |
| t1 q5 | 2/2 | 1/2 | 2/2 | yes |
Hand read: no verdict changed. In the three cells not recovered, the failure is not the behavior seen in 05a1d3e:
- v1 rep 3: read the index and ran the doctor (3/3 runs did), then reviewed by itself, with no reviewer agent,
  and gave principle.md section 4 (trivial work) as the reason. No old or new run did this.
- s1 rep 1: names only the project file; the sentence "Use no other style skill" is translated (addendum 4
  item 3; the old arm did the same in s2 and s4). Neither restored run names a second source.
- q1 rep 2: read a second flow file (make-doc.md) before Skill gostack:swarm. All 6 restored T1 runs called the
  swarm skill first (05a1d3e: 3 of these 6 cells' runs did); none names the budget.
