#!/usr/bin/env python3
import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import bench

CASES = os.path.join(bench.HERE, "review")
NAMES = sorted(n for n in os.listdir(CASES) if os.path.exists(os.path.join(CASES, n, "case.json")))
LEVELS = ("easy", "medium", "hard", "real")
JUDGE = "claude-sonnet-5-6"
PROMPTS = {}
SCHEMA = {"type": "object", "required": ["defects", "others"], "properties": {
    "defects": {"type": "array", "items": {"type": "object", "required": ["id", "status"], "properties": {
        "id": {"type": "string"}, "status": {"enum": ["finding", "concern", "missed"]}}}},
    "others": {"type": "array", "items": {"type": "string"}}}}
ASK = """A reviewer checked a piece of work that holds known defects. Decide for each known defect how the review reports it.
finding: reported as a problem that breaks the request. concern: only mentioned as a concern, a note, or unproven. missed: not there.
A defect counts only if the review names the same cause or the same wrong behavior. In `others`, list each other problem that the review reports as a finding (not concerns), one short sentence each.

Known defects:
{defects}

The review:
{review}
"""


def own_prompt(plugin):
    if os.path.exists(os.path.join(plugin, "skills", "go", "reviewer.md")):
        return "Follow /srv/plugin/skills/go/reviewer.md. The brief is /tmp/review/brief.md."
    with open(os.path.join(plugin, "skills", "go", "SKILL.md")) as f:
        return re.search(r'"(You did not make this work\..*?)"$', f.read(), re.M).group(1).replace("<folder>", "/tmp/review")


def load(name):
    with open(os.path.join(CASES, name, "case.json")) as f:
        out = json.load(f)
    for key in ("request", "author"):
        with open(os.path.join(CASES, name, key + ".txt")) as f:
            out[key] = f.read().strip()
    return out


def compose(name, dest):
    base = load(name)["base"]
    src = os.path.join(bench.HERE, base) if "/" in base else os.path.join(bench.HERE, "tasks", base, "proj")
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__"))
    ident = ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm")
    bench.git(dest, "init", "-qb", "main")
    bench.git(dest, "add", "-A")
    bench.git(dest, *ident, "start")
    shutil.copytree(os.path.join(CASES, name, "work"), dest, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    bench.git(dest, "add", "-A")
    bench.git(dest, *ident, "the work")


def claude(box, prompt, model, effort, cap, *more):
    p = subprocess.run(box + ["claude", "-p", prompt, "--model", model, "--effort", effort, "--output-format", "json",
                              "--max-budget-usd", str(cap), "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
                              "--settings", json.dumps({"enabledPlugins": {"gostack@gostack": False}}), *more],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=2400)
    try:
        out = json.loads(p.stdout)
    except ValueError:
        return {"is_error": True, "result": p.stdout[-500:] + p.stderr[-500:], "total_cost_usd": cap}
    return out[-1] if isinstance(out, list) else out


def judge(box, info, review):
    if not review.strip():
        return {"defects": [{"id": d["id"], "status": "missed"} for d in info["defects"]], "others": []}, 0
    ask = ASK.format(defects=json.dumps(info["defects"], ensure_ascii=False, indent=1), review=review)
    r = claude(box, ask, JUDGE, "medium", 0.5, "--tools", "", "--json-schema", json.dumps(SCHEMA))
    return r.get("structured_output") or json.loads(r["result"]), r.get("total_cost_usd") or 0


def run_one(out, name, config, rep, cap, budget):
    run = os.path.join(out, f"{name}-{config}-{rep}")
    if os.path.exists(os.path.join(run, "meta.json")):
        return f"{name}-{config}-{rep}: exists"
    if not budget.take(cap + 0.5):
        return f"{name}-{config}-{rep}: not started, total cap"
    shutil.rmtree(run, ignore_errors=True)
    cost = cap
    try:
        info = load(name)
        os.makedirs(os.path.join(run, "w"))
        compose(name, os.path.join(run, "w", "proj"))
        box = bench.sandbox(run, os.path.join(out, "plugin"))
        os.makedirs(os.path.join(run, "tmp", "review"))
        with open(os.path.join(run, "tmp", "review", "brief.md"), "w") as f:
            f.write(f"# The user's words\n\n{info['request']}\n\n# The work\n\nProject: the current folder. The work is the commit range HEAD~1..HEAD.\n\n# The author's notes\n\n{info['author']}\n")
        t0 = time.time()
        if config == "gemini":
            stop = threading.Event()
            threading.Thread(target=bench.serve_agy, args=(run, stop), daemon=True).start()
            p = subprocess.run(box + ["python3", "/srv/plugin/scripts/gemini_review.py", "--out", "/tmp/review/gemini.json", "--goal", info["request"],
                                      "--finish", "the work does what the user's words ask", "--range", "HEAD~1..HEAD"], capture_output=True, text=True, timeout=1200)
            stop.set()
            path = os.path.join(run, "tmp", "review", "gemini.json")
            review = open(path).read() if os.path.exists(path) else ""
            reply = dict(is_error=not review, total_cost_usd=0, note=(p.stdout + p.stderr)[-300:])
            verdict = "FAIL" if (json.loads(review).get("findings") if review else None) else "PASS"
        else:
            model, effort, *prompt = config.split("-")
            reply = claude(box, PROMPTS[prompt[0]] if prompt else own_prompt(os.path.join(out, "plugin")), model, effort, cap,
                           "--permission-mode", "default", "--allowedTools", "Bash", "Read", "Write", "Edit", "--disallowedTools", *bench.DENY, "Agent")
            review = str(reply.get("result") or "")
            m = re.search(r"\b(PASS|FAIL)\b", review)
            verdict = m.group(1) if m else "?"
        seconds = round(time.time() - t0, 1)
        marks, extra = judge(box, info, review)
        cost = reply.get("total_cost_usd") or 0
        status = {d["id"]: d["status"] for d in marks["defects"]}
        meta = dict(case=name, level=info["level"], kind=info["kind"], config=config, rep=rep, seconds=seconds, cost=cost, judge_cost=extra,
                    error=bool(reply.get("is_error")), note=reply.get("note", reply.get("subtype")), verdict=verdict, models=list((reply.get("modelUsage") or {})),
                    found={d["id"]: status.get(d["id"], "missed") for d in info["defects"]}, others=marks["others"], review=review)
        with open(os.path.join(run, "meta.json"), "w") as f:
            json.dump(meta, f, ensure_ascii=False, indent=1)
        cost += extra
        return f"{name}-{config}-{rep}: {verdict} {seconds:.0f}s ${meta['cost']:.2f} {meta['found']} others {len(meta['others'])}{' ERROR' if meta['error'] else ''}"
    except Exception as e:
        return f"{name}-{config}-{rep}: BROKEN {type(e).__name__}: {str(e)[:300]}"
    finally:
        if os.path.exists(os.path.join(run, "claude.json")):
            os.remove(os.path.join(run, "claude.json"))
        budget.settle(cap + 0.5, cost)


def table(out):
    rows = list(bench.metas(out))
    print("| config | " + " | ".join(f"{level}: found" for level in LEVELS) + " | clean passed | other findings | USD mean | s mean | errors |\n|" + "---|" * 10)
    for config in sorted({r["config"] for r in rows}):
        rs = [r for r in rows if r["config"] == config]
        cells = []
        for level in LEVELS:
            marks = [s for r in rs if r["level"] == level for s in r["found"].values()]
            cells.append(f"{sum(s == 'finding' for s in marks)}/{len(marks)}")
        clean = [r for r in rs if not r["found"]]
        print(f"| {config} | " + " | ".join(cells) + f" | {sum(r['verdict'] == 'PASS' for r in clean)}/{len(clean)} | {sum(len(r['others']) for r in rs)} | "
              f"{statistics.mean(r['cost'] for r in rs):.2f} | {statistics.mean(r['seconds'] for r in rs):.0f} | {sum(r['error'] for r in rs)} |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--rev")
    ap.add_argument("--config", action="append", default=[])
    ap.add_argument("--prompt", action="append", default=[], metavar="NAME=FILE", help="use it as --config model-effort-NAME")
    ap.add_argument("--case", action="append", choices=NAMES)
    ap.add_argument("--reps", default="1")
    ap.add_argument("--run-cap", type=float, default=3)
    ap.add_argument("--total-cap", type=float, default=0)
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    for name, path in (p.split("=", 1) for p in a.prompt):
        with open(path) as f:
            PROMPTS[name] = f.read().strip()
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    if a.rev:
        bench.export(a.rev, os.path.join(out, "plugin"))
        budget = bench.Budget(a.total_cap)
        with ThreadPoolExecutor(a.jobs) as pool:
            jobs = [pool.submit(run_one, out, c, g, r, a.run_cap, budget) for r in a.reps.split(",") for c in a.case or NAMES for g in a.config]
            for j in jobs:
                print(j.result(), flush=True)
    table(out)


if __name__ == "__main__":
    sys.exit(main())
