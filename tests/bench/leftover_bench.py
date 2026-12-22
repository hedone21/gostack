#!/usr/bin/env python3
import argparse
import json
import os
import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

import bench
import review_bench

SKIP = shutil.ignore_patterns(".git", ".gostack", "__pycache__")
IDENT = ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm")


def blind(task, result, dest):
    shutil.copytree(os.path.join(bench.HERE, "tasks", task, "proj"), dest, ignore=SKIP)
    bench.git(dest, "init", "-qb", "main")
    bench.git(dest, "add", "-A")
    bench.git(dest, *IDENT, "start")
    for name in os.listdir(dest):
        if name != ".git":
            path = os.path.join(dest, name)
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    shutil.copytree(result, dest, dirs_exist_ok=True, symlinks=True, ignore=SKIP)
    bench.git(dest, "add", "-A")
    bench.git(dest, *IDENT, "the work", "--allow-empty")


def words(task):
    with open(os.path.join(bench.HERE, "tasks", task, "prompt.txt")) as f:
        return f.read().strip().removeprefix("/gostack:go ")


def one(src, out, name, model, effort, cap, budget):
    task, arm, rep = name.rsplit("-", 2)
    run = os.path.join(out, name)
    if os.path.exists(os.path.join(run, "left.json")):
        return f"{name}: exists"
    if not budget.take(cap):
        return f"{name}: not started, total cap"
    shutil.rmtree(run, ignore_errors=True)
    cost = cap
    try:
        os.makedirs(os.path.join(run, "w"))
        blind(task, os.path.join(src, name, "w", "proj"), os.path.join(run, "w", "proj"))
        box = bench.sandbox(run, os.path.join(out, "plugin"))
        os.makedirs(os.path.join(run, "tmp", "review"))
        with open(os.path.join(run, "tmp", "review", "brief.md"), "w") as f:
            f.write(f"# The user's words\n\n{words(task)}\n\n# The work\n\nProject: the current folder. The work is the commit range HEAD~1..HEAD.\nThe author's notes are not given. The commit history was squashed.\n")
        r = review_bench.claude(box, "Follow /srv/plugin/skills/go/reviewer.md. The brief is /tmp/review/brief.md.", model, effort, cap,
                                "--permission-mode", "default", "--allowedTools", "Bash", "Read", "Write", "Edit", "--disallowedTools", *bench.DENY, "Agent")
        cost = r.get("total_cost_usd") or 0
        review = str(r.get("result") or "")
        m = re.search(r"\b(PASS|FAIL)\b", review)
        with open(os.path.join(run, "left.json"), "w") as f:
            json.dump(dict(task=task, arm=arm, rep=rep, verdict=m.group(1) if m else "?", cost=cost, error=bool(r.get("is_error")), review=review), f,
                      ensure_ascii=False, indent=1)
        return f"{name}: {m.group(1) if m else '?'} ${cost:.2f}"
    except Exception as e:
        return f"{name}: BROKEN {type(e).__name__}: {str(e)[:300]}"
    finally:
        if os.path.exists(os.path.join(run, "claude.json")):
            os.remove(os.path.join(run, "claude.json"))
        budget.settle(cap, cost)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--rev", required=True)
    ap.add_argument("--task", action="append", required=True)
    ap.add_argument("--model", default="opus")
    ap.add_argument("--effort", default="high")
    ap.add_argument("--run-cap", type=float, default=3)
    ap.add_argument("--total-cap", type=float, required=True)
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    src, out = os.path.abspath(a.src), os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    bench.export(a.rev, os.path.join(out, "plugin"))
    names = [n for n in sorted(os.listdir(src)) if n.rsplit("-", 2)[0] in a.task and os.path.exists(os.path.join(src, n, "meta.json"))]
    budget = bench.Budget(a.total_cap)
    with ThreadPoolExecutor(a.jobs) as pool:
        for j in [pool.submit(one, src, out, n, a.model, a.effort, a.run_cap, budget) for n in names]:
            print(j.result(), flush=True)


if __name__ == "__main__":
    sys.exit(main())
