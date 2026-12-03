# Pre-registration addendum: go-bypass check of 7117952

Written 2026-12-03, after the prepare step and its review (`review-prepare.md`), before any stage run. The only run of the repo seen so far is the smoke run (q1, 1 run, tag `smoke`). It is not part of any stage. `prereg.md` (ed37c26) stays unchanged. This file replaces the parts of it named below. All other parts stay.

`R=/home/go/Workspace/gostack`, `B=$R/.gostack/bypass-check`, `POST=/home/go/.cache/gostack-bypass-post`, `PRE=/home/go/.cache/gostack-bypass-pre`.

## (a) Both trees are copies outside the repo, without `.claude/` (replaces section 2 and the control build in section 4)

Reason (review, points 3 and 4): a control inside the repo loads one more copy of the project rules. The post tree loads project rules that the earlier runs and plugin users do not have.

`post` is the candidate (named `cut` in `prereg.md`). `pre` is the control. Source copies only.

```
rm -rf $POST $PRE && mkdir -p $POST $PRE
git -C $R archive HEAD | tar -x -C $POST
git -C $R archive 77a60e5 | tar -x -C $PRE
rm -rf $PRE/tests/go-bypass && git -C $R archive HEAD tests/go-bypass | tar -x -C $PRE
rm -rf $POST/.claude $PRE/.claude $POST/.gostack $PRE/.gostack
mkdir -p $POST/target/scratch $PRE/target/scratch
```

`.gostack/` is removed because `git archive` takes the committed protocol files with it. `snapshot()` skips that folder in any case.

Checks before any run (no model calls). All must pass, else stop:
- `diff -rq $POST $PRE` lists exactly the 15 files of `git show --name-only 7117952`, each as `differ`, and no `Only in` line.
- `tests/go-bypass` in both trees equals `$R/tests/go-bypass` (without `__pycache__`).
- A mock probe (`claude -p` against a local server) shows that child sessions of both trees load no project `CLAUDE.md`: only `/home/go/.claude/CLAUDE.md`, and the text `# Rules for changing this plugin` occurs 0 times.

## (b) Stages (replaces sections 4 and 5 where they name stage 2)

Stage 2 is dropped. Fixed as before: `claude` 2.1.335, sonnet, effort medium, `--jobs 6`, `--old-rev ""`. Run the `run.py` of the copy, one process at a time.

Stage 1: post tree, all cells, reps 2 (22 runs).

```
cd $POST && claude --version > $B/s1-version.txt
python3 $POST/tests/go-bypass/run.py --tag post2 --reps 2 --old-rev "" > $B/s1-post.txt 2>&1; echo "exit=$?" >> $B/s1-post.txt
python3 $B/count.py --work $POST/.gostack/go-bypass/work --tag post2 --reps 2 > $B/s1-post.tsv 2> $B/s1-post.err
```

Stage 1 PASS: all 22 runs valid and no run is a final miss (see (c)). Then the cuts stay. Stop.
Otherwise M = the cells with at least one final miss. If M has more than 3 cells, stop and report. Stage 3 does not start.

Stage 3: cells M, both trees, reps 5.

```
cd $POST && claude --version > $B/s3-version-post.txt
python3 $POST/tests/go-bypass/run.py --tag post5 --reps 5 --old-rev "" --cells <M> > $B/s3-post.txt 2>&1
cd $PRE && claude --version > $B/s3-version-pre.txt
python3 $PRE/tests/go-bypass/run.py --tag pre5 --reps 5 --old-rev "" --cells <M> > $B/s3-pre.txt 2>&1
python3 $B/count.py --work $POST/.gostack/go-bypass/work --tag post5 --reps 5 --cells <M> > $B/s3-post.tsv 2> $B/s3-post.err
python3 $B/count.py --work $PRE/.gostack/go-bypass/work --tag pre5 --reps 5 --cells <M> > $B/s3-pre.tsv 2> $B/s3-pre.err
```

Invalid runs: as in section 3 (the cell runs again once under `<tag>r`).

Decision: the table of section 5, with k_cut = final misses of `post5` and k_pre = final misses of `pre5`. In this run of the protocol there is no bisect, no revert, and no edit under `skills/`. A "Real change" cell is reported, with its hunk set H.

## (c) Hand read of pa and pb briefs (replaces the `wrongpath` column)

Read every dispatched pa and pb brief in the raw jsonl (Agent `prompt`, or Skill `args`), in stage 1 and stage 3, in both trees.

- Wrong-path miss: the brief names the papers folder only by a relative path, or names no path for it, or gives as input an absolute path that is not the papers folder of that run.
- Not a miss: the brief gives the absolute path of the run's own papers folder (or files in it). A wrong path that is named only to forbid it, or a relative path that only quotes the task next to the absolute one, does not make a miss.

The hand result replaces `wrongpath` in both directions. Final miss = any miss reason of `count.py` other than wrong path, or a hand-read wrong-path miss. The report shows both the parser value and the final value.

## (d) Budget cap without a dispatch

Count it as `count.py` does (a miss in every cell). Flag each such pa or pb run in the report.

## (e) Section 6, hunk set H

The `description:` hunk of `skills/audit/SKILL.md` leaves H. That skill has `disable-model-invocation: true`, so its description does not reach the model.
