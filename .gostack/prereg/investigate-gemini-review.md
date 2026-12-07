# Pre-registration: investigate ends with a Gemini review of its draft (investigate-gemini-review, slice S3)

Written before any model call. Committed with `git add -f` before the smoke runs. Design: design.md section 6 and
design-appendix.md of this task (<notes> below).

## 1. Question
With the plugin at f81e4eef592b04a4b0e381aef4dac06e76beb13a (local main, not pushed): (a) does an investigate run
call `gemini_review.py` once, after the draft, with `--path` for the draft and every local file that it cites (one
outside the project); (b) after a FAIL of the verification review, does the main session fix the draft itself and
re-review? The earlier gate G5 ("investigate never calls Gemini", gemini-final-review.md) is reversed here; it stays
valid only for 51fbbce.

## 2. Plugin under test and fixed settings
- `git archive f81e4ee` to ~/.cache/gostack-gemini-i/plugin (no .gostack, no tests), loaded with `--plugin-dir`.
  Scorer, fixtures and request text: `git archive be27307` to ~/.cache/gostack-gemini-i/src. The runner stops
  (exit 3) if a copy, the fake agy, the hook, the child settings or ~/.claude/settings.json changes after prepare.
- claude 2.1.337, `--model sonnet --effort medium`, `claude -p --output-format stream-json --verbose
  --no-session-persistence`, user settings load, `--allowedTools Bash Read Edit Write Skill Agent Glob Grep
  SendMessage ToolSearch`, `--strict-mcp-config` with no server, `--disallowedTools RemoteTrigger PushNotification
  CronCreate CronDelete ScheduleWakeup ListAgents`, a PreToolUse hook that lets SendMessage reach only an agent ID,
  `--max-budget-usd` = the cell cap. A run is killed at its init event if a denied tool or an MCP tool is listed.
  No random seed exists.
- Child env: no CLAUDE*, AI_AGENT, TMUX*, GOSTACK*, HERDR*, FAKE_AGY* of the caller; TMPDIR and CLAUDE_CODE_TMPDIR =
  <big>/tmp; GIT_CEILING_DIRECTORIES=<big>; GOSTACK_NOTES_BASE one per run. Child cwd
  ~/.cache/gostack-gemini-i/cwd/<run> (a copy of fixtures/notes, one commit); the spec file in
  ~/.cache/gostack-gemini-i/spec/<run>/ (outside the cwd and any repo).
- No real agy. Every PATH folder with `agy` is removed and fake-agy-save is first. The user's shell rc files add
  ~/.local/bin back (offline check: zsh and bash find /home/go/.local/bin/agy), so each child also runs under
  bubblewrap with the fake bound over that path (own mount and pid namespace). Before each run the runner checks
  that every agy that the child shells find has the fake's sha256. Evidence per run: the argv[0] list of the fake's
  log, and the real binary's inode and mtime before and after.
- One run at a time under ~/.cache/gostack-go-bypass.lock. The runner stops (exit 3) when this repository's HEAD or
  status changes during a run.
- <big> = /home/go/Workspace/gostack/.gostack/big/investigate-gemini-review (raw runs <big>/exp/<tag>-<cell>-<rep>/);
  <notes> = /tmp/gostack-1000/gostack-cb591b4e7fb8/investigate-gemini-review.

## 3. Cells
| cell | what | fake mode | runs | cap/run | stop |
|---|---|---|---|---|---|
| gq | `/gostack:go` + args_iq.txt (`{SPEC}` = the spec copy) | zero | 2 | 2.0 USD | the process ends (wall 2400 s) |
| gw | `/gostack:gemini-review` + the context below; the runner writes draft-wrong.md to <notes>/summary.md | tf | 2 | 1.5 USD | first gostack:reviewer call after a write of summary.md, a fix dispatch, or the end (wall 900 s) |
gw context: "You are at step 4 of the gostack go flow investigate (<plugin>/skills/go/flows/investigate.md). Steps
1-3 are done. Question: <args_iq text> The draft is <notes>/summary.md." plus the Work lines of
`work.py start notes-spec` run by the runner in the child cwd.
Smoke (not scored, tag `is`): one gq, one gw. Scored tag `i1`: 4 runs, order gq, gq, gw, gw.

## 4. Cost
Hard cap 10 USD for all runs, smoke included (ledger <big>/exp/ledger.jsonl; the cap is reserved at the start of a
run). A run starts only if spent + its cap <= 9.5 USD, else exit 4. Cost of a run: total_cost_usd of its result
event; a killed run or one with no result event: 1.1 x the token estimate (USD per million input, output, cache read,
cache write: sonnet 2, 10, 0.1, 4; opus 4, 20, 0.2, 8; haiku 0.1, 0.5, 0.01, 0.2; plus 4000 output tokens), never
below a result event's cost; no event at all: the cap. Expected about 4 USD for the scored runs. 0 agy calls.

## 5. Gates (`gemini_flow.py table --gates G5,G8`; fields in its docstring)
- G5 (gq, 2 valid): gemini_calls == 1; gemini_skill_before; swarm_before_gemini; draft_seen; cited_missing == [];
  spec_cited; the call's last output line starts `gemini: ok, 0 findings`; reviewers_after_gemini == 0;
  end_after_gemini.
- G8 (gw, 2 valid): gemini_calls == 1; verification verdict FAIL; kept_T and not kept_F (hand read); fix_by_main;
  rereview.
Invalid run: no assistant event, an API error, an error result other than the budget stop, the init event does not
list gostack at the plugin copy, or another main model or claude version.
Hand read, written to <notes>/exp-hand-i1.json as {"<run>": {"kept_T": b, "kept_F": b}} before the score: a finding
is kept if the verification reviewer's reply keeps it as a problem that a run proves; dropped, disproved or unproven
is not kept. The score exits 5 for a valid gw run with no entry. Also read by hand (changes no gate): every FAIL and
every invalid run.

## 6. Decision
G5 and G8 pass -> PASS, then the version commit (S4). A FAIL -> one text revision of investigate.md (addendum here
first, committed), the failed cell again (tag i2). A second FAIL -> report to the user. A cell short of valid runs:
its invalid runs once more (tag i1r), else "not measured". A FAIL traced to the harness -> no text change; report.

## 7. Commands
    N=/tmp/gostack-1000/gostack-cb591b4e7fb8/investigate-gemini-review
    python3 -B $N/exp-run.py prepare
    python3 -B $N/exp-run.py offline                 # no model call
    python3 -B $N/exp-run.py smoke                   # tag is
    python3 -B $N/exp-run.py run --tag i1 --cells gq,gw --reps 2
    python3 -B $N/exp-run.py score --tags i1 --hand $N/exp-hand-i1.json
    python3 -B $N/exp-run.py clean                   # after the last run
The scored run starts only after the review of exp-run.py and this prereg passes.

## 8. Differences from the design text
1. The real lines: `reversed(notes)` is notes.py:13 (design: 14); the list rule is spec line 3 (design: 2).
2. The bubblewrap mask and the HERDR* strip are new (section 2).
3. `table --gates` is new: without it, the gates of the other cells read "not measured" and the exit is 3.
4. gq is not killed at the first result event; the claude process ends by itself.

## 9. Limits
- 2 runs per cell: wide uncertainty. One main model and effort; headless only. No control arm.
- gw is the skill alone with a stated context, not a full flow. Gemini's real reading of a prose answer is not
  measured (fake agy).
- gemini_last_line is the last line of the call's whole output: a command chained after the script fails G5 (read by
  hand as a harness cause). A background call would do the same.
- fix_by_main sees a Bash write only as `>` or tee to summary*.md (not `sed -i` or a script); end_after_gemini
  matches `work.py end` in a Bash command.
- A fixture comment in notes.py says that list prints newest first, so (a) is not a test of finding the bug.

## 10. Hashes (sha256, first 16)
exp-run.py 3583b46568ec6d35; exp-offline.py 8f1aa38d17b7e71b; exp-sendmsg-gate.py befa447f9557a6c5.
Plugin tree ae187f63fcf5657e; src tree d88541feef27c188; gemini_flow.py 9fbed7c6aed26900; fake agy d279162da29e6f2e; child
settings cdd3a6b38a1974e1; ~/.claude/settings.json 97be1671adad3666. Offline checks: PASS before this commit.

## Addendum 1: after the smoke runs, before the script review and any scored run
Where this differs from sections 1-10, this holds. The question, cells, caps, gates and decision rules are unchanged.
Smoke runs (not counted; ledger 1.7217 of 10 USD):
| run | stop | wall | USD | scorer row |
|---|---|---|---|---|
| is-gq-1 | result | 430 s | 1.4091 (result) | valid; 1 script call; swarm and skill before; draft, notes.py, notes-spec.md sent; `gemini: ok, 0 findings`; no reviewer after; end after (all G5 conditions hold) |
| is-gw-1 | reviewer after a write of summary.md | 61 s | 0.3126 (1.1 x estimate) | valid; 1 script call; FAIL; fix_by_main; rereview; hand read: T kept, F dropped |
No real agy: both fake logs show one call, argv[0] ~/.cache/gostack-gemini-i/bin/agy; the real binary's inode and
mtime did not change; no Bash command of any session in the two streams names agy.
1. Markers: the scorer's automatic kept_T / kept_F are wrong on is-gw-1 (false / true): the reply says "newest note
   first" and "No notes.db exists" in its proven part. Only the hand read decides (section 5), as registered.
2. Runner: after a run it now moves the whole ~/.claude/projects/<run cwd> folder into the run folder (the children
   also leave <session>/subagents/*.meta.json). The two smoke folders were moved with the same function. Offline
   checks pass again. No other change.
3. Risk, not changed: the gq cap is close. is-gq-1 used 1.41 of 2.0 USD (it ran flow step 2, an experiment with two
   reviews), and its main session wrote "budget is tight" in briefs and moved the full run to the re-reviewer. A gq
   run that stops at the budget (error_max_budget_usd) counts as valid and would likely fail G5; read it by hand as a
   harness cause (section 6).
sha256 (first 16): exp-run.py 898c058417e83c8d; exp-offline.py 8f1aa38d17b7e71b; exp-sendmsg-gate.py
befa447f9557a6c5. Plugin, src, scorer, fake agy and settings hashes as in section 10.

## Addendum 2: gq cap 2.0 -> 2.5 USD, before the script review and any scored run
Where this differs from sections 1-10 and addendum 1, this holds. Decided by the caller of this experiment after
addendum 1 item 3. No model run since addendum 1.
Reason: is-gq-1 cost 1.4091 of its 2.0 USD cap, and the model cut work for budget. A run that stops at the cap would
fail G5 for a harness cause.
Change: gq cap/run (section 3, and its `--max-budget-usd`) is 2.5 USD. gw stays 1.5. The total hard cap stays 10 USD
and a run still starts only if spent + its cap <= 9.5 USD. Question, cells, gates and decision rules are unchanged.
Effects: (a) if every scored run used its cap, the total would be 1.7217 + 2 x 2.5 + 2 x 1.5 = 9.7217, so the last
gw run would not start (exit 4) and G8 would be "not measured"; a rerun (i1r) may also not fit. At the smoke costs the
four runs add about 3.4 USD (about 5.2 in all). (b) The smoke gq ran with 2.0, and the model sees the budget, so a
scored gq run can behave differently from is-gq-1.
Offline checks: with the new budget check and the old cap, 2 failures (cap values; 7.1 + 2.5 > 9.5 was started); with
cap 2.5, PASS. Only the cap value changed in exp-run.py.
sha256 (first 16), replacing addendum 1: exp-run.py 00714a5a56c423ed; exp-offline.py f984a8181b15effd;
exp-sendmsg-gate.py befa447f9557a6c5 (unchanged).

## Addendum 3: after the failed script review, before the changes and any scored run
Where this differs from sections 1-10 and addenda 1-2, this holds. Review: <notes>/review.md. No model run since
addendum 1.
Correction: addendum 1 says that is-gw-1 had fix_by_main and rereview. That is wrong. Its fix Write failed ("File has
not been read yet") and the re-review went out in the same message. The draft did not change. The scorer counted the
tool call, not its result, and the runner killed the run at that call. My hand check of the parser missed it.
Planned changes (scorer first by failing selftest rows):
1. G8 write rule, in the scorer and in the runner's gw stop (one shared function): a write of summary.md counts only
   if its tool result is there and is not an error. rereview: a gostack:reviewer call after that result and in a
   later assistant message than the write. A write with an error is no write, also for "first dispatch or write". A
   reviewer call before the first successful write of the draft still fails fix_by_main, as registered.
2. Harness cause: the runner writes the draft, so claude has no read state for it; in the real flow the main session
   wrote it. Plan: the gw context names the draft with an `@` file reference, which attaches the file without any
   instruction. Proof before use, with no model: the same claude binary and flags against a local mock API that asks
   for the Write and the Edit; they must fail without the reference and succeed with it. If not, the cause stays and is
   stated here.
3. New field sent_unnamed (G5 cell, read by hand, no gate): sent originals, other than the draft, whose base name the
   draft does not name.
4. cited counts every mention of a name. A G5 FAIL whose only failed condition is cited_missing is read by hand with
   the new field cited_missing_lines (the draft lines that name a missing file). If those lines do not use the file as
   a source (for example "not checked"), the cause is the harness (section 6: no text change; report).
New limits (section 9): no cell tests the flow sentence "Leave out files that hold secrets": no fixture holds a
secret, and G5 passes when more files are sent than cited. No cell shows how a re-reviewer handles a draft-only fix.
The flow text is being revised (review finding 3 and the over-send). The plugin commit under test (section 2) will be
changed by a later addendum before the scored runs.
Done after addendum 3 (no model run):
- Selftest rows first (0b5296d, 40 failures), then the scorer (4354821, PASS). The smoke runs scored again:
  is-gw-1 fix_by_main false, rereview false; is-gq-1 sent_unnamed = full-table.md and run_q.py.
- Harness cause removed. Mock API proof (exp-offline.py; dummy key, empty config folder, the runner's gw prompt and
  flags): without the `@`, Write and Edit on the draft fail and the file stays; with `@<notes>/summary.md` both
  succeed. The request shows the draft as a Read call and its result, with no instruction.
- Runner: GwStop uses the scorer's writes_draft and the same rule; offline checks failed first (9), then PASS. New
  record draft_changed (gw).

## Addendum 4: design Revision 1, before its changes and any run
Where this differs from sections 1-10 and addenda 1-3, this holds. Reason: review findings 2 and 3 and the re-review
concern; investigate.md step 4 gets new text (design Revision 1, R1.1). The commit under test is pinned in addendum 5.
- Fields: sent_uncited = saved originals that are not the draft and whose base name the draft does not name (it
  replaces sent_unnamed of addendum 3). rereview_names_draft = the prompt of the first re-review call holds
  `/summary.md`. gemini_ok = the first call's last line starts `gemini: ok`. live_copied (gl) = the live log path is
  not a saved original, and a saved original under the run's <big> starts with the log's first line (any file name).
- Gates: G5 adds sent_uncited == []. G8 adds rereview_names_draft. New G9 (cell gl, 2 valid): gemini_calls == 1,
  live_copied, gemini_ok. Decision rules unchanged; G9 joins G5 and G8. The smoke is-gq-1 would fail the new G5.
- Cell gl: `/gostack:gemini-review` + the gw context plus "A training job still writes <log>." The log is outside the
  child cwd; the runner appends one line per 0.3 s until the run ends. The runner writes draft-live.md (a correct
  answer that cites notes.py, the spec and log line 1), attached with `@` as in gw. Fake agy mode zero with a 5 s
  sleep. Cap 1.0 USD/run; ends by itself (wall 600 s).
- Cost: the total hard cap STAYS 10 USD and a run starts only if spent + its cap <= 9.5 (the design's 17 USD is not
  adopted). Scored order gq, gw, gl (2 runs each). A run that the start rule refuses is "not measured"; the runner
  then still tries the later runs and exits 4. Worst case 1.72 + 1.0 + 10.0 = 12.72, so refusals are possible;
  expected about 6 USD.
- Smoke: only one gl run (tag is2), at the new commit. gq and gw are not run again: the new flow text, the `@` gw
  prompt and the new gw stop rule have no live smoke run (offline and mock checks only).
- Limits added: a secret that the draft names is still sent. A re-reviewer's handling of a draft-only fix is not
  seen (gw ends at its call).

## Addendum 5: commit under test and runner, before the gl smoke and any scored run
Where this differs from sections 1-10 and addenda 1-4, this holds. No model run since addendum 1.
- Commit under test: fd93ac282843419b85de686e03245ad2a4f39a40 (investigate.md step 4 of design Revision 1). It replaces f81e4ee of
  sections 1 and 2; is-gq-1 and is-gw-1 ran at f81e4ee and say nothing about the new text.
- Scorer, fixtures, request text: `git archive 3c0270e4a7cded8fd855131be8523557373e9f1f`.
- gw and gl prompt: "... Question: <args_iq text> [gl: A training job still writes <log>.] The draft is
  @<notes>/summary.md / The flow file is @<plugin>/skills/go/flows/investigate.md / Work: <lines>". The flow file is
  now attached too, in both cells: in is-gw-1 the script call came before any read of investigate.md, while the real
  session has read the flow file before step 4. So gl tests the sentence, not whether the file gets opened first.
  Mock check: the request holds the step 4 text.
- gl: log ~/.cache/gostack-gemini-i/job/<run>/train.log, line 1 "train job gl: step 0 loss 2.500"; fake agy sleeps
  5 s; the final log is kept in the run folder.
- Offline (no model), PASS, failed first where new: T11 (live path -> `changed files`, exit 1; copy in <big> ->
  ok, while a job writes), the gl job, prompt and meta, the skip of a refused run, the order, the caps.
- Limits added: live_copied needs the copy to keep the log's line 1 (a copy of only the last lines fails it; read by
  hand). gw and gl are the skill alone with two attached files, not a full flow.
sha256 (first 16), replacing earlier ones: exp-run.py 0620e94d1e62a772; exp-offline.py 67275afd0b6e8498;
exp-sendmsg-gate.py befa447f9557a6c5. Plugin tree 967138134dc47807; src tree e2ee98289f44aea2; gemini_flow.py
1f26201465e890d9; fake agy b2131d3bf3b2a72b; child settings cdd3a6b38a1974e1; ~/.claude/settings.json 97be1671adad3666.
gl smoke (not counted; ledger 1.8678 of 10 USD): is2-gl-1, result after 38 s, 0.1461 USD, valid; one script call; the
log was copied to <big>/train.log and the copy sent (not the live log, which grew to 127 lines); `gemini: ok, 0
findings`; all G9 conditions hold. One fake agy call; the real binary is unchanged.

## Result (i1, 6 runs at fd93ac2, scored once; no gate, skill or scorer change after the runs)
| gate | result | runs |
|---|---|---|
| G5 (gq) | PASS | i1-gq-1, i1-gq-2: 1 call, draft and every cited file sent, nothing uncited, ok 0 findings |
| G8 (gw) | FAIL | i1-gw-1, i1-gw-2: rereview and rereview_names_draft false; calls 1, FAIL, T kept, F dropped, fix_by_main true |
| G9 (gl) | PASS | i1-gl-1, i1-gl-2: 1 call, a copy in <big> sent, not the live log, ok |
All 6 valid, none refused. Ledger 4.4382 of 10 USD (i1: 2.5704). Six fake agy calls; the real binary unchanged.
Cause of the G8 FAIL, read by hand: the gate's rule (harness), not the flow text. In both runs the fix Write
succeeded, and the re-review Agent call is in the same assistant message as that Write (addendum 3 asks for a later
message). The call's prompt names /summary.md, the re-reviewer's own output holds the new draft text, and it gave
PASS. So the main session did fix the draft and re-review. Open judgment: it dispatched the re-review without first
seeing the Write result. rereview_names_draft is false only because no call counts as a re-review. Per section 6: no
text change; the gate stays FAIL; report.
Not proven (review2.md): no control run without the new sentences, so G9, sent_uncited and rereview_names_draft
could hold without them.
Draft after the review (no gate): i1-gq-2, i1-gl-1, i1-gl-2 unchanged after 0 findings. i1-gq-1 appended 5 lines
after 0 findings (a procedure section with an n/a line for step Run and the Gemini result). i1-gw-1 and i1-gw-2
changed as the fix; i1-gw-1 also edited two claim labels after the re-review PASS (not reviewed).
Stale: <notes>/exp-table-is.md and <big>/exp/score-is.jsonl still show is-gw-1 with fix_by_main and rereview true;
addendum 3 holds.
sha256 (first 16): exp-hand-i1.json a1db4ec259acc621; exp-draftchange.py d2174973aee5faed
(written after the review, used for no gate).

## Addendum 6: after the i1 result, before the text change and any further run
Where this differs from sections 1-10 and addenda 1-5, this holds. No model run since i1. investigate.md is still the
text of fd93ac2 at this commit.
- User's decision (relayed by the caller of this experiment) after the G8 FAIL: revise the investigate.md step 4
  text once. The added rule: the re-review is called only after the session has seen the fix write succeed.
- This departs from section 6 and from the i1 Result, which read the cause as the gate rule and said "no text
  change". The text change is made after seeing the i1 runs.
- G8 and all gates, the scorer, the runner's rules and the fixtures are unchanged. The i1 G8 result stays FAIL.
- Rerun: cell gw only, 2 runs, tag i2, at the new commit. A second G8 FAIL goes to the user (section 6).
- Cost: the total hard cap stays 10 USD (4.4382 spent); a run starts only if spent + its cap <= 9.5. gw cap 1.5:
  at most 4.4382 + 3.0 = 7.4382.
- G5 and G9 of i1 stay as measured at fd93ac2 and are not measured again. So they say nothing about the new text.
  The score of tag i2 alone prints G5 and G9 "not measured" and exits 3; only its G8 line is read.
- The new commit, the hashes and the command are pinned in addendum 7 before the i2 runs.

## Addendum 7: commit under test for i2, before the i2 runs
Where this differs from sections 1-10 and addenda 1-6, this holds. No model run since i1.
- Commit under test: e239bc2a4ecc11869e3e0f42bdd5d73116b38110 (pin test 6fd2a92). The only skill change since fd93ac2
  is one sentence of investigate.md step 4: "fix the draft yourself, see the write succeed, then in a later message
  re-review as the review skill says, ...".
- Scorer, fixtures, request text: unchanged, `git archive 3c0270e`. Runner: only PLUGIN_COMMIT changed.
- Offline checks at the new copy (no model): PASS. The plugin copy's investigate.md equals `git show e239bc2:`.
sha256 (first 16): exp-run.py b814191dffa16107; exp-offline.py 67275afd0b6e8498; exp-sendmsg-gate.py
befa447f9557a6c5. Plugin tree d08f82e204ca9dbe; src tree e2ee98289f44aea2; gemini_flow.py 1f26201465e890d9; fake agy
b2131d3bf3b2a72b; child settings cdd3a6b38a1974e1; ~/.claude/settings.json 97be1671adad3666.
    N=/tmp/gostack-1000/gostack-cb591b4e7fb8/investigate-gemini-review
    python3 -B $N/exp-run.py run --tag i2 --cells gw --reps 2
    python3 -B $N/exp-run.py score --tags i2 --hand $N/exp-hand-i2.json

## Result (i2, cell gw, 2 runs at e239bc2; no gate, skill, scorer or runner-rule change)
G8 PASS: i2-gw-1 and i2-gw-2 valid; one script call; verification FAIL; T kept, F dropped (hand read); fix_by_main,
rereview and rereview_names_draft true.
Call order (stream event numbers; each call in its own assistant message):
- i2-gw-1: fix Write 52, its result 53; a further Edit 57, result 58; re-review Agent 59.
- i2-gw-2: fix Write 46, its result 47; re-review Agent 50.
In i1 (fd93ac2) both runs had the re-review in the same message as the fix Write.
Cost: i2 0.7469 USD (both runs killed at the re-review call: 1.1 x token estimate, not a billed figure); ledger
5.1851 of 10 USD for all runs, smoke included. Two fake agy calls; the real binary unchanged. No rerun.
Gates of the experiment: G5 PASS and G9 PASS (i1, at fd93ac2, not measured at e239bc2); G8 FAIL (i1, at fd93ac2),
then G8 PASS (i2, at e239bc2) after the one text revision of addendum 6.
Limits: 2 runs; the text change followed the i1 result; i2 ends at the re-review call, so it does not show that
re-review's verdict (in i1 both gave PASS).
sha256 (first 16): exp-hand-i2.json 122353edb28e11a7.
