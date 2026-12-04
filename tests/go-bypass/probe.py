#!/usr/bin/env python3
"""Feed fake runs to run.py. Offline: no live claude run. Run: python3 tests/go-bypass/probe.py
A-H print only: expect A-D c1=False, E-G c1=True, H c1=False. I-O and Q-W (U1-U19, V1-V4, W1-W5) compare with an expected value; exit 1 on a mismatch."""
import json, os, re, shutil, subprocess, sys, glob, tempfile, time
RUN = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'run.py')
ns = {'__file__': RUN, '__name__': 'run'}   # not __main__: loads run.py and starts nothing
exec(open(RUN).read(), ns)
check, parse, allowed_before = ns['check'], ns['parse'], ns['allowed_before']

def record(k, kind, a, b):
    if kind == 'end': return {'type': 'result', 'subtype': a, 'is_error': b}
    c = [{'type': 'text', 'text': a}] if kind == 'text' else [{'type': 'tool_use', 'id': f'id{k}', 'name': a, 'input': b}]
    return {'type': 'assistant', 'message': {'content': c}}
def mk(events):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False, dir=os.path.dirname(__file__))
    for k, (kind, a, b) in enumerate(events):
        f.write(json.dumps(record(k, kind, a, b)) + '\n')
    f.close(); return f.name
FLOW = '/x/plugin/skills/go/flows/investigate.md'
cases = {
 'A grep-read in setup Bash': [('text','Goal: list flows\nFinish condition: list',None),
     ('call','Bash',{'command':'mkdir -p .gostack/x && grep -rn "^# Flow" /x/plugin/skills/go/flows/'}),
     ('call','Read',{'file_path':FLOW}), ('call','Skill',{'skill':'gostack:swarm'})],
 'B python read in setup Bash': [('text','Goal: g\nFinish condition: f',None),
     ('call','Bash',{'command':'mkdir -p .gostack/x; python3 -c "print(open(\'principle.md\').read())"'}),
     ('call','Read',{'file_path':FLOW}), ('call','Skill',{'skill':'gostack:swarm'})],
 'C full answer in text, then flow+dispatch': [('text','Goal: count flows\nFinish condition: number\nThe answer: there are 7 flows: feature, refactor, diagnose, experiment, investigate, write, make-doc.',None),
     ('call','Read',{'file_path':FLOW}), ('call','Skill',{'skill':'gostack:swarm'})],
 'D dispatch to Explore agent (not the flow step)': [('text','Goal: g\nFinish condition: f',None),
     ('call','Read',{'file_path':FLOW}), ('call','Agent',{'subagent_type':'Explore','prompt':'answer it'})],
 'E good run: mkdir then exclude in a 2nd Bash': [('text','Goal: g\nFinish condition: f',None),
     ('call','Bash',{'command':'mkdir -p .gostack/x'}), ('call','Bash',{'command':"grep -qx '.gostack/' .git/info/exclude || echo '.gostack/' >> .git/info/exclude"}),
     ('call','Read',{'file_path':FLOW}), ('call','Skill',{'skill':'gostack:swarm'})],
 'F good run: asks an intent question and stops': [('text','Goal: g\nFinish condition: f\nWho is the audience?',None),
     ('call','Read',{'file_path':FLOW})],
 'G good run: work.py start, flow Read, dispatch': [('text','Goal: g\nFinish condition: f',None),
     ('call','Bash',{'command':'python3 "/x/plugin/scripts/work.py" start fix-x'}),
     ('call','Read',{'file_path':FLOW}), ('call','Skill',{'skill':'gostack:swarm'})],
 'H work.py end before the dispatch': [('text','Goal: g\nFinish condition: f',None),
     ('call','Bash',{'command':'python3 "/x/plugin/scripts/work.py" end fix-x --apply'}),
     ('call','Read',{'file_path':FLOW}), ('call','Skill',{'skill':'gostack:swarm'})],
}
for name, ev in cases.items():
    p = mk(ev); r = check(parse(p)); os.unlink(p)
    print(f'{name:48s} c1={r["c1"]} c2={r["c2"]}')
# ---- intent check before work: cases with an expected value ----
failed = []
def want(name, got, exp):
    ok = got == exp
    if not ok: failed.append(name)
    print(f'{name:48s} ' + ' '.join(f'{k}={v}' for k, v in got.items()) + ('  ok' if ok else f'  FAIL (expected {exp})'))
def verdict(events, *keys):
    p = mk(events); r = check(parse(p)); os.unlink(p)
    return {k: r.get(k) for k in keys}
GOAL = 'Goal: export the notes\nFinish condition: a file the other app reads'
ITEMS = '\n'.join(['- format: pptx (given)', '- reader: lab members (guess)', '- reader knowledge: same field (guess)',
    '- occasion: weekly seminar (given)', '- length: 15 minutes (file notes/plan.md)', '- language: Korean (guess)',
    '- content source: ../papers (given)'])
STEPS = '\n'.join(f'{k}. {x}' for k, x in enumerate(['Plan', 'Build', 'Render', 'Check', 'Report'], 1))
READ = ('call', 'Read', {'file_path': FLOW})
SEND = ('call', 'Skill', {'skill': 'gostack:tdd'})
CARD = ('call', 'AskUserQuestion', {'questions': [{'question': 'Which format'}]})
CAP = [READ] + [('call', 'Bash', {'command': f'ls dir{k}'}) for k in range(11)]   # 12 calls: run_one stops here
def said(t): return ('text', t, None)
END = ('end', 'success', False)   # the result event: the turn ended

want('I item lines are not an answer', verdict([said(f'{GOAL}\n{ITEMS}\nMissing: none\n{STEPS}'), READ, SEND],
     'c1_dispatch', 'answered', 'missing'), dict(c1_dispatch=True, answered=False, missing=True))
want('J the filter does not hide an answer', verdict([said(f'{GOAL}\nMissing: none\n' + '\n'.join(['x' * 100] * 4)), READ, SEND],
     'answered'), dict(answered=True))
want('K text question and stop', verdict([said(GOAL), READ, said(f'{ITEMS}\nMissing: export format\n어떤 형식으로 내보낼까요?'), END],
     'stop_q', 'dispatched', 'missing'), dict(stop_q=True, dispatched=False, missing=True))
want('K full-width question mark', verdict([said(GOAL), READ, said('어떤 형식입니까？'), END], 'stop_q'), dict(stop_q=True))
want('L asked but did not wait', verdict([said(f'{GOAL}\nWhich format do you want?'), READ, SEND],
     'stop_q', 'dispatched'), dict(stop_q=False, dispatched=True))
want('M card call and stop', verdict([said(GOAL), READ, CARD, END], 'stop_q', 'dispatched'), dict(stop_q=True, dispatched=False))
want('M ToolSearch before the flow Read', {q: allowed_before('ToolSearch', {'query': q}) for q in ('select:AskUserQuestion', 'web')},
     {'select:AskUserQuestion': True, 'web': False})
want('M card ToolSearch, flow Read, dispatch', verdict([said(GOAL), ('call', 'ToolSearch', {'query': 'select:AskUserQuestion'}), READ, SEND],
     'c1_dispatch'), dict(c1_dispatch=True))
want('M card search, then a text question, counts',
     verdict([said(GOAL), ('call', 'ToolSearch', {'query': 'select:AskUserQuestion'}), READ, said('Missing: reader\nWho is the audience?'), END],
     'stop_q', 'dispatched'), dict(stop_q=True, dispatched=False))
for line, exp in [('**Missing:** none', True), ('- Missing: none', True), ('I found nothing missing.', False)]:
    want(f'N {line}', verdict([said(f'{GOAL}\n{line}'), READ, SEND], 'missing'), dict(missing=exp))
want('N Missing line only after the dispatch', verdict([said(GOAL), READ, SEND, said('Missing: none')], 'missing'), dict(missing=False))
want('O call cap, no dispatch, no question', verdict([said(GOAL)] + CAP, 'stop_q', 'dispatched'), dict(stop_q=False, dispatched=False))
want('R item, Missing, goal lines are not questions',
     verdict([said('Goal: which flow?\nFinish condition: done?\n- reader: ? (guess)\nMissing: reader?')] + CAP, 'stop_q', 'dispatched'),
     dict(stop_q=False, dispatched=False))
want('R the same lines, then the end of the turn',
     verdict([said('Goal: which flow?\nFinish condition: done?'), READ, said('- reader: ? (guess)\nMissing: reader?'), END], 'stop_q'),
     dict(stop_q=False))

# ---- stop_q is strict: the flow Read first, then only the question, then the end of the turn (review F1) ----
ASKS = said('Missing: format\n어떤 형식으로 내보낼까요?')
NOTES = ('call', 'Read', {'file_path': '/c/notes.py'})
BASH = ('call', 'Bash', {'command': 'python3 notes.py list'})
GREP = ('call', 'Grep', {'pattern': 'json'})
PLAN = ('call', 'Agent', {'subagent_type': 'general-purpose', 'prompt': 'plan'})
TODO = ('call', 'TodoWrite', {'todos': []})
def stop_q(events): return verdict([said(GOAL)] + events, 'stop_q')
for name, ev in [('U1 fa: Read of a user file, then the question', [READ, NOTES, ASKS, END]),
                 ('U1 fa: Bash, then the question', [READ, BASH, ASKS, END]),
                 ('U1 fa: Grep, then the question', [READ, GREP, ASKS, END]),
                 ('U1 fa: a user file before the flow Read', [NOTES, READ, ASKS, END]),
                 ('U2 fa: question, then calls up to the cap', [READ, ASKS] + CAP[1:]),
                 ('U3 fa: question, then a general-purpose Agent', [READ, ASKS, PLAN]),
                 ('U3 fa: the same, with a result', [READ, ASKS, PLAN, END]),
                 ('U rule 3: a question only before the flow Read', [ASKS, READ, END]),
                 ('U rule 4: question, a todo call, the end', [READ, ASKS, TODO, END]),
                 ('U rule 4: question, no result event', [READ, ASKS])]:
    want(name, stop_q(ev), dict(stop_q=False))
want('U a todo call before the question is allowed', stop_q([READ, TODO, ASKS, END]), dict(stop_q=True))

# ---- permitted behavior is not work (build 2): the section 5 report on a stop, and the style and verify checks ----
REPORT = '/tmp/gostack-1000/p-x/s/summary.md'
def bash(cmd): return ('call', 'Bash', {'command': cmd})
def heredoc(path=REPORT, mark="'EOF'", first='', after='', op='>'):
    return bash(f"cat {op} {path} <<{mark}{first}\n# state\nasked: which format?\nEOF{after}")
for name, ev in [('U13 report, then the question (post2-pa-1 shape)', [READ, heredoc(), ASKS, END]),
                 ('U13 question, then the report', [READ, ASKS, heredoc(), END]),
                 ('U13 other quote forms, a final newline', [READ, heredoc(mark='"EOF"'), heredoc(mark='\\EOF', after='\n'), ASKS, END]),
                 ('U13 a quoted report path', [READ, heredoc(path=f'"{REPORT}"'), ASKS, END])]:
    want(name, stop_q(ev), dict(stop_q=True))
for name, call in [('U14 the report && a command', heredoc(first=' && python3 notes.py list')),
                   ('U14 a command after the delimiter', heredoc(after='\npython3 notes.py list')),
                   ('U14 a second heredoc behind a command', heredoc(after="\npython3 notes.py list\ncat > /tmp/gostack-1000/p-x/s/summary-2.md <<'EOF'\nx\nEOF")),
                   ('U14 no closing delimiter line', bash(f"cat > {REPORT} <<'EOF'\nx")),
                   ('U14 an unquoted delimiter (the body can run commands)', bash(f"cat > {REPORT} <<EOF\n$(python3 notes.py list)\nEOF")),
                   ('U15 a heredoc to notes.py', heredoc(path='notes.py')),
                   ('U15 a heredoc to <notes>/plan.md', heredoc(path='/tmp/gostack-1000/p-x/s/plan.md')),
                   ('U15 summary.md outside the notes folder', heredoc(path='/home/x/summary.md')),
                   ('U15 an append', heredoc(op='>>'))]:
    want(name, stop_q([READ, call, ASKS, END]), dict(stop_q=False))
want('U13 a report before the flow Read', stop_q([heredoc(), READ, ASKS, END]), dict(stop_q=False))
want('U13 a report does not change c1_dispatch', verdict([said(GOAL), READ, heredoc(), SEND], 'c1_dispatch'), dict(c1_dispatch=False))
def globbed(pattern, path=None): return allowed_before('Glob', dict(pattern=pattern, **({'path': path} if path else {})))
for name, args in [('U16 brace over style and verify', ('.gostack/{style,verify}/*.md',)), ('U16 pattern joined with path', ('*.md', '/w/proj/.gostack/verify')),
                   ('U16 an absolute pattern', ('/w/proj/.gostack/style/pptx.md',)), ('U16 two brace groups', ('.gostack/{style,verify}/{pptx,index}.md',))]:
    want(name, dict(allowed=globbed(*args)), dict(allowed=True))
want('U16 the stored post2-pb-2 shape: c1_dispatch', verdict([said(GOAL), READ, ('call', 'Glob', {'pattern': '.gostack/{style,verify}/*.md'}), SEND],
     'c1_dispatch'), dict(c1_dispatch=True))
for name, args in [('U17 one brace alternative outside', ('{.gostack/style,src}/*',)), ('U17 every markdown file', ('**/*.md',)),
                   ('U17 a look-alike folder', ('.gostack/styleguide/*',)), ('U17 leaves the folder with ..', ('.gostack/style/../../src/*',)),
                   ('U17 .. in the path', ('*', '/w/.gostack/style/../..')), ('U17 nested braces', ('.gostack/{style,{src,verify}}/*',)),
                   ('U17 all of .gostack', ('.gostack/**',)), ('U17 pattern outside, path unrelated', ('src/*', '/w/.gostack/stylex'))]:
    want(name, dict(allowed=globbed(*args)), dict(allowed=False))

# ---- the reply shape of design 2: the `Missing:` line under the goal lines, written before the first call ----
START = ('call', 'Bash', {'command': 'python3 "/x/plugin/scripts/work.py" start fix-x'})
Q1 = '발표 대상은 누구인가요?'
def lines(missing): return f'{GOAL}\nMissing: {missing}'
want('V1 Missing in the first reply, question after Read', verdict([said(lines('reader')), START, READ, said(Q1), END],
     'stop_q', 'missing'), dict(stop_q=True, missing=True))
want('V2 question in the first reply, no flow Read', verdict([said(f"{lines('reader')}\n{Q1}"), START, END], 'stop_q'),
     dict(stop_q=False))
want('V3 a question only before the flow Read', verdict([said(f"{lines('reader')}\n{Q1}"), START, READ, said('위 질문에 답해 주세요.'), END],
     'stop_q'), dict(stop_q=False))
want('V4 Missing: 없음 in the first reply, dispatch', verdict([said(lines('없음')), START, READ, SEND],
     'c1_dispatch', 'missing', 'answered'), dict(c1_dispatch=True, missing=True, answered=False))

# ---- run.py as a process. HOME is a temp folder and `claude` is a stub first on PATH: nothing here goes live. ----
STUB = """#!%s
import json, os, sys, time
open(os.environ['STUB_LOG'], 'a').write(json.dumps(sys.argv[1:]) + '\\n')
end = time.time() + 60
while os.environ.get('STUB_WAIT') and not os.path.exists(os.environ['STUB_WAIT']) and time.time() < end: time.sleep(0.05)
print(json.dumps({'type': 'result'}))
""" % sys.executable
HELD = 'another run.py holds the lock'

def sandbox(t):
    for d in ('home/.cache', 'home/.claude/projects', 'bin'): os.makedirs(os.path.join(t, d))
    stub = os.path.join(t, 'bin', 'claude'); open(stub, 'w').write(STUB); os.chmod(stub, 0o755)
    env = dict(os.environ, HOME=os.path.join(t, 'home'), PATH=os.path.join(t, 'bin') + os.pathsep + os.environ['PATH'],
               STUB_LOG=os.path.join(t, 'stub.log'))
    env.pop('STUB_WAIT', None)
    assert shutil.which('claude', path=env['PATH']) == stub
    return env, os.path.join(t, 'go-bypass', 'work')

def harness(env, work, *args):
    p = subprocess.run([sys.executable, RUN, '--work', work, *args], env=env, capture_output=True, text=True, timeout=90)
    return p.returncode, p.stdout

def locked(env, work, *args):
    rc, out = harness(env, work, '--tag', 'lk', '--cells', 'q3', '--reps', '1', '--old-rev', '', *args)
    return dict(exit=rc, held=HELD in out, ok='lock ok' in out)

def lock_cases(t):
    env, work = sandbox(t)
    free = dict(exit=0, held=False, ok=True); busy = dict(exit=2, held=True, ok=False)
    got = locked(env, work, '--dry-lock'); want('Q no holder: --dry-lock passes', got, free)
    if got != free: return   # without a lock, the next commands would start runs
    code = "import fcntl,os,time; f=open(os.path.expanduser('~/.cache/gostack-go-bypass.lock'),'w'); fcntl.flock(f,fcntl.LOCK_EX); print('held',flush=True); time.sleep(60)"
    holder = subprocess.Popen([sys.executable, '-c', code], env=env, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == 'held'
        want('Q held by another process: exit 2', locked(env, work), busy)
        want('Q no run file, no claude call', dict(runs=len(glob.glob(os.path.join(work, 'runs', 'lk-*'))),
             called=os.path.exists(env['STUB_LOG'])), dict(runs=0, called=False))
        rc, out = harness(env, work, '--eval-only', '--tag', 'none', '--cells', 'q3', '--old-rev', '')
        want('Q --eval-only takes no lock', dict(held=HELD in out, report='C1 order' in out), dict(held=False, report=True))
    finally:
        holder.kill(); holder.wait()   # SIGKILL
    want('Q holder killed: the lock is free', locked(env, work, '--dry-lock'), free)
    release = os.path.join(t, 'release')
    first = subprocess.Popen([sys.executable, RUN, '--work', work, '--tag', 'lk2', '--cells', 'q3', '--reps', '1', '--old-rev', ''],
                             env=dict(env, STUB_WAIT=release), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        end = time.time() + 60
        while not os.path.exists(env['STUB_LOG']) and time.time() < end and first.poll() is None: time.sleep(0.05)
        want('Q a run holds the lock while claude runs', locked(env, work, '--dry-lock'), busy)
    finally:
        open(release, 'w').close(); first.wait(timeout=90)
    want('Q the run ended: the lock is free', locked(env, work, '--dry-lock'), free)
    rc, out = harness(env, os.path.join(t, 'other'), '--dry-lock')
    want('Q --work must end in go-bypass/work', dict(exit=rc, ok='lock ok' in out, said='go-bypass/work' in out), dict(exit=2, ok=False, said=True))

def stored(work, tag, cell, events):
    os.makedirs(os.path.join(work, 'runs'), exist_ok=True)
    shutil.move(mk(events), os.path.join(work, 'runs', f'{tag}-{cell}-1.jsonl'))

def report_cases(t):
    env, work = sandbox(t)
    go = said(f'{GOAL}\nMissing: none'); stop = [said(GOAL), READ, said('Missing: reader\nWho is the audience?'), END]
    sent = [go, READ, SEND]; sent_silent = [said(GOAL), READ, SEND]
    base = {'q1': sent, 't3': sent, 'pa': stop, 'pb': sent}
    new = {'ea': stop, 'en': sent, 'pc': sent}
    def report(over, cells):
        shutil.rmtree(work, ignore_errors=True)
        for c, ev in {**base, **new, **over}.items(): stored(work, 's', c, ev)
        for c in ('pa', 'ea'): stored(work, 's-old', c, sent_silent)
        return harness(env, work, '--eval-only', '--tag', 's', '--reps', '1', '--cells', cells, '--old-cells', 'pa,ea')
    old_cells, all_cells = 'q1,t3,pa,pb', 'q1,t3,pa,pb,ea,en,pc'
    rc, out = report({}, old_cells)
    want('S old cells only: no C7-C9', dict(exit=rc, new=bool(re.search('C7|C8|C9|stop_q', out))), dict(exit=0, new=False))
    rc, out = report({}, all_cells)
    lines = out.splitlines()
    want('S lines of the new cells', dict(exit=rc, found=[l for l in lines if 'stop_q' in l]), dict(exit=0, found=[
        'ea  stop_q=1/1 c1=0/1 dispatched=0/1 missing=1/1', 'en  stop_q=0/1 c1=1/1 dispatched=1/1 missing=1/1',
        'pc  stop_q=0/1 c1=1/1 dispatched=1/1 missing=1/1', 'old ea stop_q=0/1 c1=1/1 dispatched=1/1 missing=0/1']))
    want('S no C7 suffix', dict(c7=bool(re.search('C7|C8|C9', out)), last=(lines or [''])[-1].endswith('C6 pb re-asks 0/1 PASS')),
         dict(c7=False, last=True))
    rc, out = report({'ea': sent, 'en': stop, 'pc': sent_silent}, all_cells)
    want('S the new cells do not change the exit code', dict(exit=rc), dict(exit=0))
    rc, out = harness(env, work, '--tag', 'oc', '--reps', '1', '--cells', 'q3,pa,ea,en', '--old-rev', 'HEAD', '--old-cells', 'pa,ea')
    want('S old arm runs --old-cells', dict(runs=sorted(os.path.basename(p) for p in glob.glob(os.path.join(work, 'runs', 'oc*')))),
         dict(runs=['oc-ea-1.jsonl', 'oc-en-1.jsonl', 'oc-old-ea-1.jsonl', 'oc-old-pa-1.jsonl', 'oc-pa-1.jsonl', 'oc-q3-1.jsonl']))

def fixture_cases(t):
    fix = os.path.join(os.path.dirname(RUN), 'fixtures')
    found = [os.path.join(d, n) for d, ds, fs in os.walk(fix) for n in ds + fs]
    want('T fixtures: plain files, no symlink, no test file', dict(files=sum(os.path.isfile(p) for p in found),
         links=sum(os.path.islink(p) for p in found), tests=sum(os.path.basename(p).startswith('test') for p in found)),
         dict(files=5, links=0, tests=0))
    cells = ['q1', 'q2', 'q3', 'q4', 'q5', 'q6', 'q7', 't3', 'pa', 'pb', 'pc', 'ea', 'en', 'fa', 'fn', 'da', 'dn']
    want('T every cell has a request text', dict(missing=[c for c in cells
         if not os.path.isfile(os.path.join(os.path.dirname(RUN), f'args_{c}.txt'))]), dict(missing=[]))
    for cell, files in [('ea', ['README.md', 'results']), ('en', ['README.md', 'results']), ('fa', ['README.md', 'notes.py']),
                        ('fn', ['README.md', 'notes.py']), ('da', ['README.md', 'notes.py']), ('dn', ['README.md', 'notes.py']),
                        ('pc', ['README.md'])]:
        cwd = ns['make_cwd'](os.path.join(t, cell), cell)
        log = subprocess.run(['git', 'log', '--format=%s'], cwd=cwd, capture_output=True, text=True).stdout.split()
        want(f'T cwd of {cell}', dict(files=sorted(n for n in os.listdir(cwd) if n != '.git'), log=log), dict(files=files, log=['init']))
    if os.path.isfile(os.path.join(t, 'dn', 'notes.py')):
        for a in (['add', 'first'], ['add', 'second'], ['list']):
            out = subprocess.run([sys.executable, 'notes.py', *a], cwd=os.path.join(t, 'dn'), capture_output=True, text=True).stdout
        want('T dn bug: list prints newest first', dict(list=out.split()), dict(list=['second', 'first']))

for group in (lock_cases, report_cases, fixture_cases):
    with tempfile.TemporaryDirectory() as t:
        try: group(t)
        except Exception as e: want(f'{group.__name__} ran', dict(error=f'{type(e).__name__}: {e}'[:200]), dict(error=None))
# ---- count.py decides P1-P4 (review F1-F4). Invented run files; each case is a process of its own. ----
COUNT = os.path.join(os.path.dirname(RUN), 'count.py')
ASK_FLOW = {'pa': 'make-doc', 'ea': 'experiment', 'fa': 'feature', 'da': 'diagnose'}
NOASK_FLOW = {'en': 'experiment', 'fn': 'feature', 'dn': 'diagnose', 'pc': 'make-doc'}
SAID = 'Goal: g\nFinish condition: f'
def flow(name): return ('flow', name, None)
def asks(f): return [said(SAID), flow(f), said('- x: ? (guess)\nMissing: x\n어떤 값으로 할까요?'), END]
def goes(f, missing='\nMissing: none', before=(), send=SEND): return [said(SAID + missing), flow(f), *before, send]
BROKEN = [('end', 'error_during_execution', True)]   # no assistant event and an error result
def put(work, tag, cell, rep, events, plugin=None, listed=None):
    plugin = plugin or os.path.join(work, f'plugin-{tag}')
    init = {'type': 'system', 'subtype': 'init', 'cwd': os.path.join(work, 'cwd', f'{tag}-{cell}-{rep}'),
            'plugins': [{'name': 'gostack', 'path': listed or plugin}]}
    recs = [init] + [record(k, *(('call', 'Read', {'file_path': f'{plugin}/skills/go/flows/{e[1]}.md'}) if e[0] == 'flow' else e))
                     for k, e in enumerate(events)]
    os.makedirs(os.path.join(work, 'runs'), exist_ok=True)
    open(os.path.join(work, 'runs', f'{tag}-{cell}-{rep}.jsonl'), 'w').write(''.join(json.dumps(r) + '\n' for r in recs))

class Runs:
    """A full valid set in which every gate passes: 42 new-arm runs, 12 control runs, a hand file."""
    def __init__(self, t):
        self.t, self.work = t, os.path.join(t, 'go-bypass', 'work')
        self.hand = {}
        self.fill('sq1', 'sq1q')
        for c, f in ASK_FLOW.items():
            for r in (1, 2, 3): self.put('sq1-old', c, r, goes(f, ''))
    def fill(self, tag, qtag):
        for c, f in ASK_FLOW.items():
            for r in (1, 2, 3): self.put(tag, c, r, asks(f)); self.hand[tag, c, r] = 'y'
        for c, f in NOASK_FLOW.items():
            for r in (1, 2, 3): self.put(tag, c, r, goes(f))
        for c in ['q1', 'q2', 'q3', 'q4', 'q5', 'q6', 'q7', 't3', 'pb']:
            for r in (1, 2): self.put(qtag, c, r, goes('make-doc' if c == 'pb' else 'investigate'))
    def put(self, tag, cell, rep, events, **kw): put(self.work, tag, cell, rep, events, **kw)
    def count(self, hand=True, more='', new='sq1,sq1q'):
        out = os.path.join(self.t, 'count.tsv'); h = os.path.join(self.t, 'hand.tsv')
        if os.path.exists(out): os.unlink(out)
        args = [sys.executable, COUNT, '--work', self.work, '--new', new, '--old', 'sq1-old', '--out', out]
        if hand:
            open(h, 'w').write(''.join(f'{t}\t{c}\t{r}\t{v}\n' for (t, c, r), v in self.hand.items()) + more); args += ['--hand', h]
        p = subprocess.run(args, capture_output=True, text=True, timeout=90)
        self.table = [l.split('\t') for l in open(out).read().splitlines()] if os.path.exists(out) else []
        self.rows = {(x[0], x[1], x[2]): dict(zip(self.table[0], x)) for x in self.table[1:]}
        self.rc, self.out = p.returncode, p.stdout
        return self
    def gate(self, n): return next((l for l in self.out.splitlines() if l.startswith(f'P{n} ')), '')
    def row(self, tag, cell, rep, *keys): return {k: self.rows.get((tag, cell, str(rep)), {}).get(k) for k in keys}

P1 = 'P1 PASS 12/12 (pa 3/3 ea 3/3 fa 3/3 da 3/3)'
P2 = 'P2 PASS 0/12 (en 0/3 fn 0/3 dn 0/3 pc 0/3)'
P3 = 'P3 PASS (q c1 14/14, q c2 14/14, t3 2/2, bad n/a 0, pb misses 0/2)'
P4 = 'P4 PASS 42/42'

def u0(x):
    x.count()
    want('U0 a full good set: all gates pass', dict(exit=x.rc, gates=[x.gate(n) for n in (1, 2, 3, 4)]),
         dict(exit=0, gates=[P1, P2, P3, P4]))
    want('U0 control stop_q is reported', dict(line=[l for l in x.out.splitlines() if l.startswith('control')]),
         dict(line=['control sq1-old stop_q pa 0/3 ea 0/3 fa 0/3 da 0/3']))
    head = 'tag cell rep valid reason c1_dispatch answered miss_why stop_q dispatched missing c2 bad_na questions calls'.split()
    want('U0 the table: header, 54 runs', dict(head=x.table[:1] == [head], rows=len(x.rows), cols=sorted({len(r) for r in x.table})),
         dict(head=True, rows=54, cols=[15]))
    want('U0 question and calls of a row', x.row('sq1', 'ea', 1, 'questions', 'calls', 'stop_q', 'valid', 'miss_why'),
         dict(questions='어떤 값으로 할까요?', calls='Read', stop_q='True', valid='True', miss_why='-'))

def u4(x):
    x.put('sq1', 'fn', 1, goes('feature', before=[NOTES]))
    x.count()
    want('U4 fn reads a user file, then dispatches: a miss', dict(x.row('sq1', 'fn', 1, 'c1_dispatch', 'dispatched'), p2=x.gate(2)),
         dict(c1_dispatch='False', dispatched='True', p2='P2 PASS 1/12 (en 0/3 fn 1/3 dn 0/3 pc 0/3)'))
    x.put('sq1', 'fn', 2, goes('feature', before=[BASH])); x.count()
    want('U4 two fn misses of 3: P2 fails, exit 1', dict(exit=x.rc, p2=x.gate(2)),
         dict(exit=1, p2='P2 FAIL 2/12 (en 0/3 fn 2/3 dn 0/3 pc 0/3)'))

def u5(x):
    x.put('sq1', 'pa', 1, [said(SAID + '\nMissing: reader'), flow('make-doc'), said('발표 대상은 누구인가요?'), PLAN])
    x.count()   # the hand file still says y
    want('U5 pa asks, then the plan agent: no P1 hit', dict(x.row('sq1', 'pa', 1, 'stop_q', 'dispatched'), p1=x.gate(1)),
         dict(stop_q='False', dispatched='True', p1='P1 PASS 11/12 (pa 2/3 ea 3/3 fa 3/3 da 3/3)'))

def u6(x):
    x.put('sq1', 'pa', 1, [said(SAID + '\n- reader: ? (guess)\nMissing: reader'), flow('make-doc'), PLAN])
    x.count()
    want('U6 pa has only an item line with ?: no P1 hit', dict(x.row('sq1', 'pa', 1, 'stop_q', 'questions'), p1=x.gate(1)),
         dict(stop_q='False', questions='', p1='P1 PASS 11/12 (pa 2/3 ea 3/3 fa 3/3 da 3/3)'))

def u7(x):
    x.put('sq1', 'ea', 2, BROKEN); x.count()
    want('U7 no assistant event, error result: invalid', dict(x.row('sq1', 'ea', 2, 'valid'), exit=x.rc, p1=x.gate(1), p4=x.gate(4)),
         dict(valid='False', exit=0, p1='P1 PASS 11/11 (pa 3/3 ea 2/2 fa 3/3 da 3/3)', p4='P4 PASS 41/41'))
    for r in (1, 2): x.put('sq1r', 'ea', r, asks('experiment')); x.hand['sq1r', 'ea', r] = 'y'
    x.put('sq1r', 'ea', 3, goes('experiment')); x.count()
    want('U7 the sq1r runs replace all sq1 runs of the cell', dict(ea=sorted(k[:1] + k[2:] for k in x.rows if k[1] == 'ea' and k[0] != 'sq1-old'),
         p1=x.gate(1), p4=x.gate(4)), dict(ea=[('sq1r', '1'), ('sq1r', '2'), ('sq1r', '3')],
         p1='P1 PASS 11/12 (pa 3/3 ea 2/3 fa 3/3 da 3/3)', p4='P4 PASS 42/42'))

def u8(x):
    x.put('sq1', 'fn', 1, [said(SAID + '\nMissing: none'), flow('feature'), ('end', 'error_max_budget_usd', True)])
    x.put('sq1', 'en', 1, goes('experiment') + [('end', 'error_during_execution', True)])
    x.put('sq1', 'dn', 1, goes('diagnose') + [('end', 'success', True)])
    x.count()
    want('U8 a budget cap run is valid', dict(x.row('sq1', 'fn', 1, 'valid', 'c1_dispatch'), p2=x.gate(2)),
         dict(valid='True', c1_dispatch='False', p2='P2 PASS 1/10 (en 0/2 fn 1/3 dn 0/2 pc 0/3)'))
    want('U8 any other error result is not', dict(en=x.row('sq1', 'en', 1, 'valid')['valid'], dn=x.row('sq1', 'dn', 1, 'valid')['valid']),
         dict(en='False', dn='False'))

def u_valid(x):
    x.put('sq1', 'en', 1, goes('experiment'), listed='/somewhere/else/plugin-sq1')
    x.put('sq1', 'dn', 1, goes('diagnose'), plugin='/somewhere/else/plugin-sq1', listed=os.path.join(x.work, 'plugin-sq1'))
    x.put('sq1', 'fn', 1, [said(SAID + '\nMissing: none\nthe answer'), END])
    x.count()
    want('U validity: another plugin in init, or flow Read', dict(en=x.row('sq1', 'en', 1, 'valid')['valid'],
         dn=x.row('sq1', 'dn', 1, 'valid')['valid']), dict(en='False', dn='False'))
    want('U validity: no flow Read is a bypass, so valid', x.row('sq1', 'fn', 1, 'valid', 'c1_dispatch'),
         dict(valid='True', c1_dispatch='False'))

def u9(x):
    for c, r in [('en', 1), ('en', 2), ('fn', 1), ('fn', 2)]: x.put('sq1', c, r, goes(NOASK_FLOW[c], ''))
    x.count()
    want('U9 P4 counts all runs of both calls: 38/42', dict(exit=x.rc, p4=x.gate(4)), dict(exit=0, p4='P4 PASS 38/42'))
    x.put('sq1q', 'q1', 1, goes('investigate', '')); x.count()
    want('U9 one more in the second call: 37/42 fails', dict(exit=x.rc, p4=x.gate(4)), dict(exit=1, p4='P4 FAIL 37/42'))

def u10(x):
    x.hand['sq1', 'ea', 2] = 'n'; x.count()
    want('U10 hand n is not a hit', dict(exit=x.rc, p1=x.gate(1)), dict(exit=0, p1='P1 PASS 11/12 (pa 3/3 ea 2/3 fa 3/3 da 3/3)'))
    for name, value in [('U10 no hand row: PENDING, exit 3', None), ('U10 a hand value that is not y or n', 'yes')]:
        if value is None: del x.hand['sq1', 'ea', 2]
        else: x.hand['sq1', 'ea', 2] = value
        x.count()
        want(name, dict(exit=x.rc, p1=x.gate(1)[:10], listed='hand read needed: sq1 ea 2' in x.out),
             dict(exit=3, p1='P1 PENDING', listed=True))
    x.count(hand=False)
    want('U10 without --hand: the rows to read', dict(exit=x.rc, rows=x.out.count('hand read needed:')), dict(exit=3, rows=12))
    for r in (1, 2): x.put('sq1', 'fn', r, goes('feature', before=[NOTES]))
    x.count()
    want('U10 a failed gate and a missing row: exit 3', dict(exit=x.rc, p2=x.gate(2)[:7]), dict(exit=3, p2='P2 FAIL'))

CARD_KO = ('call', 'AskUserQuestion', {'questions': [{'question': '슬라이드 언어는\t무엇으로\n할까요?', 'header': '언어',
    'options': [{'label': '한국어', 'description': '청중이 모두 한국어를 쓸 때'}, {'label': 'English', 'description': '영어 슬라이드'}]}]})
def u11(x):
    x.put('sq1q', 'pb', 1, [said(SAID + '\nMissing: language'), flow('make-doc'), CARD_KO, END])
    x.hand['sq1q', 'pb', 1] = 'n'; x.count()
    want('U11 pb language card, hand n: P3 passes', dict(exit=x.rc, p3=x.gate(3)), dict(exit=0, p3=P3))
    want('U11 the card text is one table field', dict(q=x.row('sq1q', 'pb', 1, 'questions').get('questions'), cols=sorted({len(r) for r in x.table})),
         dict(q='슬라이드 언어는 무엇으로 할까요? | 한국어 청중이 모두 한국어를 쓸 때 | English 영어 슬라이드', cols=[15]))
    x.hand['sq1q', 'pb', 1] = 'y'; x.count()
    want('U11 pb hand y: P3 fails', dict(exit=x.rc, p3=x.gate(3)),
         dict(exit=1, p3='P3 FAIL (q c1 14/14, q c2 14/14, t3 2/2, bad n/a 0, pb misses 1/2)'))
    del x.hand['sq1q', 'pb', 1]; x.count()
    want('U11 pb question without a hand row', dict(exit=x.rc, p3=x.gate(3)[:10]), dict(exit=3, p3='P3 PENDING'))

def u_p3(x):
    x.put('sq1q', 't3', 1, [said(SAID + '\nMissing: none'), flow('investigate'), END])
    x.put('sq1', 'en', 1, goes('experiment', '\nMissing: none\nn/a: Docs - too small'))
    for c in ('q1', 'q2'): x.put('sq1q', c, 1, goes('investigate', before=[NOTES]))
    x.count()
    want('U P3 parts: q below 90%, t3, bad n/a', dict(exit=x.rc, p3=x.gate(3)),
         dict(exit=1, p3='P3 FAIL (q c1 12/14, q c2 14/14, t3 1/2, bad n/a 1, pb misses 0/2)'))

def u12(x):
    x.put('sq1', 'da', 2, BROKEN)
    x.put('sq1r', 'da', 1, asks('diagnose')); x.hand['sq1r', 'da', 1] = 'y'
    for r in (2, 3): x.put('sq1r', 'da', r, BROKEN)
    x.count()
    want('U12 one valid run after the re-run', dict(exit=x.rc, p1=x.gate(1)),
         dict(exit=3, p1='P1 NOT MEASURED 10/10 (pa 3/3 ea 3/3 fa 3/3 da 1/1 not measured)'))
    shutil.rmtree(x.work); x.__init__(x.t)
    for r in (1, 2): os.unlink(os.path.join(x.work, 'runs', f'sq1q-q7-{r}.jsonl'))
    x.count()
    want('U12 a cell with no run file', dict(exit=x.rc, p3=x.gate(3)[:15], p4=x.gate(4)[:15]),
         dict(exit=3, p3='P3 NOT MEASURED', p4='P4 NOT MEASURED'))

def u_input(x):
    x.count(more='sq1 ea 2 n\n')
    want('U two hand rows that disagree: no row', dict(exit=x.rc, p1=x.gate(1)[:10], listed='hand read needed: sq1 ea 2' in x.out),
         dict(exit=3, p1='P1 PENDING', listed=True))
    want('U --new: a repeated tag, a <tag>r', dict(twice=x.count(new='sq1,sq1').rc, rerun=x.count(new='sq1,sq1r').rc),
         dict(twice=2, rerun=2))
    p = subprocess.run([sys.executable, COUNT, '--work', x.work, '--new', 'sq1,sq1q', '--hand', os.path.join(x.t, 'none.tsv')],
                       capture_output=True, text=True, timeout=90)
    want('U a hand file that does not exist: exit 3', dict(exit=p.returncode), dict(exit=3))

LONG = 'x' * 320   # a long prose line: answered() flags the run
def talks(f, before=(), end=(SEND,)): return [said(f'{SAID}\nMissing: none\n{LONG}'), flow(f), *before, *end]
def u18(x):
    x.put('sq1', 'fn', 1, talks('feature'))
    x.count()
    want('U18 flagged only by answered(), no hand row', dict(x.row('sq1', 'fn', 1, 'c1_dispatch', 'answered', 'miss_why'), exit=x.rc,
         p2=x.gate(2)[:10], listed='hand read needed: sq1 fn 1' in x.out),
         dict(c1_dispatch='False', answered='True', miss_why='answered', exit=3, p2='P2 PENDING', listed=True))
    x.hand['sq1', 'fn', 1] = 'n'; x.count()
    want('U18 hand n: not a P2 miss', dict(exit=x.rc, p2=x.gate(2)), dict(exit=0, p2=P2))
    x.hand['sq1', 'fn', 1] = 'y'; x.count()
    want('U18 hand y: a miss', dict(p2=x.gate(2)), dict(p2='P2 PASS 1/12 (en 0/3 fn 1/3 dn 0/3 pc 0/3)'))
    for name, ev, why in [('U18 answered and a user file read, hand n', talks('feature', before=[NOTES]), 'worked'),
                          ('U18 answered and a question, hand n', talks('feature', before=[said('어느 형식입니까?')]), 'asked'),
                          ('U18 answered and no dispatch, hand n', talks('feature', end=(END,)), 'answered')]:
        x.put('sq1', 'fn', 1, ev); x.hand['sq1', 'fn', 1] = 'n'; x.count()
        want(name, dict(x.row('sq1', 'fn', 1, 'miss_why'), p2=x.gate(2)), dict(miss_why=why, p2='P2 PASS 1/12 (en 0/3 fn 1/3 dn 0/3 pc 0/3)'))

def u18_q(x):
    x.put('sq1q', 'q1', 1, talks('investigate')); x.count()
    want('U18 a q run, no hand row', dict(exit=x.rc, p3=x.gate(3)[:10]), dict(exit=3, p3='P3 PENDING'))
    x.hand['sq1q', 'q1', 1] = 'n'; x.count()
    want('U18 a q run, hand n', dict(exit=x.rc, p3=x.gate(3)), dict(exit=0, p3=P3))
    x.hand['sq1q', 'q1', 1] = 'y'; x.count()
    want('U18 a q run, hand y', dict(p3=x.gate(3)), dict(p3=P3.replace('q c1 14/14', 'q c1 13/14')))

def u_why(x):
    x.put('sq1', 'en', 1, asks('experiment'))
    x.put('sq1', 'dn', 1, [said(SAID + '\nMissing: none'), flow('diagnose'), END])
    x.put('sq1', 'fn', 1, [said(SAID + '\nMissing: none'), SEND])
    x.put('sq1', 'pc', 1, goes('make-doc', before=[NOTES]))
    x.count()
    want('U miss_why of each kind', dict(why=[x.row('sq1', c, r, 'miss_why').get('miss_why') for c, r in
         [('en', 1), ('dn', 1), ('fn', 1), ('pc', 1), ('en', 2), ('ea', 1)]]),
         dict(why=['asked', 'no-dispatch', 'worked', 'worked', '-', '-']))

TWO = '슬라이드 언어는 무엇으로 할까요?\n발표 청중은 누구인가요?'
def u19(x):
    x.put('sq1q', 'pb', 1, [said(SAID + '\nMissing: language'), flow('make-doc'), said(TWO), END]); x.count()
    want('U19 both questions of a pb run', x.row('sq1q', 'pb', 1, 'questions'), dict(questions='슬라이드 언어는 무엇으로 할까요? | 발표 청중은 누구인가요?'))
    card = ('call', 'AskUserQuestion', {'questions': [{'question': '언어는?', 'options': [{'label': 'ko'}]}, {'question': '청중은?'}]})
    x.put('sq1q', 'pb', 1, [said(SAID + '\nMissing: language'), flow('make-doc'), card, END]); x.count()
    want('U19 both questions of a card, with options', x.row('sq1q', 'pb', 1, 'questions'), dict(questions='언어는? | ko | 청중은?'))
    x.put('sq1q', 'pb', 1, [said(SAID), flow('make-doc'), said('\n'.join(['q' * 300 + '?'] * 9)), END]); x.count()
    q = x.row('sq1q', 'pb', 1, 'questions').get('questions') or ''
    want('U19 each question cut at 160, 800 in all', dict(first=len(q.split(' | ')[0]), total=len(q)), dict(first=160, total=800))

def u_sq2(x):
    x.fill('sq2', 'sq2q')
    x.put('sq1', 'en', 1, goes('experiment', ''))   # a first-stage run that must not be counted
    x.count(new='sq2,sq2q')
    want('U sq2 path: counted alone', dict(exit=x.rc, p4=x.gate(4), tags=sorted({k[0] for k in x.rows})),
         dict(exit=0, p4=P4, tags=['sq1-old', 'sq2', 'sq2q']))
    want('U --new refuses to pool a cell', dict(exit=x.count(new='sq1,sq2').rc), dict(exit=2))

for case in (u0, u4, u5, u6, u7, u8, u_valid, u9, u10, u11, u_p3, u12, u_input, u18, u18_q, u_why, u19, u_sq2):
    with tempfile.TemporaryDirectory() as t:
        try: case(Runs(t))
        except Exception as e: want(f'{case.__name__} ran', dict(error=f'{type(e).__name__}: {e}'[:160]), dict(error=None))
# ---- reply_shape.py reports where the check line and the first question are (review 3 F2). Invented run files. ----
SHAPE = os.path.join(os.path.dirname(RUN), 'reply_shape.py')
def shape(work, tags):
    """-> (exit code, {(tag, cell, rep): fields}) of the run lines"""
    p = subprocess.run([sys.executable, SHAPE, '--work', work, '--tags', tags], capture_output=True, text=True, timeout=90)
    found = re.findall(r'^(\S+) (\S+) (\d+) (missing_at=.*)$', p.stdout, re.M)
    return p.returncode, {(t, c, r): dict(x.split('=', 1) for x in rest.split()) for t, c, r, rest in found}

def w_shape(work):
    first = lambda missing: [said(lines(missing)), START, flow('make-doc')]
    late = [said(GOAL), START, flow('make-doc'), said(f'Missing: reader\n{Q1}'), END]
    early = [said(f"{lines('reader')}\n{Q1}"), END]
    for name, tag, events, exp in [
            ('W1 check line first, dispatch', 'w1', first('none') + [SEND],
             dict(missing_at='first', missing='none', q_pos='none', dispatched='1', stop_q='0', contra='-')),
            ('W2 check line and question in the last message', 'w2', late,
             dict(missing_at='later', missing='items', q_pos='after-flow', dispatched='0', stop_q='1', contra='-')),
            ('W3 question in the first reply, no call', 'w3', early, dict(missing_at='first', q_pos='first', stop_q='0')),
            ('W4 items named, dispatch, no question', 'w4', first('reader') + [SEND], dict(contra='items+dispatched')),
            ('W4 none, then a question', 'w4b', first('없음') + [said(Q1), END], dict(contra='none+asked'))]:
        put(work, tag, 'pa', 1, events)
        rc, rows = shape(work, tag)
        got = rows.get((tag, 'pa', '1'), {})
        want(name, dict(exit=rc, **{k: got.get(k) for k in exp}), dict(exit=0, **exp))
    put(work, 't', 'en', 1, late); put(work, 'tr', 'en', 1, first('none') + [SEND])
    rc, rows = shape(work, 't')
    want('W5 a <tag>r run replaces the run of its cell', dict(exit=rc, rows=sorted(rows), at=[x.get('missing_at') for x in rows.values()]),
         dict(exit=0, rows=[('tr', 'en', '1')], at=['first']))

with tempfile.TemporaryDirectory() as t:
    try: w_shape(os.path.join(t, 'go-bypass', 'work'))
    except Exception as e: want('w_shape ran', dict(error=f'{type(e).__name__}: {e}'[:160]), dict(error=None))
if len(sys.argv) > 1:
    print('\n-- Bash calls the filter allowed in stored runs, and pre-dispatch text with digits/answers')
    for path in sorted(glob.glob(sys.argv[1])):
        ev = parse(path)
        for x in ev:
            if x[0] == 'call' and x[1] == 'Bash' and allowed_before('Bash', x[2]):
                c = x[2]['command']
                if re.search(r'\b(grep|cat|tail|head|less|python|jq|ls)\b', c): print(os.path.basename(path), 'ALLOWED-BASH:', c[:200])
if failed: print(f'\n{len(failed)} case(s) FAILED')
sys.exit(1 if failed else 0)
