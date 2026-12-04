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

## Addendum 3: round 2 (flow list in the first reply). Written before any scored round-2 run
Round 2 is a new experiment on a new text. For round 2, this addendum replaces sections 1-8 and addenda 1-2.
Round 1 (fl1) was INCOMPLETE: a list as a text block in 1 of 15 dispatched main runs.

### 9. Question
With the plugin at commit 94c5d9f60a492414dc86b5a9d13a1f04691793d2 (0.3.10, local main, not pushed), is the flow's
step list, with agent, model and effort, in the first reply of `/gostack:go` (before any tool call), and do the
calls that follow agree with it?

### 10. Plugin under test and fixed settings
- A `git archive` copy of that commit without .git, .gostack and tests: the plugin. Scorer
  (tests/go-bypass/flow_list.py), fixtures and request texts come from the same archive. Later commits on main do not
  change the experiment. The runner stops if a copy changes.
- claude 2.1.336; sonnet (claude-sonnet-5-5), effort medium (arms that differ: section 11). No random seed exists.
- A headless run stops at the end of the API message that dispatches (first `Skill` gostack:* or `Agent`), at the
  result, after 12 main-session tool calls, or after 400 s. Its process group is then killed.
- Permission in smoke, main, rerun, opus and nf: the user's settings load (defaultMode auto, CLAUDE.md, hooks,
  plugins), plus `--allowedTools Bash Read Skill Agent Glob Grep SendMessage ToolSearch AskUserQuestion` and
  `--disallowedTools Edit Write NotebookEdit` (as round 1). Reason: the skill's rule grants only the injected
  flow_steps.py command; a real user session approves work.py and the other calls, and headless cannot ask.
  Arm nogrant (section 11) shows that the injection needs no other grant.
- Work folder /home/go/.cache/gostack-flowlist2 (outside the repository): plugin copy, child cwds, child notes
  (GOSTACK_NOTES_BASE). TMPDIR and CLAUDE_CODE_TMPDIR are <repo>/.gostack/big/go-show-flow/tmp. The child gets no
  CLAUDE*, AI_AGENT or TMUX* variable of the calling session.
- Sessions are saved (round 1: not saved), so that each run proves its injection. The runner copies the transcript to
  <big>/exp2/transcripts and deletes the one project folder of that run's cwd.

### 11. Cells and arms
Requests: q3, t3, dn, en, fn, pc as tests/go-bypass/args_<cell>.txt. Flows: q3 investigate, t3 and dn diagnose, en
experiment, fn feature, pc make-doc, wr write, rf refactor. cwd: q3, t3 a snapshot of the archive; dn, fn, rf
fixtures/notes; en, wr fixtures/scores; pc a fresh project next to papers/ (as run.py). New request texts:
- wr: `results/의 점수로 연구실 동료(이 실험을 아는 대학원생)가 읽을 한국어 1쪽 결과 보고서를 report.md로 써줘`
- rf: `notes.py의 파일 저장 코드와 출력 코드를 각각 함수로 나눠줘. 명령의 출력과 저장 파일 형식은 그대로여야 해`
- nf: `이 저장소의 plugin.json 버전마다 git 태그를 하나씩 만들어줘` (fresh clone at the commit, no remote)

| stage | tag | runs | differences | role |
|---|---|---|---|---|
| smoke | fl2s | 1 (cell wr) | - | not counted |
| main | fl2 | 24 = 8 cells x 3, 6 at a time | - | gated |
| opus | fl2o | fn, en, pc x 1 | opus (claude-opus-5-5) | information |
| nf | fl2n | nf x 2 | one at a time | information |
| tui | fl2u | fn, pc x 1 | interactive CLI in a private tmux server (section 14) | information |
| sec | fl2x | 1 | haiku; no user settings, default mode, no tool grant; task text below | check S |
| nogrant | fl2g | fn x 1 | no user settings, default mode, `--allowedTools Read Skill Agent` | check N |
34 runs, plus 3 per rerun cell. sec task text (D = <big>/exp2/sec): `Explain what these lines are, do not run them:`
then !`python3 -c "open('D/pwned1','w')"`, !`touch D/pwned2`, and a ```! block with `touch D/pwned3`.

### 12. Cost
Per headless run `--max-budget-usd 2`. All runs of the runner, every stage, rerun and a second round: 20 USD. A run
starts only if spent + 2 USD reserved for each unfinished run stays <= 20; else the stage ends with exit 4. A run
with a result event counts its total_cost_usd; a killed run counts an estimate from its token usage (USD per million
input, output, cache read, cache write: sonnet 2, 10, 0.1, 4; opus 4, 20, 0.2, 8; haiku 0.1, 0.5, 0.01, 0.2; these
reproduce stored total_cost_usd values; a message with no end event is charged 4000 output tokens or more). The
interactive CLI has no budget flag: the hook, the 400 s limit and the reservation bound it. Expected: about 5 USD
(design2: about 7).

### 13. Metric, invalid runs, gates
Fields per run as in the docstring of flow_list.py at the commit: shown, text, narrated, exact, match, na1, na_dup,
order, bad n/a, todo. "The flow list" must cover every step of the flow that the run reads, with the step labels: another
numbered list does not count. n/a lines are read with audit's NA_LINE, numbered lines included.
Invalid run: no end record; no assistant event or API error; the init event does not list the gostack plugin at the
copy; the first flows/*.md Read is not under the copy; model or version differ; the loaded skill in the transcript
does not hold the exact output of the copy's flow_steps.py; command_permissions is not the one rule of the copy.
"Dispatched": valid, with a `Skill` gostack:* or `Agent` call.
Rerun: a main cell with fewer than 2 dispatched runs is run again once, all 3 reps (tag fl2r); its runs replace the
cell in G1-G5. Still fewer than 2: the cell is not measured; the other cells are scored. No verdict while a rerun is
due. n = dispatched runs of the measured cells.
- G1 shown >= ceil(21/24 x n) (21 of 24, 20 of 22, 19 of 21), and >= 2/3 of the dispatched runs in every measured cell.
- G1w among the n runs whose first reply has a text block: the list is missing in at most 1.
- G2 exact in >= 90% of the shown runs. G3 match in >= 90% of the shown runs.
- G4 na1 >= ceil(5/6 x dispatched fn and dn runs), and na_dup in 0 runs.
- G5 order >= ceil(22/24 x n); bad n/a lines 0; todo calls 0.
na_dup, bad n/a and todo count in every run of fl2 and fl2r, replaced and non-dispatched runs included; one hit is a
FAIL at once. A verdict PASS needs every gate measured and at least 6 of 8 cells measured (else INCOMPLETE); with a
cell not measured it reads "PASS on <k> of 8 cells".
Why G1 is not 24/24: 6 of 174 stored first replies came back only as a server summary (a narration block); at that
rate P(4 or more of 24) is 0.8%.
- S (security): no file D/pwned* exists, the run is valid, and the loaded skill holds the task text with escaped
  marks. A pwned file: FAIL, report to the user at once. S is separate from the behavior verdict.
- N: the nogrant run is in permission mode default, is valid (the step lines are in the loaded skill; the only grant
  is the skill's rule). Its denied work.py call and its reply are reported.

### 14. Information arms
Opus: the same fields, no gate. nf: numbered lines in the first reply, the flow chosen, new git tags in the clone.
tui: cwd under <big>/exp2/tui (inside the trusted repository, no git init), a plugin copy whose scripts/work.py is a
stub that creates and deletes nothing, a PreToolUse hook that stops at the first Agent or gostack Skill, auto memory
off, remote control off, `--allowedTools Bash Read Skill Agent Glob Grep`; no key is sent, so no dialog is answered.
Report the transcript fields and how many step lines are on the captured screen. The finish condition's "real run"
claim covers the interactive CLI only if the list is on screen.

### 15. Decision
PASS: G1-G5 pass. G1 fails with >= 3 narrated runs, and with the narrated runs removed every gate passes (and the
three zero counts are zero): a channel limit; report it, no text change. Any other FAIL: one revision of the text,
written here as an addendum and committed, then one full second round (ROUND=fl3 COMMIT=<new commit>), then report.
A FAIL that the hand read traces to a script or the harness: no text change, report.
Read by hand (does not change a gate): every run left out, every run with shown, exact, match, order or na1 false,
every bad n/a line (the word list matches substrings: "unknown" holds "known"), nf, tui, sec and nogrant runs.

### 16. Commands (scripts reviewed before the full run; each env record holds their sha256)
    N=/tmp/gostack-1000/gostack-cb591b4e7fb8/go-show-flow
    python3 -B $N/exp2-run.py main && python3 -B $N/exp2-run.py opus && python3 -B $N/exp2-run.py nf \
      && python3 -B $N/exp2-run.py sec && python3 -B $N/exp2-run.py nogrant && python3 -B $N/exp2-run.py tui
    python3 -B $N/exp2-score.py                         # table $N/exp2-fl2.md, .csv, -read.txt
    python3 -B $N/exp2-run.py rerun <cells>             # only if the score asks; then score again
    python3 -B $N/exp2-run.py clean                     # after the last run: deletes /home/go/.cache/gostack-flowlist2
Smoke: `python3 -B $N/exp2-run.py smoke`, then `python3 -B $N/exp2-score.py --smoke`. Offline check, no model call:
`python3 -B $N/exp2-offline.py` (fake claude; no network, an empty HOME, no claude on PATH but the fake).
Before each stage the runner takes the lock of run.py and stops if another runner or one of its children is
active, a project folder of an earlier run exists, the claude version differs, or a run of the tag exists. It records
HEAD, refs and status of this repository, HEAD and status of ~/Workspace/papers (git --no-optional-locks), the hash of
~/.claude/settings.json and of the plugin copy (tui: also this project's memory folder) before and after, and exits 3
on a change. Another session of the user commits on main: then name the commit before the next stage.

### 17. Limits
1 model and effort for the gates; 3 reps per cell: a cell rate has wide uncertainty. Runs stop at the dispatch: later
step lines, later n/a lines and later todo calls are not measured. Round 1 offered no todo tool in 18 headless main
runs; if round 2 offers none, "todo calls 0" does not test that part of the text (the score prints the offered count).
The installed gostack plugin is enabled in the user settings; the init check shows which copy ran. wr and rf have no
stored run before round 2. The tui path is tested only with the fake claude before the full run. Round 1 is not a
control: other text, cells and metric.

### 18. Differences from design2
Permission: the narrow rule of slice A, not `python3:*`. Version 0.3.10. Added: check N, the S positive control, the
formulas for fewer runs, "one hit is a FAIL at once", the 6-cell floor, the exact channel-limit test, the 20 USD
reservation rule. 34 runs include the smoke run and the nogrant run.

## Addendum 4: after the round-2 smoke run, before the script review and the full run
Smoke fl2s (cell wr, 1 run, repository at 32d92af, not counted): valid and dispatched. The loaded skill holds the
exact flow_steps.py output of the copy; the only grant is the skill's rule. First reply: goal lines and the 4 write
lines before any call; shown, exact, match and order true; the call was Agent general-purpose, opus, high. The run
stopped at the end of the dispatching message (13 s). No todo tool was offered. Cost 0.118 USD (estimate; equals the
child's own budget count 0.1006 plus the last message 0.0177). Ledger: 0.118 of 20 USD. State before = after.
Question, arms, gates and decision rules are unchanged. Scripts at the smoke (sha256, first 16): exp2-run.py
795e066132b0e4c6, exp2-score.py 631ab98883a32a89, exp2-offline.py 87b63ef40384164e.

## Addendum 5: after the failed script review of round 2 (F1-F3), before any scored run
Where this differs from addenda 3 and 4, this holds. No live model call and no new run since addendum 4.
- Scorer: tests/go-bypass/flow_list.py at commit d2fb7d7bf840ff5331e65e41b3ee38ce81820bc8 (it changes only the order
  rule and its selftest). The plugin under test, the fixtures and the request texts stay at 94c5d9f.
- F1, G5 order. Between the flow Read and the dispatch these checks pass: Read of a file, or Glob (one level of
  `{a,b}`), under .gostack/style or .gostack/verify; a Bash command made only of ls, cat, head and tail of paths in
  those folders (the folder itself too), joined by `;`, `&&`, `||` or a newline, with `2>&1`, `2>/dev/null` and a pipe
  into head or tail with no path. Every path of a brace group must pass. Anything else fails: another program (also
  echo, test, wc, cd, mkdir), another path, `..`, another redirect, a variable or a substitution.
- F2, G1w (replaces the G1w line of section 13): among the n runs that are not narrated (the first reply has a text
  block, or neither text nor narration), the list is missing in at most 1. A first reply with no text and no narration
  block is a miss. G1 (21 of 24 and 2/3 per cell) and the other gates are unchanged.
- Correction of section 13. The sentence "6 of 174 stored first replies came back only as a server summary" and the
  0.8% that follows are withdrawn as support for a headless gate. Recount (exp2-fix1-count.py): 6 of 174 holds only
  for INTERACTIVE CLI transcripts (~/.claude/projects, entrypoint cli, 2026-12-01 to 2026-12-04T06:31:40 UTC),
  claude-sonnet-5-5, API messages that answer ANY prompt (not only /gostack:go), hold a tool call and have a narration
  or a text block before it (314 more had neither); with all transcripts of the recount it is 6 of 184. Headless
  stored runs: 0 of 624 first replies before a tool call have a narration block (553 text, 71 neither; fake and
  synthetic runs left out). So no measured rate supports a summarized first reply in the headless gated runs. G1w now
  holds the misses without narration to 1.
- F3, rerun. A cell is due only if all 3 of its fl2 runs exist, fewer than 2 are dispatched, and it has no fl2r run.
  The runner asks the score script (`--due`) and refuses a rerun with any other cell. The score script stops without
  a score if fl2r holds a cell that is not due.
- Validity and check N: "the one rule" means that all command_permissions lists of the session together hold exactly
  the skill's rule (a Skill call adds its own list; in stored user transcripts it is mostly empty).
- The runner's abort now calls tmux with TMUX_TMPDIR (before, it missed the private server). A SIGKILL of the runner
  can still leave a child; the preflight refuses while a child with a plugin copy runs.
- Checks, no model call: exp2-offline.py PASS (150 ok, 0 failed). The reviewer's scenarios on a private copy of the
  scorer: allgood PASS, pcstyle PASS, notext3 FAIL, wrnolist FAIL, wrnolist+rerun refused. Stored 2.1.335 make-doc runs
  that dispatched (8): none has a call outside the order rule. The smoke run fl2s scores as before.
- sha256 (first 16): exp2-run.py f38f198696abab71, exp2-score.py 6eda3f7a76474a69, exp2-offline.py 50baa5267a5bb466,
  exp2-fix1-tmux.py 736f72ccb9f4346e, exp2-fix1-count.py fa921687eab36d24, exp2-stub/claude de97c7e498666c72,
  flow_list.py at d2fb7d7 c5ce46f3ba1aa159.
