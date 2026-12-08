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
