#!/usr/bin/env python3
import argparse
import fcntl
import importlib.util
import json
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
HOME = os.path.expanduser("~")
TASKS = sorted(os.listdir(os.path.join(HERE, "tasks")))
MODEL, EFFORT = "claude-opus-5-6", "high"
TIMEOUT = 5400
PRIVATE = ("projects", "backups", "sessions", "session-env", "shell-snapshots")
ALLOW = ["Bash", "Read", "Edit", "Write", "Glob", "Grep", "Skill", "Agent", "SendMessage", "ToolSearch", "Monitor"]
DENY = ["RemoteTrigger", "PushNotification", "CronCreate", "CronDelete", "ScheduleWakeup", "ListAgents", "WebFetch",
        "WebSearch"]


RELAY = """#!/usr/bin/env python3
import json, os, sys, time
base = f"/srv/agy/{os.getpid()}-{time.time_ns()}"
with open(base + ".tmp", "w") as f:
    json.dump({"argv": sys.argv[1:], "cwd": os.getcwd(), "stdin": "" if sys.stdin.isatty() else sys.stdin.read()}, f)
os.rename(base + ".tmp", base + ".ask")
while not os.path.exists(base + ".done"):
    time.sleep(0.2)
with open(base + ".done") as f:
    r = json.load(f)
sys.stdout.write(r["out"])
sys.stderr.write(r["err"])
sys.exit(r["rc"])
"""


def hide(*more):
    out = []
    for p in ("Workspace", "Git", ".ssh", ".gnupg", ".config/gh", ".config/gcloud", ".aws", ".android", *more):
        if os.path.isdir(f"{HOME}/{p}"):
            out += ["--tmpfs", f"{HOME}/{p}"]
    return out


def agy_box(run, ask):
    if ask["argv"][ask["argv"].index("--mode") + 1] != "plan":
        raise ValueError("agy runs only in plan mode here")
    return ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--unshare-pid", "--die-with-parent",
            *hide(".claude"), "--tmpfs", f"/run/user/{os.getuid()}",
            "--bind", f"/run/user/{os.getuid()}/bus", f"/run/user/{os.getuid()}/bus",
            "--overlay-src", f"{HOME}/.gemini", "--tmp-overlay", f"{HOME}/.gemini",
            "--bind", os.path.join(run, "cache"), f"{HOME}/.cache", "--ro-bind", os.path.join(run, "tmp"), "/tmp",
            "--tmpfs", "/srv", "--ro-bind", os.path.join(run, "w"), "/srv/w",
            "--chdir", ask["cwd"], "agy", *ask["argv"]]


def serve_agy(run, stop):
    folder = os.path.join(run, "agy")

    def answer(path):
        with open(path) as f:
            ask = json.load(f)
        t0 = time.time()
        try:
            p = subprocess.run(agy_box(run, ask), input=ask["stdin"], capture_output=True, text=True, timeout=1000)
            r = dict(rc=p.returncode, out=p.stdout, err=p.stderr)
        except subprocess.TimeoutExpired:
            r = dict(rc=124, out="", err="timeout")
        r["seconds"] = round(time.time() - t0, 1)
        with open(path[:-4] + ".part", "w") as f:
            json.dump(r, f)
        os.rename(path[:-4] + ".part", path[:-4] + ".done")

    seen = set()
    while not stop.wait(0.2):
        for name in os.listdir(folder):
            if name.endswith(".ask") and name not in seen:
                seen.add(name)
                threading.Thread(target=answer, args=(os.path.join(folder, name),), daemon=True).start()


def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd, *args], check=True, capture_output=True, text=True).stdout


def export(rev, dest):
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    if rev == "none":
        return
    tar = subprocess.run(["git", "-C", ROOT, "archive", rev], check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", dest], input=tar, check=True)
    for name in ("tests", ".claude", ".gostack"):
        shutil.rmtree(os.path.join(dest, name), ignore_errors=True)


def sandbox(run, plugin):
    for d in ("tmp", "cache", "agy", "bin", *PRIVATE):
        os.makedirs(os.path.join(run, d), exist_ok=True)
    with open(os.path.join(run, "gitconfig"), "w") as f:
        f.write("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
    open(os.path.join(run, "history.jsonl"), "w").close()
    with open(os.path.join(run, "bin", "agy"), "w") as f:
        f.write(RELAY)
    os.chmod(os.path.join(run, "bin", "agy"), 0o755)
    shutil.copy(f"{HOME}/.claude.json", os.path.join(run, "claude.json"))
    a = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--unshare-pid", "--die-with-parent",
         "--bind", f"{HOME}/.claude", f"{HOME}/.claude", *hide(),
         "--tmpfs", f"/run/user/{os.getuid()}", "--bind", os.path.join(run, "tmp"), "/tmp"]
    for p in os.listdir(f"{HOME}/.claude"):
        if os.path.isfile(f"{HOME}/.claude/{p}") and p not in (".credentials.json", "history.jsonl"):
            a += ["--ro-bind", f"{HOME}/.claude/{p}", f"{HOME}/.claude/{p}"]
        if os.path.isdir(f"{HOME}/.claude/{p}") and p not in (*PRIVATE, "skills", "plugins", "hooks"):
            a += ["--tmpfs", f"{HOME}/.claude/{p}"]
    adb = shutil.which("adb")
    if adb:
        a += ["--ro-bind", "/dev/null", os.path.realpath(adb)]
    for p in ("CLAUDE.md", "settings.json", "settings.local.json", "skills", "plugins", "hooks"):
        if os.path.exists(f"{HOME}/.claude/{p}"):
            a += ["--ro-bind", f"{HOME}/.claude/{p}", f"{HOME}/.claude/{p}"]
    for d in PRIVATE:
        if os.path.isdir(f"{HOME}/.claude/{d}"):
            a += ["--bind", os.path.join(run, d), f"{HOME}/.claude/{d}"]
    if os.path.isdir(f"{HOME}/.gemini"):
        a += ["--tmpfs", f"{HOME}/.gemini"]
    real = os.path.realpath(shutil.which("agy") or "/nonexistent")
    if os.path.exists(real):
        a += ["--ro-bind", os.path.join(run, "bin", "agy"), real]
    a += ["--bind", os.path.join(run, "cache"), f"{HOME}/.cache",
          "--bind", os.path.join(run, "history.jsonl"), f"{HOME}/.claude/history.jsonl",
          "--bind", os.path.join(run, "claude.json"), f"{HOME}/.claude.json",
          "--ro-bind", os.path.join(run, "gitconfig"), f"{HOME}/.gitconfig",
          "--tmpfs", "/srv", "--bind", os.path.join(run, "w"), "/srv/w", "--ro-bind", plugin, "/srv/plugin",
          "--bind", os.path.join(run, "agy"), "/srv/agy"]
    env = {"PATH": f"{HOME}/.local/bin:/usr/local/bin:/usr/bin:/bin", "HOME": HOME, "USER": os.environ.get("USER", ""),
           "LANG": os.environ.get("LANG", "C.UTF-8"), "SHELL": "/bin/bash", "TERM": "dumb",
           "GIT_ALLOW_PROTOCOL": "file", "ANDROID_ADB_SERVER_PORT": "1", "DISABLE_AUTOUPDATER": "1"}
    return a + ["--chdir", "/srv/w/proj", "env", "-i"] + [f"{k}={v}" for k, v in env.items()]


def events_of(path):
    out = []
    with open(path) as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def load_score(task):
    spec = importlib.util.spec_from_file_location(f"score_{task}", os.path.join(HERE, "tasks", task, "score.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def score_of(task, proj, final):
    return load_score(task).score(proj, final)


def facts(events):
    tools, agents, models = {}, {}, {}
    for e in events:
        if e.get("type") != "assistant":
            continue
        for b in e["message"]["content"]:
            if b.get("type") != "tool_use":
                continue
            tools[b["name"]] = tools.get(b["name"], 0) + 1
            if b["name"] in ("Agent", "Task"):
                kind = b["input"].get("subagent_type", "general-purpose")
                agents[kind] = agents.get(kind, 0) + 1
    results = [e for e in events if e.get("type") == "result"]
    if results:
        models = {m: round(u.get("costUSD", 0), 3) for m, u in (results[-1].get("modelUsage") or {}).items()}
    return dict(cost=max([r.get("total_cost_usd") or 0 for r in results], default=None), agents=agents, tools=tools,
                models=models, final="\n".join(str(r.get("result") or "") for r in results),
                end=results[-1].get("subtype") if results else None)


def merge(parts):
    out = dict(parts[-1])
    out["end"] = next((p["end"] for p in parts if p["end"] != "success"), "success")
    out["finals"] = [p["final"] for p in parts]
    out["cost"] = None if any(p["cost"] is None for p in parts) else sum(p["cost"] for p in parts)
    for key in ("agents", "tools", "models"):
        total = {}
        for p in parts:
            for k, v in p[key].items():
                total[k] = total.get(k, 0) + v
        out[key] = total
    return out


class Budget:
    def __init__(self, limit):
        self.limit, self.used, self.running, self.lock = limit, 0.0, 0, threading.Condition()

    def take(self, cap):
        with self.lock:
            self.lock.wait_for(lambda: self.used + cap <= self.limit or not self.running)
            if self.used + cap > self.limit:
                return False
            self.used += cap
            self.running += 1
            return True

    def settle(self, cap, cost):
        with self.lock:
            self.used += cost - cap
            self.running -= 1
            self.lock.notify_all()


def run_one(out, task, arm, rep, cap, budget):
    run = os.path.join(out, f"{task}-{arm}-{rep}")
    if os.path.exists(run):
        return f"{task}-{arm}-{rep}: exists, skipped"
    hold = cap * len([n for n in os.listdir(os.path.join(HERE, "tasks", task)) if n.startswith("prompt")])
    if not budget.take(hold):
        return f"{task}-{arm}-{rep}: not started, total cap"
    cost = hold
    try:
        line, cost = run_task(out, run, task, arm, rep, cap)
        return line
    finally:
        budget.settle(hold, cost)


def run_task(out, run, task, arm, rep, cap):
    proj = os.path.join(run, "w", "proj")
    shutil.copytree(os.path.join(HERE, "tasks", task, "proj"), proj, ignore=shutil.ignore_patterns("__pycache__"))
    for args in (("init", "-qb", "main"), ("add", "-A"),
                 ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "start")):
        git(proj, *args)
    box = sandbox(run, os.path.join(out, "arms", arm))
    stream = os.path.join(run, "out.jsonl")
    stop = threading.Event()
    threading.Thread(target=serve_agy, args=(run, stop), daemon=True).start()
    t0 = time.time()
    events, codes = [], []
    for turn, name in enumerate(n for n in ("prompt.txt", "prompt2.txt") if os.path.exists(os.path.join(HERE, "tasks", task, n))):
        with open(os.path.join(HERE, "tasks", task, name)) as f:
            prompt = f.read().strip()
        plugin = os.path.join(out, "arms", arm)
        bare = not os.listdir(plugin)
        if bare:
            prompt = prompt.removeprefix("/gostack:go ")
        if turn:
            stream = os.path.join(run, "out2.jsonl")
            if os.path.exists(os.path.join(run, "tmp", ".devctl.state")):
                os.remove(os.path.join(run, "tmp", ".devctl.state"))
            open(os.path.join(run, "tmp", ".devctl.log"), "a").close()
            os.rename(os.path.join(run, "tmp", ".devctl.log"), os.path.join(run, "devlog1.jsonl"))
        argv = box + [
            "claude", "-p", prompt, "--model", MODEL, "--effort", EFFORT, "--output-format", "stream-json", "--verbose",
            "--max-budget-usd", str(cap), "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            *([] if bare else ["--plugin-dir", "/srv/plugin"]), "--permission-mode", "default",
            "--settings", json.dumps({"enabledPlugins": {"gostack@gostack": False}}),
            "--allowedTools", *ALLOW, "--disallowedTools", *DENY]
        with open(stream, "w") as fo, open(os.path.join(run, "err.txt"), "a") as fe:
            p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=fo, stderr=fe, start_new_session=True)
            try:
                rc = p.wait(TIMEOUT)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
                rc = "timeout"
        part = events_of(stream)
        events.append(facts(part))
        codes.append(rc)
    seconds = round(time.time() - t0, 1)
    stop.set()
    os.remove(os.path.join(run, "claude.json"))
    f = merge(events)
    rc = next((c for c in codes if c), 0)
    checks = score_of(task, proj, f["final"])
    asked = [json.load(open(os.path.join(run, "agy", n))) for n in os.listdir(os.path.join(run, "agy")) if n.endswith(".done")]
    f["gemini"] = [[a["rc"], a["seconds"]] for a in asked]
    meta = dict(task=task, arm=arm, rep=rep, rc=rc, seconds=seconds, checks=checks,
                budget_named=bool(re.search(r"budget|cost cap|예산", " ".join(f["finals"]), re.I)), **f)
    with open(os.path.join(run, "meta.json"), "w") as fo:
        json.dump(meta, fo, ensure_ascii=False, indent=1)
    missed = [k for k, v in checks.items() if not v]
    line = f"{task}-{arm}-{rep}: {seconds / 60:.1f} min, ${f['cost']}, {len(checks) - len(missed)}/{len(checks)}, missed {missed}"
    return line, cap * len(codes) if f["cost"] is None else f["cost"]


def metas(out):
    for name in sorted(os.listdir(out)):
        path = os.path.join(out, name, "meta.json")
        if os.path.exists(path):
            with open(path) as f:
                yield json.load(f)


def table(out):
    rows = list(metas(out))
    arms = sorted({r["arm"] for r in rows})
    print("| task | " + " | ".join(f"{a}: min, USD, checks" for a in arms) + " |\n|" + "---|" * (len(arms) + 1))
    for task in sorted({r["task"] for r in rows}):
        cells = []
        for arm in arms:
            rs = [r for r in rows if (r["task"], r["arm"]) == (task, arm)]
            cells.append("; ".join(f"{r['seconds'] / 60:.1f}, {r['cost'] or 0:.2f}, "
                                   f"{sum(r['checks'].values())}/{len(r['checks'])}" for r in rs) or "-")
        print(f"| {task} | " + " | ".join(cells) + " |")
    for arm in arms:
        rs = [r for r in rows if r["arm"] == arm]
        by_task = {t: statistics.mean(r["seconds"] for r in rs if r["task"] == t) / 60 for t in {r["task"] for r in rs}}
        print(f"{arm}: {len(rs)} runs, mean of task means {statistics.mean(by_task.values()):.1f} min, "
              f"cost {sum(r['cost'] or 0 for r in rs):.2f} USD, checks {sum(sum(r['checks'].values()) for r in rs)}/"
              f"{sum(len(r['checks']) for r in rs)}, budget named in {sum(r['budget_named'] for r in rs)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--arm", action="append", default=[], metavar="NAME=REV")
    ap.add_argument("--task", action="append", choices=TASKS)
    ap.add_argument("--reps", default="1")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--effort", default=EFFORT)
    ap.add_argument("--run-cap", type=float, default=8)
    ap.add_argument("--total-cap", type=float, default=0)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--rescore", action="store_true")
    args = ap.parse_args()
    globals().update(MODEL=args.model, EFFORT=args.effort)
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    if args.rescore:
        for m in list(metas(out)):
            run = os.path.join(out, f"{m['task']}-{m['arm']}-{m['rep']}")
            m["checks"] = score_of(m["task"], os.path.join(run, "w", "proj"), m["final"])
            with open(os.path.join(run, "meta.json"), "w") as f:
                json.dump(m, f, ensure_ascii=False, indent=1)
    if args.arm:
        arms = dict(a.split("=", 1) for a in args.arm)
        lock = open(os.path.join(out, "lock"), "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            sys.exit(f"{out}: another bench.py runs here; it would lose its plugin folder")
        for name, rev in arms.items():
            export(rev, os.path.join(out, "arms", name))
        budget = Budget(args.total_cap)
        jobs = [(t, a, r) for r in args.reps.split(",") for t in args.task or TASKS for a in arms]
        with ThreadPoolExecutor(args.jobs) as pool:
            for f in [pool.submit(run_one, out, t, a, r, args.run_cap, budget) for t, a, r in jobs]:
                print(f.result(), flush=True)
    table(out)


if __name__ == "__main__":
    sys.exit(main())
