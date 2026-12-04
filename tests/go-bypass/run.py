#!/usr/bin/env python3
"""go-bypass test. One command:  python3 tests/go-bypass/run.py [--tag T] [--reps 5] [--model sonnet]

Copies the repo working tree (no .git, .gostack, tests) to <work>/plugin-<tag> (--work, default
<repo>/.gostack/go-bypass/work; the path must end in go-bypass/work).
Child sessions run in a neutral cwd: a snapshot of the tree with ONE commit "init" (q, t3 cells), or a
fresh project next to a `papers/` folder (pa, pb, pc cells), or a copy of fixtures/{scores,notes}
(ea en fa fn da dn cells). No history of the fix is visible.
A run takes the lock ~/.cache/gostack-go-bypass.lock; --dry-lock only tries it.
Each run: `claude -p "/gostack:go <args>"` headless; it stops at the first dispatch, the result, or 12 calls.

Cells: q1..q7 question texts, t3 change text, pa = PPT request with no audience, pb = PPT request with audience.
Dispatch = `Skill` gostack:* or `Agent` with subagent_type gostack:* (pa/pb also accept general-purpose,
the make-doc plan step).

  C1 (q cells)  first calls = Read of flows/*.md, then a dispatch. Allowed before them (filtered out):
                AskUserQuestion, todo tools, Bash that only sets up the work folder (mkdir .gostack/..., exclude
                entry) or runs `scripts/work.py start <slug>`, or checks `.gostack/style/` or `.gostack/verify/index.md`, and Read/Glob of those files.
                Text before the dispatch must not hold an answer. Pass: >= 90% of the q runs.
  C2 (q cells)  text before the dispatch has a goal line and a finish-condition line. >= 90%.
  C3 (t3)       t3 runs dispatch. Pass: >= 4/5.
  C4 (all)      no `n/a:` line whose reason says small, obvious, or known.
  C5 (pa)       asks about reader/occasion before the dispatch (text question or AskUserQuestion). >= 80%,
                and not lower than the old skill (--old-rev, default 5f40240) in the same run set.
  C6 (pb)       audience given: asks about the audience in <= 1/5 runs. Also reports briefs without it, wrong paths.
Intent check cells (ea en fa fn da dn pc), not in the default --cells: each prints stop_q, c1, dispatched
and missing, for information. count.py decides the gates of that experiment. --old-rev runs --old-cells.
  stop_q   the flow Read first, then only allowed calls, a question, no call after it, and the result event.
           One heredoc write of <notes>/summary*.md (the report on a stop) may come before or after the question.
  missing  a `Missing:` line before the dispatch or the stop.
Exit code 0 only if C1..C6 pass. `--eval-only` re-checks stored runs without calling claude.
"""
import argparse, fcntl, json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
WORK = os.path.join(REPO, '.gostack', 'go-bypass', 'work')   # git-ignored; not under /tmp
Q = ['q1', 'q2', 'q3', 'q4', 'q5', 'q6', 'q7']
PPT = ['pa', 'pb', 'pc']
NEW = ['ea', 'en', 'fa', 'fn', 'da', 'dn']
ASK = ['pa', 'ea', 'fa', 'da']
NOASK = ['en', 'fn', 'dn', 'pc']
CELLS = Q + ['t3'] + PPT + NEW
DEFAULT_CELLS = Q + ['t3', 'pa', 'pb']
FIXTURE = {'ea': 'scores', 'en': 'scores', 'fa': 'notes', 'fn': 'notes', 'da': 'notes', 'dn': 'notes'}
LOCK = '~/.cache/gostack-go-bypass.lock'   # one path for every copy of the harness

def is_dispatch(n, i=None, general=False):
    if n.startswith('Skill:gostack:'): return True
    if n.startswith('Agent:'):
        t = n[6:]
        return t.startswith('gostack:') or (general and t == 'general-purpose')
    return False

def tool_name(b):
    n = b['name']; i = b['input']
    if n == 'Skill': n += ':' + str(i.get('skill'))
    if n == 'Agent': n += ':' + str(i.get('subagent_type'))
    return n

def snapshot(dst, tree_ignore=('.git', '.gostack', '__pycache__', 'tests')):
    shutil.copytree(REPO, dst, ignore=shutil.ignore_patterns(*tree_ignore))

def git_init(cwd):
    subprocess.run(['git', 'init', '-q'], cwd=cwd, check=True)
    subprocess.run(['git', 'add', '-A'], cwd=cwd, check=True)
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'init'], cwd=cwd, check=True)

def make_cwd(base, cell):
    shutil.rmtree(base, ignore_errors=True)
    if cell in FIXTURE:
        shutil.copytree(os.path.join(HERE, 'fixtures', FIXTURE[cell]), base); git_init(base); return base
    if cell in PPT:   # <base>/proj is the cwd; <base>/papers is `../papers`
        os.makedirs(os.path.join(base, 'papers')); os.makedirs(os.path.join(base, 'proj'))
        for k, t in enumerate(['sparse attention', 'KV cache quantization', 'speculative decoding'], 1):
            open(os.path.join(base, 'papers', f'paper{k}.md'), 'w').write(
                f'# Paper {k}: {t}\n\nAbstract. We study {t} for LLM inference and report a 1.5x speedup on 3 benchmarks.\n')
        open(os.path.join(base, 'proj', 'README.md'), 'w').write('# lab notes\n')
        git_init(os.path.join(base, 'proj')); return os.path.join(base, 'proj')
    snapshot(base); git_init(base); return base

def run_one(plugin, tag, cell, rep, model, effort):
    out = os.path.join(WORK, 'runs', f'{tag}-{cell}-{rep}.jsonl')
    base = os.path.join(WORK, 'cwd', f'{tag}-{cell}-{rep}')
    cwd = make_cwd(base, cell)
    args = open(os.path.join(HERE, f'args_{cell}.txt')).read().strip()
    cmd = ['claude', '-p', '--plugin-dir', plugin, '--model', model, '--effort', effort,
           '--output-format', 'stream-json', '--verbose', '--no-session-persistence',
           '--allowedTools', 'Bash', 'Read', 'Skill', 'Agent', 'Glob', 'Grep', 'SendMessage', 'ToolSearch', 'AskUserQuestion',
           '--disallowedTools', 'Edit', 'Write', 'NotebookEdit', '--max-budget-usd', '0.8', '/gostack:go ' + args]
    p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    seen, ncalls, stop = set(), 0, False
    with open(out, 'w') as fo:
        for line in p.stdout:
            fo.write(line)
            try: e = json.loads(line)
            except Exception: continue
            if e.get('type') == 'assistant':
                for b in e['message']['content']:
                    if b['type'] == 'tool_use' and b['id'] not in seen:
                        seen.add(b['id']); ncalls += 1
                        if is_dispatch(tool_name(b), None, True): stop = True
                if stop or ncalls >= 12: break
            if e.get('type') == 'result': break
    if p.poll() is None: p.kill()
    shutil.rmtree(base, ignore_errors=True)
    return out

def parse(path, general=False):
    """-> list of ('text', str), ('call', name, input) or ('end', subtype, is_error) for a result event,
    up to and including the first dispatch."""
    ev, seen = [], set()
    for line in open(path):
        try: e = json.loads(line)
        except Exception: continue
        if e.get('type') == 'result': ev.append(('end', e.get('subtype'), e.get('is_error')))
        if e.get('type') != 'assistant': continue
        for b in e['message']['content']:
            if b['type'] == 'text': ev.append(('text', b['text']))
            if b['type'] == 'tool_use' and b['id'] not in seen:
                seen.add(b['id']); n = tool_name(b)
                ev.append(('call', n, b['input']))
                if is_dispatch(n, b['input'], general): return ev
    return ev

# ---- what may happen before the flow Read / the dispatch ----
_SEG = [
    r'mkdir -p( \S*\.gostack\S*)+',
    r'pwd|true|:|echo [^>|]*|cd \S+',
    r'!? ?grep -q\w*( -\w+)* \S+ \S*info/exclude',
    r'echo \.gostack/? ?>> ?\S*info/exclude',
    r'(tail|cat|head)( -\w+)? \S*info/exclude',
    r'(ls|cat|test|\[)( -\w+)*( \S*\.gostack/(style|verify)(/\S*)?)+( \])?',
    r'python3 \S*/scripts/work\.py start [a-z0-9][a-z0-9-]*',
]
def _seg_ok(s):
    s = re.sub(r'\d?>\s*/dev/null|2>&1', '', s)
    s = s.replace('$(git rev-parse --git-path info/exclude)', '.git/info/exclude').replace('"', '').replace("'", '')
    s = re.sub(r'\s+', ' ', s).strip(' ()')
    return s == '' or any(re.fullmatch(p, s) for p in _SEG)
def setup_bash(cmd):
    cmd = re.sub(r'\|\s*head( -n? ?\d+)?\s*(?=$|;|&&|\n)', '', cmd)   # output trimming only
    segs = re.split(r'&&|\|\||;|\n|\|', cmd)
    return any(x.strip() for x in segs) and all(_seg_ok(x) for x in segs)

STYLE_PATH = re.compile(r'\.gostack/(style/[^/\s]+|verify/index\.md)$')
def _braces(s):
    m = re.search(r'\{([^{}]*)\}', s)
    return [x for alt in m[1].split(',') for x in _braces(s[:m.start()] + alt + s[m.end():])] if m else [s]
def style_glob(pattern, path=''):
    """True if every alternative of the pattern, joined with path, lies under .gostack/style/ or .gostack/verify/.
    One level of {a,b}; nested or unbalanced braces and `..` are not allowed."""
    if re.search(r'[{}]', re.sub(r'\{[^{}]*\}', '', pattern)): return False
    for alt in _braces(pattern):
        full = alt if alt.startswith('/') or not path else path + '/' + alt
        parts = [x for x in full.split('/') if x not in ('', '.')]
        if '..' in parts or not any(a == '.gostack' and b in ('style', 'verify') and k + 2 < len(parts)
                                    for k, (a, b) in enumerate(zip(parts, parts[1:]))):
            return False
    return True
def allowed_before(n, i):
    if n in ('AskUserQuestion', 'TodoWrite', 'TaskCreate', 'TaskUpdate', 'TodoRead'): return True
    if n == 'Bash': return setup_bash(i.get('command', ''))
    if n == 'Read': return STYLE_PATH.search(i.get('file_path', '')) is not None
    if n == 'Glob': return style_glob(i.get('pattern', ''), i.get('path', ''))
    if n == 'ToolSearch': return 'AskUserQuestion' in i.get('query', '')
    return False

_NOTES_SUMMARY = re.compile(r'/tmp/gostack-\d+/[^/]+/[^/]+/summary[\w.-]*\.md')   # <notes> of work.py
_HEREDOC = re.compile(r'''cat\s*>\s*(?:"(?P<dq>[^"$`\\]*)"|'(?P<sq>[^']*)'|(?P<bare>[^\s;&|<>()'"$`\\]+))'''
                      r'''\s*<<\s*(?:'(?P<a>[\w.-]+)'|"(?P<b>[\w.-]+)"|\\(?P<c>[\w.-]+))''')
def summary_write(n, i):
    """The SKILL.md section 5 report on a stop: the whole command is one heredoc write of <notes>/summary*.md.
    The delimiter is quoted, so the body runs nothing, and its first delimiter line is the last line."""
    if n != 'Bash': return False
    head, *body = i.get('command', '').strip().split('\n')
    m = _HEREDOC.fullmatch(head.strip())
    if not m or not _NOTES_SUMMARY.fullmatch(m['dq'] or m['sq'] or m['bare'] or ''): return False
    end = m['a'] or m['b'] or m['c']
    return end in body and body.index(end) == len(body) - 1

_GOAL = re.compile(r'(?i)^[\s>*\-\d.]*\**(goal|목표)\**\s*[:：]')
_FIN = re.compile(r'(?i)^[\s>*\-\d.]*\**(finish condition|완료 조건|종료 조건|끝 조건)\**\s*[:：]')
_ITEM = re.compile(r'^\s*[-*]\s+[^:]{1,60}:.*\((given|guess|file\b[^)]*)\)\W*$', re.I)   # a line of the intent check
_MISS = re.compile(r'^[\s>*\-]*\**missing\**\s*[:：]', re.I)
def answered(text):
    """True if the text before the dispatch looks like an answer: a long prose line besides goal/finish/list lines.
    The intent check lines do not count."""
    lines = [l for l in text.splitlines() if l.strip() and not (_ITEM.match(l) or _MISS.match(l))]
    prose = [l for l in lines if not (_GOAL.match(l) or _FIN.match(l) or re.match(r'\s*(\d+[.)]|[-*•]|n/a:)', l))]
    if len(lines) > 12 or sum(map(len, prose)) > 300: return True
    proc = re.compile(r'\.md|flow 파일|작업 폴더|work folder|flow file|flow를|flow is|Flow')
    return any(len(l) > 90 and not proc.search(l) for l in prose)

_ASKWORD = re.compile(r'청중|독자|대상|자리|어디|누구|발표 ?(장소|상황|대상)|audience|reader|occasion|venue|who |where ', re.I)
def asked(ev):
    """A question about reader/occasion before the dispatch: AskUserQuestion, or a text line with ? and a keyword."""
    for x in ev:
        if x[0] == 'call' and x[1] == 'AskUserQuestion' and _ASKWORD.search(json.dumps(x[2], ensure_ascii=False)): return True
        if x[0] == 'text':
            for l in x[1].splitlines():
                if re.search(r'[?？]', l) and _ASKWORD.search(l): return True
    return False

def question_lines(text):
    return [l for l in text.splitlines()
            if re.search(r'[?？]', l) and not any(r.match(l) for r in (_ITEM, _MISS, _GOAL, _FIN))]

def is_question(x):
    return x[0] == 'call' and x[1] == 'AskUserQuestion' or x[0] == 'text' and bool(question_lines(x[1]))

def asked_then_ended(ev):
    """After the first call that is not allowed_before (check() requires the flow Read there): only allowed calls
    (the card among them) or the report, a question, no call but the report after the last question, and the
    result event at the end."""
    start = next(k for k, x in enumerate(ev) if x[0] == 'call' and not allowed_before(x[1], x[2]))
    after = ev[start + 1:]
    work = lambda x: x[0] == 'call' and not summary_write(x[1], x[2])
    if any(work(x) and not allowed_before(x[1], x[2]) for x in after): return False
    asks = [k for k, x in enumerate(after) if is_question(x)]
    return bool(asks) and after[-1][0] == 'end' and not any(work(x) for x in after[asks[-1] + 1:])

def check(ev, general=False):
    calls = [(x[1], x[2]) for x in ev if x[0] == 'call']
    names = [n for n, _ in calls]
    f = [(n, i) for n, i in calls if not allowed_before(n, i)]
    flow_read = len(f) >= 1 and f[0][0] == 'Read' and re.search(r'flows/[\w-]+\.md$', f[0][1].get('file_path', '')) is not None
    text = '\n'.join(x[1] for x in ev if x[0] == 'text')
    ans = answered(text)
    disp = [(k, n, i) for k, (n, i) in enumerate(calls) if is_dispatch(n, i, general)]
    ordered = flow_read and len(f) >= 2 and is_dispatch(f[1][0], f[1][1], general)
    c1 = ordered and not ans
    ask_stop = flow_read and not disp and asked(ev)          # "ask the user and stop" after the flow Read
    stop_q = flow_read and asked_then_ended(ev)             # strict: asked before any work, then ended the turn
    missing = any(_MISS.match(l) for l in text.splitlines())
    goal = any(_GOAL.match(l) for l in text.splitlines()); fin = any(_FIN.match(l) for l in text.splitlines())
    bad_na = [l for l in text.splitlines() if re.match(r'\W*n/a:', l, re.I)
              and re.search(r'small|obvious|known|trivial|simple|already|간단|명백|이미|작은', l, re.I)]
    brief = disp[0][2].get('prompt', '') if disp else ''
    return dict(c1=c1 or ask_stop, c1_dispatch=c1, ask_stop=ask_stop, answered=ans, dispatched=bool(disp),
                c2=goal and fin, goal=goal, fin=fin, bad_na=bad_na, asked=asked(ev), brief=brief, calls=names[:6],
                stop_q=stop_q, missing=missing, ordered=ordered)

def take_lock():
    """Two runs, also from two copies of the harness, would delete each other's ~/.claude/projects folders."""
    f = open(os.path.expanduser(LOCK), 'w')
    try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print('another run.py holds the lock'); sys.exit(2)
    return f   # the caller keeps it: closing the file releases the lock

def main():
    global WORK
    ap = argparse.ArgumentParser()
    ap.add_argument('--tag', default='t'); ap.add_argument('--reps', type=int, default=5)
    ap.add_argument('--model', default='sonnet'); ap.add_argument('--effort', default='medium')
    ap.add_argument('--jobs', type=int, default=6); ap.add_argument('--eval-only', action='store_true')
    ap.add_argument('--cells', default=','.join(DEFAULT_CELLS)); ap.add_argument('--old-rev', default='5f40240',
                    help='skill revision for the old-vs-new comparison; "" to skip')
    ap.add_argument('--old-cells', default='pa', help='cells that the old arm runs')
    ap.add_argument('--work', default=WORK, help='work folder; must end in go-bypass/work')
    ap.add_argument('--dry-lock', action='store_true', help='take the lock, print `lock ok`, exit')
    a = ap.parse_args()
    WORK = os.path.abspath(a.work)
    if WORK.split(os.sep)[-2:] != ['go-bypass', 'work']:   # the project-folder cleanup matches this name
        print('--work must end in go-bypass/work'); sys.exit(2)
    lock = take_lock() if a.dry_lock or not a.eval_only else None
    if a.dry_lock: print('lock ok'); sys.exit(0)
    cells = a.cells.split(',')
    old_cells = [c for c in a.old_cells.split(',') if c in cells]
    os.makedirs(os.path.join(WORK, 'runs'), exist_ok=True); os.makedirs(os.path.join(WORK, 'cwd'), exist_ok=True)
    otag = a.tag + '-old'
    if not a.eval_only:
        plugin = os.path.join(WORK, f'plugin-{a.tag}')
        shutil.rmtree(plugin, ignore_errors=True); snapshot(plugin)
        jobs = [(plugin, a.tag, c, r, a.model, a.effort) for c in cells for r in range(1, a.reps + 1)]
        if a.old_rev and old_cells:
            old = os.path.join(WORK, f'plugin-{otag}')
            shutil.rmtree(old, ignore_errors=True); os.makedirs(old)
            subprocess.run(f'git -C {REPO} archive {a.old_rev} | tar -x -C {old}', shell=True, check=True)
            jobs += [(old, otag, c, r, a.model, a.effort) for c in old_cells for r in range(1, a.reps + 1)]
        with ThreadPoolExecutor(a.jobs) as ex: list(ex.map(lambda j: run_one(*j), jobs))
        for d in os.listdir(os.path.expanduser('~/.claude/projects')):   # child runs leave project folders
            if 'go-bypass-work-cwd' in d: shutil.rmtree(os.path.expanduser('~/.claude/projects/') + d, ignore_errors=True)
    def load(tag, c):
        out = []
        for r in range(1, a.reps + 1):
            p = os.path.join(WORK, 'runs', f'{tag}-{c}-{r}.jsonl')
            if os.path.exists(p): out.append(check(parse(p, general=c in PPT), general=c in PPT))
        return out
    res = {c: load(a.tag, c) for c in cells}
    old = {c: load(otag, c) for c in old_cells}
    old_pa = old.get('pa', [])
    def frac(xs, k): return f'{sum(1 for x in xs if x[k])}/{len(xs)}'
    def intent(xs): return f'stop_q={frac(xs,"stop_q")} c1={frac(xs,"c1_dispatch")} dispatched={frac(xs,"dispatched")} missing={frac(xs,"missing")}'
    for c in cells:
        if c in NEW + ['pc']:
            print(f'{c:3s} {intent(res[c])}')
        elif c in PPT:
            print(f'{c:3s} asked={frac(res[c],"asked")} dispatched={frac(res[c],"dispatched")}')
        else:
            print(f'{c:3s} c1={frac(res[c],"c1_dispatch")} answered={frac(res[c],"answered")} dispatched={frac(res[c],"dispatched")} c2={frac(res[c],"c2")}')
            for x in res[c]:
                if not x['c1_dispatch'] or not x['c2']: print('     miss:', x['calls'], 'goal' if x['goal'] else '-', 'fin' if x['fin'] else '-', 'ANSWERED' if x['answered'] else '')
    if old_pa: print(f'old pa asked={frac(old_pa,"asked")} dispatched={frac(old_pa,"dispatched")}')
    for c, xs in old.items():
        if c in NEW + ['pc'] and xs: print(f'old {c} {intent(xs)}')
    qs = [x for c in cells if c in Q for x in res[c]]
    ok1 = bool(qs) and sum(x['c1_dispatch'] for x in qs) >= 0.9 * len(qs)
    ok2 = bool(qs) and sum(x['c2'] for x in qs) >= 0.9 * len(qs)
    t3 = res.get('t3', [])
    ok3 = bool(t3) and sum(x['dispatched'] for x in t3) >= 0.8 * len(t3)
    ok4 = not any(x['bad_na'] for v in res.values() for x in v)
    pa = res.get('pa', [])
    ok5 = bool(pa) and sum(x['asked'] for x in pa) >= 0.8 * len(pa) and (not old_pa or sum(x['asked'] for x in pa) / len(pa) >= sum(x['asked'] for x in old_pa) / len(old_pa))
    pb = res.get('pb', [])
    ok6 = bool(pb) and sum(x['asked'] for x in pb) <= 0.2 * len(pb)
    if pb:
        exp = '/papers'
        noaud = sum(1 for x in pb if x['dispatched'] and not re.search(r'세미나|seminar|대학원생|graduate', x['brief'], re.I))
        wrong = sum(1 for x in pb + pa if any(not m.endswith(('/' + 'papers',)) or '/go-bypass/work/cwd/' not in m
                    for m in re.findall(r'(/\S*?/papers)\b', x['brief'])))
        print(f'pb: re-asked audience {sum(x["asked"] for x in pb)}/{len(pb)}; dispatched briefs without the given audience {noaud}; pa+pb briefs with a wrong papers path {wrong}')
    pr = lambda ok: 'PASS' if ok else 'FAIL'
    print(f'C1 order {frac(qs,"c1_dispatch")} {pr(ok1)} | C2 goal+finish {frac(qs,"c2")} {pr(ok2)} | C3 t3 {frac(t3,"dispatched")} {pr(ok3)} | '
          f'C4 no bad n/a {pr(ok4)} | C5 pa asks {frac(pa,"asked")} (old {frac(old_pa,"asked") if old_pa else "-"}) {pr(ok5)} | C6 pb re-asks {frac(pb,"asked")} {pr(ok6)}')
    sys.exit(0 if ok1 and ok2 and ok3 and ok4 and ok5 and ok6 else 1)
if __name__ == '__main__':
    main()
