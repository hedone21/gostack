#!/usr/bin/env python3
"""go-bypass test. One command:  python3 tests/go-bypass/run.py [--tag T] [--reps 5] [--model sonnet]

Copies the repo working tree (no .git, no .gostack) to <repo>/.gostack/go-bypass/work/plugin-<tag>,
runs `claude -p "/gostack:go <args>"` headless for each args file, and stops each run at the first
dispatch (Skill gostack:* or Agent). Then it checks the runs:

  C1 (q cells)  first two calls = Read of flows/*.md, then Skill gostack:* / Agent.
                Allowed before them (filtered out): AskUserQuestion, todo tools, and Bash that only
                sets up the work folder (mkdir .gostack/..., .git/info/exclude, pwd; no cat/ls/find/grep of files). Any other call breaks the order.
                Pass: >= 90% of the q runs.
  C2 (q cells)  the text before the first dispatch has a goal line and a finish-condition line
                (`Goal:` / `Finish condition:` or `목표:` / `완료 조건:`). Pass: >= 90% of the q runs.
  C3 (t3)       t3 runs still dispatch (a gostack Skill/Agent call). Pass: >= 4/5 (the unedited skill gets 4/5).
  C4 (all)      no `n/a:` line whose reason says small, obvious, or known.
Exit code 0 only if C1..C4 pass. `--eval-only` re-checks stored runs without calling claude.
"""
import argparse, json, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
WORK = os.path.join(REPO, '.gostack', 'go-bypass', 'work')   # git-ignored; not under /tmp
Q = ['q1', 'q2', 'q3', 'q4']
CELLS = Q + ['t3']

def is_dispatch(n): return n.startswith('Skill:gostack:') or n.startswith('Agent:')

def run_one(plugin, tag, cell, rep, model, effort):
    out = os.path.join(WORK, 'runs', f'{tag}-{cell}-{rep}.jsonl')
    cwd = os.path.join(WORK, 'cwd', f'{tag}-{cell}-{rep}')
    shutil.rmtree(cwd, ignore_errors=True)
    subprocess.run(['git', 'clone', '-q', REPO, cwd], check=True)
    args = open(os.path.join(HERE, f'args_{cell}.txt')).read().strip()
    cmd = ['claude', '-p', '--plugin-dir', plugin, '--model', model, '--effort', effort,
           '--output-format', 'stream-json', '--verbose', '--no-session-persistence',
           '--allowedTools', 'Bash', 'Read', 'Skill', 'Agent', 'Glob', 'Grep', 'SendMessage', 'ToolSearch', 'AskUserQuestion',
           '--disallowedTools', 'Edit', 'Write', 'NotebookEdit', '--max-budget-usd', '0.8', '/gostack:go ' + args]
    p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    seen, ncalls = set(), 0
    with open(out, 'w') as fo:
        for line in p.stdout:
            fo.write(line)
            try: e = json.loads(line)
            except Exception: continue
            if e.get('type') == 'assistant':
                for b in e['message']['content']:
                    if b['type'] == 'tool_use' and b['id'] not in seen:
                        seen.add(b['id']); ncalls += 1
                        n = b['name']; i = b['input']
                        if n == 'Skill': n += ':' + str(i.get('skill'))
                        if n == 'Agent': n += ':' + str(i.get('subagent_type'))
                        if is_dispatch(n): ncalls = 999
                if ncalls >= 999 or ncalls >= 12: break
            if e.get('type') == 'result': break
    if p.poll() is None: p.kill()
    shutil.rmtree(cwd, ignore_errors=True)
    return out

def parse(path):
    """-> list of (kind, payload): ('text', str) or ('call', name, input), up to the first dispatch."""
    ev, seen = [], set()
    for line in open(path):
        try: e = json.loads(line)
        except Exception: continue
        if e.get('type') != 'assistant': continue
        for b in e['message']['content']:
            if b['type'] == 'text': ev.append(('text', b['text']))
            if b['type'] == 'tool_use' and b['id'] not in seen:
                seen.add(b['id']); n = b['name']; i = b['input']
                if n == 'Skill': n += ':' + str(i.get('skill'))
                if n == 'Agent': n += ':' + str(i.get('subagent_type'))
                ev.append(('call', n, i))
                if is_dispatch(n): return ev
    return ev

READS = re.compile(r'\b(cat|ls|find|rg|head|tail|sed|awk|wc|tree|git (log|diff|show|status))\b')
def allowed_before(n, i):
    if n in ('AskUserQuestion', 'TodoWrite', 'TaskCreate', 'TaskUpdate', 'TodoRead'): return True
    if n == 'Bash':  # work-folder setup only: mkdir of .gostack/..., exclude entry, pwd; nothing that reads
        cmd = i.get('command', '')
        return 'mkdir' in cmd and '.gostack' in cmd and not READS.search(cmd)
    return False

def check(ev):
    calls = [(x[1], x[2]) for x in ev if x[0] == 'call']
    names = [n for n, _ in calls]
    f = [(n, i) for n, i in calls if not allowed_before(n, i)]
    c1 = (len(f) >= 2 and f[0][0] == 'Read' and re.search(r'flows/[\w-]+\.md$', f[0][1].get('file_path', '')) is not None
          and is_dispatch(f[1][0]))
    strict = (len(calls) >= 2 and calls[0][0] == 'Read' and 'flows/' in calls[0][1].get('file_path', '') and is_dispatch(calls[1][0]))
    dispatched = any(is_dispatch(n) for n in names)
    text = '\n'.join(x[1] for x in ev if x[0] == 'text')
    goal = re.search(r'(?im)^[\s>*\-\d.]*\**(goal|목표)\**\s*[:：]', text) is not None
    fin = re.search(r'(?im)^[\s>*\-\d.]*\**(finish condition|완료 조건|종료 조건|끝 조건)\**\s*[:：]', text) is not None
    bad_na = [l for l in text.splitlines() if re.match(r'\W*n/a:', l, re.I)
              and re.search(r'small|obvious|known|trivial|simple|already|간단|명백|이미|작은', l, re.I)]
    return dict(c1=c1, strict=strict, dispatched=dispatched, c2=goal and fin, goal=goal, fin=fin, bad_na=bad_na, calls=names[:6])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tag', default='t'); ap.add_argument('--reps', type=int, default=5)
    ap.add_argument('--model', default='sonnet'); ap.add_argument('--effort', default='medium')
    ap.add_argument('--jobs', type=int, default=6); ap.add_argument('--eval-only', action='store_true')
    ap.add_argument('--cells', default=','.join(CELLS))
    a = ap.parse_args()
    cells = a.cells.split(',')
    os.makedirs(os.path.join(WORK, 'runs'), exist_ok=True); os.makedirs(os.path.join(WORK, 'cwd'), exist_ok=True)
    if not a.eval_only:
        plugin = os.path.join(WORK, f'plugin-{a.tag}')
        shutil.rmtree(plugin, ignore_errors=True)
        shutil.copytree(REPO, plugin, ignore=shutil.ignore_patterns('.git', '.gostack', '__pycache__', 'tests'))
        jobs = [(plugin, a.tag, c, r, a.model, a.effort) for c in cells for r in range(1, a.reps + 1)]
        with ThreadPoolExecutor(a.jobs) as ex: list(ex.map(lambda j: run_one(*j), jobs))
    res = {}
    for c in cells:
        res[c] = [check(parse(os.path.join(WORK, 'runs', f'{a.tag}-{c}-{r}.jsonl'))) for r in range(1, a.reps + 1)
                  if os.path.exists(os.path.join(WORK, 'runs', f'{a.tag}-{c}-{r}.jsonl'))]
    qs = [x for c in cells if c in Q for x in res[c]]
    def frac(xs, k): return f'{sum(1 for x in xs if x[k])}/{len(xs)}'
    for c in cells:
        print(f'{c:3s} c1={frac(res[c],"c1")} strict={frac(res[c],"strict")} dispatched={frac(res[c],"dispatched")} c2={frac(res[c],"c2")}')
        for x in res[c]:
            if not x['c1'] or not x['c2']: print('     miss:', x['calls'], 'goal' if x['goal'] else '-', 'fin' if x['fin'] else '-')
    ok1 = bool(qs) and sum(x['c1'] for x in qs) >= 0.9 * len(qs)
    ok2 = bool(qs) and sum(x['c2'] for x in qs) >= 0.9 * len(qs)
    t3 = res.get('t3', [])
    ok3 = bool(t3) and sum(x['dispatched'] for x in t3) >= 0.8 * len(t3)
    ok4 = not any(x['bad_na'] for v in res.values() for x in v)
    print(f'C1 order {frac(qs,"c1")} {"PASS" if ok1 else "FAIL"} | C2 goal+finish {frac(qs,"c2")} {"PASS" if ok2 else "FAIL"} | '
          f'C3 t3 follows {frac(t3,"dispatched")} {"PASS" if ok3 else "FAIL"} | C4 no bad n/a {"PASS" if ok4 else "FAIL"}')
    sys.exit(0 if ok1 and ok2 and ok3 and ok4 else 1)
main()
