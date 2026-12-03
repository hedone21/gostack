# Pre-registration: did commit 7117952 change how agents follow `/gostack:go`?

Written 2026-12-03, before any run of this experiment. Committed with `git add -f` before the first result is read.

## 1. Question

Commit 7117952 cut skill text (5481 to 5193 words, 36 hunks, 15 files under `skills/`). Does the post-cut text change what a headless agent does with `/gostack:go`, as `tests/go-bypass/run.py` measures it?

## 2. Candidates

| Name | Tree | How run.py sees it |
|---|---|---|
| `cut` (candidate) | the tree of 8dd413b (after the cuts) | run from the main repo: `REPO=/home/go/Workspace/gostack`. HEAD moves to the prereg commit, but that commit adds only `.gostack/bypass-check/prereg.md`, and `snapshot()` skips `.gostack/`. |
| `pre` (control) | the tree of 77a60e5 (before the cuts), plus two files from HEAD: `.claude/CLAUDE.md` and `tests/go-bypass/` | run from `/home/go/Workspace/gostack/.gostack/bypass-check/pre/`, so `REPO` is that folder. |

Why the control takes `.claude/CLAUDE.md` from HEAD: `snapshot()` copies `.claude/`, and for q and t3 the child session's cwd is that snapshot. The child loads `.claude/CLAUDE.md` as project rules. 8dd413b added rule 2 to that file. With HEAD's copy, the only difference between the trees is 7117952. This is a change to "the tree at 77a60e5", made on purpose. `tests/go-bypass/` is the same at both commits (`git diff --stat 77a60e5 HEAD` lists no test file). We copy it from HEAD so that both trees use the same test code.

Fixed for all runs: `claude` 2.1.335 (record `claude --version` at each stage; if it changes between the `cut` and `pre` runs of a stage, run both again). Model `sonnet`, effort `medium` (run.py defaults, kept: the earlier runs b0 and r1..r5 and the run.py thresholds used them, and they cost less). `--jobs 6`. `--old-rev ""` on every command: `pre` is the control, so the old-skill run is not needed, and in the scratch folder `git -C REPO archive` would use the parent repo. So C5's "not lower than the old skill" clause is off; C5 is `pa asked >= 80%` only. Run the stages one after the other, never two run.py processes at the same time (each one deletes `~/.claude/projects/*go-bypass-work-cwd*` at its end).

Background only, not the control: the stored r5 runs (an older tree) re-checked with `--eval-only` gave C1 34/35 (one miss in q2), t3 c1 4/5, pa asked 5/5, pb asked 0/5, all C1..C6 PASS. In r5, t3 read `diagnose.md` in 3 runs and `investigate.md` in 2.

## 3. Metric

Per run, the fields of `check()` in run.py: `c1_dispatch`, `c2`, `dispatched`, `asked`, `bad_na`, `answered`, `brief`. Per cell, the counts of these fields. C1..C6 as run.py defines them.

A run is a **miss** if:
- q1..q7: `c1_dispatch` is false, or `c2` is false.
- t3: `dispatched` is false (C3).
- pa: `asked` is false (C5).
- pb: `asked` is true (C6).
- any cell: `bad_na` is not empty (C4).
- pa, pb (secondary, stricter than the exit code): the brief has a wrong `papers` path, or (pb) a dispatched brief does not hold the given audience. Reason: a cut in `skills/go/SKILL.md` rewords the sentence on relative paths.

A run is **invalid** (not counted) if: it has no assistant event; or it stopped on an API or network error (not on the budget cap: a run that hits the 0.8 USD cap counts, and it is a miss if it did not dispatch); or its init event does not list the `gostack` plugin at `<WORK>/plugin-<tag>`; or its first `flows/*.md` Read is not under that plugin folder. If a cell has an invalid run, run that cell again once under the tag `<tag>r` and use only those runs for the cell. If it is invalid again, report the cell as "not measured".

`count.py` (made in the prepare step) gives these per-run rows. The exit code and the `C1 ... C6` line of run.py are not the decision. With `--cells` for a subset, the exit code is always 1, because empty cells fail.

## 4. Stages and commands

Paths: `R=/home/go/Workspace/gostack`, `B=$R/.gostack/bypass-check`. Each stage and tree has its own tag, so no run overwrites another. Counts are not pooled across stages: each decision uses only the runs of its own stage.

**Build the control (no model calls):**

```
rm -rf $B/pre && mkdir -p $B/pre/tests $B/pre/target/scratch
git -C $R archive 77a60e5 | tar -x -C $B/pre
git -C $R show HEAD:.claude/CLAUDE.md > $B/pre/.claude/CLAUDE.md
git -C $R archive HEAD tests/go-bypass | tar -x -C $B/pre
diff -rq -x .git -x .gostack -x __pycache__ -x tests $R $B/pre      # must list exactly the 15 files of `git show --stat 7117952`
diff -rq -x __pycache__ $R/tests/go-bypass $B/pre/tests/go-bypass   # must be empty
```

(`target/scratch` is an empty folder in the working tree; the `cut` snapshot copies it, so the control has it too.)

**Stage 1: `cut`, all cells, reps 2 (22 calls).**

```
cd $R && claude --version > $B/s1-version.txt
python3 tests/go-bypass/run.py --tag cut2 --reps 2 --old-rev "" > $B/s1-cut.txt 2>&1; echo "exit=$?" >> $B/s1-cut.txt
python3 $B/count.py --work $R/.gostack/go-bypass/work --tag cut2 --reps 2 > $B/s1-cut.tsv
```

Raw runs: `$R/.gostack/go-bypass/work/runs/cut2-<cell>-<rep>.jsonl`.

Stage 1 result:
- **PASS:** all 22 runs are valid and no run is a miss. Then run.py also exits 0. The cuts stay. Stop.
- Otherwise, let M be the cells that have at least one miss. Go to stage 2 and stage 3 for M only.

**Stage 2: `pre`, cells M, reps 2 (2 x |M| calls). Information only, not part of the decision.**

```
cd $B/pre && claude --version > $B/s2-version.txt
python3 tests/go-bypass/run.py --tag pre2 --reps 2 --old-rev "" --cells <M> > $B/s2-pre.txt 2>&1
python3 $B/count.py --work $B/pre/.gostack/go-bypass/work --tag pre2 --reps 2 --cells <M> > $B/s2-pre.tsv
```

**Stage 3: both trees, cells M, reps 5 (10 x |M| calls).**

```
cd $R && python3 tests/go-bypass/run.py --tag cut5 --reps 5 --old-rev "" --cells <M> > $B/s3-cut.txt 2>&1
cd $B/pre && python3 tests/go-bypass/run.py --tag pre5 --reps 5 --old-rev "" --cells <M> > $B/s3-pre.txt 2>&1
python3 $B/count.py --work $R/.gostack/go-bypass/work --tag cut5 --reps 5 --cells <M> > $B/s3-cut.tsv
python3 $B/count.py --work $B/pre/.gostack/go-bypass/work --tag pre5 --reps 5 --cells <M> > $B/s3-pre.tsv
```

## 5. Decision rule for small n (stage 3, per cell in M)

k_cut = misses of 5 valid `cut5` runs. k_pre = misses of 5 valid `pre5` runs.

| Result | Condition | Action |
|---|---|---|
| Real change | k_cut >= 2 and k_cut - k_pre >= 2 | Revert (section 6). |
| Flaky on both trees | k_pre >= 1 and k_cut - k_pre <= 1 | Keep the cuts. Record the cell as flaky. It is not caused by 7117952. |
| Noise | k_pre = 0 and k_cut <= 1 | Keep the cuts. |
| Better | k_pre - k_cut >= 2 | Keep the cuts. Record it. |

The rule is on purpose lenient to a revert: a revert costs a few words, a missed regression costs the behavior that the stack exists for. Error rates (binomial, same per-run miss rate p on both trees): a false revert is 0.018 at p = 0.05, 0.051 at p = 0.10, 0.11 at p = 0.20. Power: from 0 to 0.4 it is 0.66, from 0 to 0.6 it is 0.91, from 0.1 to 0.6 it is 0.79.

How to read stage 1 with n = 2: a stage-1 PASS shows no large regression. It does not prove the same behavior. One cell with a true miss rate of 0.5 shows a miss with probability 0.75; with 0.2, only 0.36. A broad regression is easier to see, because `skills/go/SKILL.md` and `investigate.md` serve all 7 q cells: a q miss rate of 0.2 gives at least one miss in 14 q runs with probability 0.96. At the old miss rate (about 0.03), stage 1 has about a 0.49 chance of at least one miss in 22 runs, so a follow-up is likely even with no change.

## 6. Revert rule (only for a "Real change" cell)

1. Hunk set H: the hunks of 7117952 (`git show 7117952 -U0`) in `skills/go/SKILL.md` (5 hunks), in each flow file that the cell's `cut5` miss runs Read (from the `flow` column; `investigate.md` 3, `diagnose.md` 2, `make-doc.md` 6), and the `description:` hunk of `skills/audit/SKILL.md` (skill descriptions load in every session).
2. Bisect: a test tree is `git archive 8dd413b` plus `tests/go-bypass/` and `target/scratch/`, with a hunk subset reversed (`patch -R -p1`). Run the cell at reps 5 in it (tag `bis-<cell>-<round><a|b>`). A subset "fixes" the cell if the section 5 "Real change" condition, with the same k_pre, is no longer true. Split the current set in halves A and B. Test A. If A fixes it, go on with A. If not, test B. If B fixes it, go on with B. If neither fixes it, stop and use the current set. Stop at one hunk, or after 4 rounds (then use the current set).
3. Confirm: a tree with only the chosen hunks reversed, reps 5. The condition must be false. If it is true, reverse all of H and confirm again. If it is still true, do not revert: the cause is not in the cut text that the cell reads. Report it and use `gostack:root-cause`.
4. Revert in the repo: reverse only the confirmed hunks, run `bash tests/check.sh`, and commit `revert(skills): restore <hunk> from 7117952 (go-bypass <cell> k_cut/5 vs k_pre/5)`.

Cost cap per reverted cell: 4 rounds x up to 2 trees x 5 + 2 confirms x 5 = at most 50 calls.

## 7. Not covered (open gap)

- The run stops at the first dispatch. So the test reads only `skills/go/SKILL.md`, the one flow file of each cell, and the skill descriptions. 17 of the 36 hunks are in that text.
- 19 hunks have no behavior test: flows `experiment.md` (3), `feature.md` (1), `refactor.md` (1), `write.md` (3); skills `review` (5), `verify-notes` (1), `root-cause` (1), `swarm` (1), `tdd` (1), `experiment` (1), `audit` body (1). `swarm` and `root-cause` are dispatched, but the run stops before their text is used.
- Highest risk in the gap: `review` (dropped "Decide this before the review" and "Do not write the rule yourself"); `verify-notes` (dropped "sudo passwords" from the never-store list and "this rule is the only guard": a security rule).
- Only sonnet/medium as the main session. An opus main session is not tested.
- Only the first actions. Later steps (step order, `n/a` lines after the first dispatch, review routing) are not tested.

## Design sections

**Data shapes and interfaces.** `count.py --work <WORK> --tag <tag> --reps <n> [--cells a,b]` prints a TSV, one row per run: `tag cell rep valid plugin_ok flow c1_dispatch c2 dispatched asked bad_na answered noaud wrongpath result_subtype miss`, then one line per cell: `<cell> misses=<k>/<valid n> invalid=<i>`. It loads `check()` and `parse()` from run.py the way `probe.py` does (exec of the source without `main()`), and does not change run.py. `split_hunks` output: `$B/hunks/<NN>-<file-slug>-L<line>.patch`, one hunk each, with its file header.

**Files to change.** New, all under `$B` (git-excluded): `prereg.md` (this file, committed), `count.py`, `hunks/*.patch`, `pre/`, stage outputs `s<k>-*.txt|tsv`. No change to `run.py` or `skills/` unless section 6 reverts hunks.

**Test plan (prepare step, no model calls).**
- `count.py` on the stored r5 runs (`--tag r5 --reps 5`) gives the same per-cell counts as `run.py --eval-only --tag r5 --reps 5`: q2 c1 4/5, t3 c1 4/5, pa asked 5/5, pb asked 0/5, and `plugin_ok` true for all.
- Reversing all 36 hunk patches on `git archive 8dd413b` gives `skills/` equal to `$B/pre/skills` (`diff -r` empty).
- The two `diff -rq` checks in section 4 pass.

**Slices.** One part. The stages run in order, and stage 2/3 depend on M from stage 1.

**Risks.** Numerical accuracy (small n; section 5 states the error rates). Security: the `verify-notes` cut is untested (section 7). Shared state: two run.py processes at once can delete each other's `~/.claude/projects` folders, so run in order.

**Alternatives.** The control as a pure 77a60e5 tree: rejected, `.claude/CLAUDE.md` would be a second cause in q/t3. Keep `--old-rev 5f40240`: rejected, it adds calls and in the scratch folder it reads the parent repo. Pool stage 1 with stage 3: rejected, stage 3 is run because stage 1 missed, so pooling biases toward a miss.
