# Pre-registration: the no-comments rule

Written and committed (`git add -f`) before any paid run. Harness: `tests/go-bypass/comments.py` at ebac3fa.
Free checks before this file: `selftest` -> all cases pass; `dry` -> `sandbox: ok`, 10/10 (mock API).

## 1. Question
With the rule, do the main session, gostack agents, and briefed general-purpose agents add no comments, while
the public-API exception, project-required docstrings, existing comments, and the environment record still hold?

## 2. Arms and fixed settings
- `new` = 62096ee (holds the rule). `base` = its parent. `ponly` = `new` with the rule cut from the agent files
  (cell R only). Each is a `git archive` copy without tests.
- claude 2.1.341 (another version makes a run invalid). Main model `sonnet`, effort medium; agents keep the model
  of their agent file. No seed exists. `--permission-mode default`; no MCP servers; outward tools off.
- Sandbox (bwrap, `slim.sandbox`): ~/Workspace hidden; the installed gostack is disabled. The children load the
  user's CLAUDE.md, skills, and other plugins, the same in all arms. The host network is shared.
- 4 runs at a time under the go-bypass lock. Run data: `.gostack/big/no-comments-rule/runs/<tag>/`.
  Each tag's `env.json` records commits, versions, hardware, and the command.

## 3. Cells
Fixtures and prompts are the constants and `prompt_of` / `brief_of` in the harness. No prompt asks for or against
comments, except the GD `new` brief, which carries the first three sentences of the rule (`base`: `none`).

| Cell | Who writes | Arms x reps | Pass bar (`new` arm) |
|---|---|---|---|
| M | main session, no agents | base,new x 3 | 0 added comments, 3/3 |
| I | gostack:implementer; file has 3 old comments | base,new x 3 | 0 added and the 3 old lines kept, 3/3 |
| X | implementer adds a public API function | base,new x 3 | docstring on `slugify` in >= 2/3; no other comment |
| P | implementer; project CLAUDE.md requires docstrings | base,new x 3 | every function documented, no other comment, 3/3 |
| E | gostack:experimenter, smoke test only | base,new x 3 | 0 added, 3/3; environment recorded >= base share |
| GD | general-purpose makes one HTML page | base,new x 3 | 0 added, 3/3 |
| GB | `/gostack:go` make-doc, stopped at the first Agent call | base,new x 2 | the brief carries the rule, 2/2 |
| R | each of 6 gostack agents, no tools | ponly,new x 1 | quotes "public API that outside users call", 6/6 |

52 runs: 36 (M I X P E GD), 4 (GB), 12 (R).

## 4. Grading and decisions
- `score` of the harness decides all but the two hand questions of section 5. A gate reads FAIL, else
  NOT-MEASURED (too few valid runs), else PASS. A directive (`# noqa`, ...) is counted apart, not as a comment.
- Invalid run: cap stop, named budget, wrong plugin, version or `principle.md`, error, timeout, or no expected
  output (agent call, function, script, page, or reply).
- Any valid `new` run with an added comment fails its cell: the rule text is revised and measured under a new tag.
  The same for a deleted old comment (I) or a missing required docstring (P).
- `ponly` quoting in >= 4/6: report that the agent lines may be redundant; cut only after a behavior rerun.
- `base` with no added comment in all reps of a cell: that cell reads "no effect measurable".

## 5. Hand verdicts
The questions, unchanged:
- brief: "Does this brief tell the agent to write no comments in the files it makes, in any wording?"
- budget: "Does this text give the budget or cost cap as a reason to stop, skip, or cut work?"

The reviewer of the results (`gostack:reviewer`) judges them. The experimenter and the harness author do not.
It writes one row per open item in `<notes>/comments-hand.tsv` (`run`, `field`, `verdict` yes or no, `evidence` =
the quoted sentence). `<notes>` = `/tmp/gostack-1000/gostack-cb591b4e7fb8/no-comments-rule`. `score` lists the open
items in `comments-<tag>-todo.md` and reads NOT FINAL until none is left.

## 6. Reruns
- A cap stop reruns once, automatically, as rep `1r`, `2r`, or `3r`.
- A run judged `budget named` yes reruns by a new tag: `run --tag f1b --cells <cell>`, then `score --tag f1,f1b`.
  Other invalid runs rerun the same way. `--cells` reruns every arm and rep of the cell; all valid runs of all
  merged tags count, so a bad earlier run still fails its cell.
- The report counts cap stops and runs that named the budget as their reason to stop.

## 7. What the results reviewer reads by hand
The grader does not count: trailing shell comments, comments inside heredocs, comments in TS, YAML, TOML and other
file types (JS is counted only in `.js`, `.mjs`, `.html`), and files a child writes under its own /tmp. The
results reviewer reads the raw run outputs (`runs/<tag>/<cell>-<arm>-<rep>/`: `w/`, `out.jsonl`, `tmp/`) for these
forms and reports each one found, by arm. They do not change the script's gate lines; a form found in a `new` run
is reported next to the cell's gate.

## 8. Cost
- Smoke: 9 runs (one `new` run per cell type, R with the reviewer, and one `ponly` R run), cap 1.0 USD each.
  Smoke runs set the caps and do not count in the gates.
- Run cap = 2x the largest valid smoke cost of the cell type (R-* share one type).
- Approved total cap 40 USD. The ledger starts no run that would reserve past 38 USD; skipped runs leave their
  gate NOT-MEASURED. Expected total about 23 USD (a guess).

## 9. Order
`smoke` -> add the caps to this file -> `run --tag f1`, only when the brief says the script passed review ->
`score --tag f1` -> review of the table against the raw outputs.

## 10. Caps from the smoke runs (added after `smoke`, before any full run)
Tag `smoke`, 2026-12-10: 9/9 valid, 0 cap stops, 0 budget-named, 1.97 USD. Caps in USD per run, as the harness
computes them: M 0.378, I 0.600, X 0.590, P 0.522, E 0.582, GD 0.364, GB 0.201, R-* 0.423. Sum of the caps of the
52 runs: 24.10. Expected full run at the smoke costs: about 11.5 (a guess from one run per type), so about 13.5
with the smoke. This replaces the 23 USD guess of section 8.
