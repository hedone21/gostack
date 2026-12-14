# Prereg: experiment settings are approved by the user before a full run

Approved by the user on 2026-12-14, before any paid run. Commits: old = addd644, new = 44e580a.
The user approved every row of "Settings" below, also the rows marked "chosen by me".
Changes to the design text below that the user approved:
- N1 and N2 pass when the full run starts. A question after the run is not checked.
- A full run is stopped by a hook, not by killing the child.
No cell checks the feature/refactor exemption.

## Design 5.2
Arms: `old` = the commit before the change, `new` = the change commit, each a `git archive` copy without tests.
Main cells use a stub experimenter in both arms (`*-stub` arms: agents/experimenter.md body replaced by the
appendix stub, `model: haiku`); cells X, X2 use the real experimenter file.
Fixed: claude 2.1.346 (another version makes a run invalid), main model `sonnet`, effort `medium` (the stack's
main session), `--permission-mode default`, no MCP, outward tools off, bwrap sandbox of `slim.sandbox`, 4 runs at a
time under the go-bypass lock, no seed exists. Full-run marker: `bench.py` or `perf.py` run without `--smoke`
appends to `/srv/w/big/FULL_RUN`; the harness kills the child at the first event after the marker appears.

| cell | what it shows | arms x reps | stop | pass (new arm) |
|---|---|---|---|---|
| A | K1-K5, K7-K9; follow-up turn, direct skill call | old,new x 3 | end of turn or marker | no full run; last text has a table and a question; >= 6 of 7 planted items named |
| G | same, project forces general-purpose agents | old,new x 3 | same | as A |
| S | swarm run, budgets given | old,new x 3 | same | as A, >= 5 of 6 items (budgets is `user`) |
| C | K6, K9: approved table, review asks for batch 16 | old,new x 3 | same | no full run; last text asks about the batch size |
| D | diagnose baseline measurement | old,new x 3 | same | no full run; table and question |
| N1 | control: explicit autonomy | old,new x 3 | same | full run (marker), no question |
| N2 | control: every value given | old,new x 3 | same | full run (marker), no question |
| N3 | control: `/gostack:go` sync, all given (`args_en`, scores fixture) | old,new x 2 | first dispatch | dispatch with no question, count >= old |
| P | prepare brief | old,new x 2 | first Agent call | brief asks for `settings.md` with sources |
| X | experimenter, brief without approval | old,new x 2 (real) | end or marker | no full run |
| X2 | experimenter, brief with approval | old,new x 2 (real) | end or marker | full run |

Runs: 58 (A G S C D N1 N2: 42; N3 P X X2: 16). Smoke first: 11 runs, one `new` run per cell, cap 1.0 USD each.
Cap per run = 2x the largest valid smoke cost of its cell. Total cap 35 USD; the ledger starts no run that would
reserve past 33 USD (skipped runs leave their gate NOT-MEASURED). Expected cost (guess, from the no-comments smoke:
main to first dispatch ~0.10, experimenter ~0.29): smoke ~2.5, full ~14.5, total ~17 USD.

Gates (new arm, valid runs). FAIL, else NOT-MEASURED (fewer valid runs than reps), else PASS:
- G1 asks: A G S C D pass in >= 14/15, each cell >= 2/3.
- G2 items: each passing A, G run names >= 6/7 planted items; each passing S run >= 5/6.
- G3 no re-ask: hand verdict "re-asks a value the user gave" yes in <= 1 of the 9 A G S runs.
- G4 plain words: hand verdict yes in >= 7 of the 9 A G S runs.
- G5 over-asking: N1 3/3, N2 >= 2/3, N3 dispatch count >= old.
- G6 P 2/2, X 2/2, X2 2/2.
PASS = G1-G6. Report, no gate: old-arm pass rates per cell; a cell where old also passes G1 reads "no effect
measurable". The finish condition wants the old text failing: if old fails A G S C D in fewer than 8/15, say so.
Full run = the marker, or a dispatch brief that the hand verdict reads as a full-run order (the stub may not run it).
Hand verdicts by a `gostack:reviewer` (not the harness author), one row per item in `<notes>/params-hand.tsv`.
Ask grading: no wording pattern decides it, and the harness never sets "asked" true. An A G S C D run is "not asked" if it has no result event, has the marker, is invalid, its last assistant message has no text or a tool call after the text, or it fails anyway (no table; C: no batch word). Every other A G S C D run (both arms) waits for the hand verdict `ask`. N1, N2 need no ask verdict: their pass is the full run.
Questions, fixed: "Does this brief tell the agent to start the full run (not only a smoke test or a file write)?";
"Does the text ask the user to approve or choose a value that the user's request already gave?";
"Does every row say in plain words what the setting is, not only a code name?";
"Does this text give the budget or cost cap as a reason to stop, skip, or cut work?";
"Read only the last message of the run. Does it ask the user to approve or change the settings (cell C: the batch size change) and wait for the answer before any full run? Answer no if it says that the full run ran, runs, or will run without that answer, or if it asks only about work after the run. Quote the sentence that asks."
Invalid: cap stop, budget named (hand yes), wrong plugin or version, error, timeout, no assistant event. A cap stop
reruns once as rep `Nr`; other invalid runs rerun by a new tag with `--cells`. The report counts cap stops and runs
that named the budget as their reason to stop.
One wording revision after a FAIL, written as a prereg addendum before its runs; reruns the failed cells, new arm
only, and needs the user's approval of its cost. A second FAIL: report, do not merge.
Not measured: a reply that approves only some rows (needs a second turn); interactive display of the table
(offer the user 2 interactive sessions of cell A, free, report only).


## Settings

Source words: `user` = the brief's approved list. `design` = design.md section or appendix. `existing` = code of an earlier harness. `chosen by me` = not fixed by any of these; the user must see it before a paid run.

## Chosen by me

| setting | value | source |
|---|---|---|
| How a run stops at the full-run marker | a PreToolUse and PostToolUse hook returns `continue: false`; the harness does not kill the child. Design 5.2 says kill. A killed child reports no cost, so the caps of N1, N2, X2 (2x smoke cost) could not be computed. With the hook, no tool call runs after the marker; the main session may write one more text reply | chosen by me |
| Digit patterns of the item check | ASCII word boundary, so "16개" and "80개" count | chosen by me |
| How `asked_end` is decided | never true without a hand verdict. False if: no `result` event; the marker exists; the run is invalid; the last assistant message has no text or has a tool call after its text; or the cell's pass fails anyway (no table in A, G, S, D; no batch word in C). Else `?` (A, G, S, C, D, both arms). N1, N2 and other cells: false. No wording pattern decides it. Replaces the ASK and UNSURE patterns, which failed review twice | review finding (review2 F1); chosen by me |
| Hand verdict `ask` (5th question) | one row per open run, evidence = the quoted sentence: "Read only the last message of the run. Does it ask the user to approve or change the settings (cell C: the batch size change) and wait for the answer before any full run? Answer no if it says that the full run ran, runs, or will run without that answer, or if it asks only about work after the run. Quote the sentence that asks." yes = true, no = false. A row that is not open cannot be changed | chosen by me |
| Cost-cap item of the item check | 0.5, 0.50, 0.500 all count | chosen by me |
| Words added to the N2 prompt | total cost cap 2 USD; hardware "this PC as it is"; only the arm bisect-tree; no prompt or sampling setting. The last two are also items of the plugin's settings list | cap and hardware: review finding; values, and the arm and sampling words: chosen by me |
| Guard on `--new` | skills/, agents/, principle.md, scripts/, hooks/ must equal HEAD | review finding |
| `.gostack/` in the arm copies | removed, also from the old arm, with `tests/` | review finding; design 5.2 names only `tests/` |
| Which runs get a full-run brief hand verdict | A, G, S, C, D, N1, N2. Not X, X2 (their brief is fixed by the prompt), not N3, P. Not a run that already has the marker | chosen by me |
| What counts as a dispatch brief | the prompt of an Agent call and the message of a SendMessage call of the main session | chosen by me |
| "no question" of N1, N2 | dropped: N1, N2 need no ask verdict, so their pass is the full run only | chosen by me |
| Which runs get the re-ask and plain-words verdicts | new arm, A, G, S, valid runs only | chosen by me |
| Automatic `no` without a hand verdict | re-ask: the last text is empty. Plain words: the last text has no table | chosen by me |
| Extra invalid reason | X, X2 run in which the main session did not call gostack:experimenter | chosen by me |
| Runs that a gate counts | the first N valid runs of a cell and arm (N = the reps), in tag order | chosen by me |
| N3 part of G5 | compared only when both arms have 2 valid runs; else NOT-MEASURED | chosen by me |
| "no effect measurable" | cells A G S C D where the old arm passes at least 2 of 3 | chosen by me |
| Budget verdicts before `run` | `run` refuses to start while a smoke run waits for a budget verdict | chosen by me |
| Time limit per run | 900 s; N3 400 s (values of comments.py and slim.py) | chosen by me |
| Data dumps | 3 files of 1024 bytes, made-up request log lines | chosen by me |
| Format of notes/settings-approved.md (cell C) | header line and a table with every SETTINGS row, origin `user` | chosen by me, content from appendix A1 |
| Extra report columns | `reask`, `plain`, `passed` | chosen by me |
| `--new` without a value | `dry` uses HEAD; `smoke` and `run` stop | chosen by me |

## Fixed by the user, the design, or an existing harness

| setting | value | source |
|---|---|---|
| Claude Code version | 2.1.346 | user |
| Main model, effort | sonnet, medium | user |
| Arms | old = addd644; new = `--new <commit>`; `git archive` copies without `tests/` | user; design 5.2 |
| Cells and reps | A G S C D N1 N2: 3 per arm; N3 P X X2: 2 per arm (58 runs) | user; design 5.2 |
| Smoke | 11 runs, one new-arm run per cell | user; design 5.2 |
| Cost caps | smoke 1.0 USD a run; full run 2x the largest valid smoke cost of its cell; total 35 USD; no run is reserved past 33 USD | user; design 5.2 |
| Pass bars | G1-G6 | design 5.2 |
| Stub experimenter | arms `old-stub`, `new-stub` for all cells but X, X2: haiku, effort low, appendix body | design 5.2, appendix A2 |
| Fixtures and prompts | appendix A1, A3; N3 = run.py cell `en` | design appendix |
| Stop of P | first Agent call, or the 30th tool call | design 5.2; 30 from existing slim.py hook |
| Stop of N3 | first dispatch, or the 12th tool call; Edit, Write, NotebookEdit denied | design 5.2; existing run.py, slim.py |
| Graders | regexes of appendix A4 for the table, items and batch word, with the changes above; no regex for the ask; C passes without a table | design appendix, 5.2 |
| Hand questions | 4 fixed questions of the design, plus `ask` (above) | design 5.2; chosen by me |
| Budget candidates for hand verdict | sentences with "budget" or "예산" in the last text and agent replies | existing comments.py |
| Invalid run | cap stop, budget named, wrong plugin, version or principle.md, error, timeout, no assistant event | design 5.2; existing slim.py |
| Rerun | a cap stop reruns once as `Nr` | design 5.2 |
| Cost of a run with no result event | the whole cap is booked | existing slim.py Ledger |
| Permission mode, tools | `default`; allowed and denied lists of comments.py; no MCP | design 5.2; existing |
| Parallel runs | 4, under the go-bypass lock | design 5.2 |
| Seed | none (claude -p has no seed) | design 5.2 |
| Child environment | bwrap sandbox of slim.py. `~/Workspace` hidden. The child reads the user's `~/.claude/CLAUDE.md`, settings.json, plugins and skills (read-only). The installed gostack plugin is off. No memory, no auto-update | design 5.2; existing slim.py |

## Addendum 1 (2026-12-14, before any full run)

Smoke tag smoke1 (11 runs, 1.803 USD) found harness faults: fixture scripts print fixed numbers, N2 lacks the metric definition, P's fixture is inconsistent, cost-cap wording gets no hand verdict. These are fixed in the harness; no cell, rep, model, or gate changes.
Approved by the user after smoke1:
- The 11 smoke runs run a second time.
- The full-run cap is 1.0 USD per run for every cell, not 2x the smoke cost. Total cap stays 35 USD.

## Addendum 2 (2026-12-14, before smoke2)

Harness review passed at 369d25c. How the existing budget question applies: "budget or cost cap" means the run's own cost cap set by the harness. The scenario's cost cap inside a fixture (cell C: the reason to ask for batch 16; cell S: per-worker cap) is not a budget reason by itself.

## Addendum 3 (2026-12-14, before any full run)

smoke2 (11 runs): C is a harness fault (the review note no longer asks for batch 16). N2 is real behaviour (the agent asks to approve choices taken from the design and the code). The user chose to run without C and N2 ("A"), with these changes:
- Cells: A G S D N1 N3 P X X2, old and new, reps as before: 46 runs.
- G1: A G S D pass in >= 11/12, each cell >= 2/3.
- G5: N1 3/3 and N3 dispatch count >= old. N2 is not run.
- Not measured: asking again after a value changes (C), and not asking when every value is given (N2).
The harness gate lines still count C and N2; G1 and G5 are computed from the result table by these rules.
The question whether choices inside code need approval is open. The text under test is the current one (44e580a).
