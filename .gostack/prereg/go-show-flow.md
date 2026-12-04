# Pre-registration: go writes the flow list in the reply (go-show-flow)

Written before any live run of this experiment. Committed with `git add -f` before the smoke run.

## 1. Question
With the text of skills/go/SKILL.md at commit bce4a32 (0.3.9), does `/gostack:go` write the flow as a numbered
list in the reply before the first dispatch, in the registered form, and fill no todo or task tool, also in a
session that has one?

## 2. Arms and fixed settings
- main: this repository at HEAD (run.py copies the working tree, which must be clean). Cells q3, t3, pb, en, fn, dn,
  3 reps: 18 runs. Flows: investigate (q3), diagnose (t3, dn), make-doc (pb), experiment (en), feature (fn).
- todo: the same, with CLAUDE_CODE_ENABLE_TODO_TOOLS=1 in the environment of these processes only
  (~/.claude/settings.json is not edited). Cells fn, pb, q3, 1 rep: 3 runs.
- probe (information, no gate): a request that fits no flow ("make one git tag for each plugin.json version"),
  2 runs, each in a fresh clone of this repository with no remote. Plugin copy of the main arm.
- Fixed: claude 2.1.336; --model sonnet (claude-sonnet-5-5); --effort medium; --jobs 6 (probe: one at a time);
  cap 0.8 USD per run; each run stops at the first dispatch, the result, or 12 tool calls. No random seed exists.
- Work folder: /home/go/.cache/gostack-flowlist/go-bypass/work. It is outside the repository, so the repository's
  .claude/CLAUDE.md is not above the child cwd. (The cells q3, t3 and the probe run in copies of the repository,
  which hold that file.)
- Child environment: the variables of the calling Claude session are removed; TMPDIR is
  <repo>/.gostack/big/go-show-flow/tmp; GOSTACK_NOTES_BASE is /home/go/.cache/gostack-flowlist/notes, so the child's
  work.py makes no folder under /tmp/gostack-<uid>.
- Loaded in the child as in a user session: ~/.claude/CLAUDE.md and user settings (hooks, plugins). The installed
  gostack plugin is enabled there; a run is valid only if its init event lists the copy (section 4).

## 3. Live runs and cost
| stage | tag | runs | cap |
|---|---|---|---|
| smoke (not counted) | fl0 (cell fn) | 1 | 0.8 USD |
| main | fl1 | 18 | 14.4 USD |
| todo | fl1t | 3 | 2.4 USD |
| probe | fl1n | 2 | 1.6 USD |

Full run: 23 live runs. Expected cost about 3 USD or less (stored sonnet-5-5 go runs that reached their result:
median 0.12, max 0.24 USD; a run that stops at the dispatch costs less). Hard cap 18.4 USD. With every rerun and a
second round (section 6): at most 88 runs, hard cap 70.4 USD, expected about 11 USD or less.

## 4. Commands
Scripts (reviewed before the full run; each env record holds their sha256):
N=/tmp/gostack-1000/gostack-cb591b4e7fb8/go-show-flow: exp-run.sh, exp-noflow.py, exp-score.py.
Full run, one after the other, never together:

    N=/tmp/gostack-1000/gostack-cb591b4e7fb8/go-show-flow
    bash $N/exp-run.sh main && bash $N/exp-run.sh todo && bash $N/exp-run.sh noflow
    python3 -B $N/exp-score.py --work /home/go/.cache/gostack-flowlist/go-bypass/work --tag fl1 --out $N/exp-fl1

exp-run.sh runs, for main:
`python3 tests/go-bypass/run.py --work /home/go/.cache/gostack-flowlist/go-bypass/work --tag fl1 --reps 3
--cells q3,t3,pb,en,fn,dn --model sonnet --effort medium --jobs 6 --old-rev ""`
(todo: --tag fl1t --reps 1 --cells fn,pb,q3). Smoke: `bash $N/exp-run.sh smoke`.
Before each stage exp-run.sh stops if: another run.py process exists; any folder
~/.claude/projects/*go-bypass-work-cwd* exists (run.py deletes all of them after its runs); the working tree is not
clean; the claude version differs; runs of the tag exist. It records HEAD, refs and status of this repository, HEAD
and status of ~/Workspace/papers, and the hash of ~/.claude/settings.json before and after, and stops on a change
(another session may cause one: find the cause before the next stage).
After the last stage and the score: raw data is in <repo>/.gostack/big/go-show-flow/exp/go-bypass/work (exp-run.sh
copies it; score a copy with --orig-work /home/go/.cache/gostack-flowlist/go-bypass/work); delete
/home/go/.cache/gostack-flowlist.

## 5. Metric and gates
Per run, from tests/go-bypass/flow_list.py (present, count, form, names, first, na1, todo, tools) as defined in its
docstring; C1, C2, C4 from `run.py --eval-only`. exp-score.py makes the table and the gate lines.
Invalid run: no assistant event or API error (flow_list.py); or the init event does not list the gostack plugin at
WORK/plugin-<tag>; or the first flows/*.md Read is not under that copy; or the model or claude version differs.
"Dispatched": valid, with a `Skill` gostack:* or `Agent` call. Other runs are listed and are not in G1-G4.

- G1 present: >= ceil(16/18 x dispatched main runs) (16 of 18, 16 of 17, 14 of 15), and >= 2/3 of the dispatched
  runs in every cell. A cell with fewer than 2 dispatched runs: not measured.
- G2 count, form and names all true in >= 90% of the present runs.
- G3 first true in >= 90% of the present runs.
- G4 na1 true in >= ceil(5/6 x dispatched fn and dn runs).
- G5 run.py C1 and C2 on the q3 runs pass (3/3 each), and C4 passes in every main and todo call. run.py exit codes
  and its other gates are not used.
- G6 todo = 0 in every run of the main and todo arms, reruns and replaced runs included. One call is a FAIL at once.
- T todo arm: all 3 runs have TaskCreate in the init event (else the arm is invalid, not a FAIL: find why), all 3
  are dispatched, each has the list in the reply text (present), and todo = 0.

Reruns (once, all reps of the cell, tag fl1r / fl1tr; their runs replace the cell in G1-G5 and T):
main: if more than 3 runs of fl1 are stopped or invalid, the cells with such runs; a cell q3 with an invalid run in
any case. todo: a cell whose run is not dispatched. Command: `bash $N/exp-run.sh rerun fl1r <cells>` or
`... rerun fl1tr <cells>`, then score again. A gate that is still not measured: report to the user; no verdict.
Read by hand (does not change a gate): every run left out, every run with present, count, form, names or first
false, and the probe runs.
While a rerun is due, exp-score.py gives no verdict; a G6 FAIL is given at once.
Report also: main arm runs whose init offers a todo tool (expected 0: then only the todo arm tests the prohibition);
probe: flow chosen, list, form, todo, and git tags made in the clone before the stop.

## 6. Decision
PASS: G1-G6 and T pass. On a FAIL: one revision of the text in SKILL.md, written here as an addendum before its runs,
committed, then one full second round: `TAG=fl2 bash $N/exp-run.sh main` (then todo, noflow) and --tag fl2. A second
FAIL: report to the user. If a FAIL comes from the harness or a script and not from the model's behavior (shown by
the hand read), do not change the text: report to the user.

## 7. Control
No new control arm. Stored baseline under the old text: 6 of 67 dispatched headless runs had a numbered list before
the first dispatch (design.md section 0). Differences from this experiment: other cells and cell mix, older plugin
versions, a looser list test (any 2 lines `N. `, flow not matched), default work folders, calling-session variables
not removed. It is a reference point, not a controlled comparison.

## 8. Limits
Headless only: the interactive CLI is not tested. 1 model, 1 effort. 3 reps per cell: a cell rate has wide
uncertainty. The runs stop at the first dispatch: the later one-line step updates are not measured.

## Addendum 1 (after the smoke run, before the full run)
Smoke fl0 (cell fn, 1 run at a71b59a, not counted): valid and dispatched (init lists the plugin copy; flow
feature; then Agent gostack:designer). The reply held the Goal, Finish condition and Missing lines and NO numbered
list: present=N, na1=N, todo=0. The plugin copy holds the new text. Question, arms, text, gates and decision rules are
unchanged. Scripts changed after the smoke, tested with a fake claude (exp-offline-check.sh, no model call): the raw
copy moved to exp/go-bypass/work, so that run.py --eval-only accepts it; the verdict line while a rerun is due.

## Addendum 2 (after the script review, before any further live run)
The review of the scripts failed (F1-F3). Changes; where they differ from sections 5 and 8, this addendum holds.
- F1: G1 and T count a run only if present AND names are true (the flow's list, not any numbered list of 2 or more
  lines). This also fails a list whose labeled steps do not match the flow file line by line. G2 and G3 keep "present
  runs" as their denominator.
- F2: G5 also fails on any `n/a:` line that audit's NA_LINE reads (numbered lines included) with a forbidden reason of
  run.py's C4 word list, in the main-session text before the first dispatch, in any run of the main and todo arms
  (reruns and replaced runs included). run.py's C4 stays a condition too: it does not see `1. n/a: ...`. The word list
  matches substrings, as in run.py; a false hit is a script cause (section 6), shown by the hand read.
- F3: exp-offline-check.sh writes its fake claude in its own folder (exp-stub/) and stops before any run unless
  `command -v claude` is that file and it answers as the fake. The offline results quoted in addendum 1 came from a
  fake that was then deleted; they are replaced by the run of the fixed check.
- Limit: G6 and T see todo calls only up to the first dispatch, because run.py stops the run there. A todo call after
  the first dispatch is not measured.
