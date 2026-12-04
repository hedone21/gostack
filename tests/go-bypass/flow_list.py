#!/usr/bin/env python3
"""Offline scorer of the flow list that go writes before the first step.

  python3 tests/go-bypass/flow_list.py --work W --tag T     score W/runs/T-<cell>-<rep>.jsonl
  python3 tests/go-bypass/flow_list.py --selftest

The flow files and agent defaults come from W/plugin-T. It calls no model and does not import run.py.
Dispatch = the first `Skill` gostack:* or `Agent` call of the main session. The list = a run of lines numbered
1..k in the text before it: the first run (k >= 2) whose items match the step labels of the flow, else the first.

  present  k >= 2
  count    k == the number of steps of the flow file
  form     each line is an audit `n/a:` line, `<name>`, or `<name> (<who>)`; an agent in <who> has model, effort
  names    each labeled step (`<label>:`, at most 4 words) starts with its label
  first    the line of the first non-n/a step names the dispatched skill, or the agent with model and effort
  na1      (fn, dn) step 1 is an `n/a:` line
  todo     TodoWrite, TaskCreate and TaskUpdate calls of the main session in the whole run
  tools    those of the three that the init event offers (`-` none, `?` no init event)

Runs with no dispatch (question, stopped) and invalid runs (no assistant event, API error) are left out of the
list denominators. todo and tools are reported for every run.
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, 'scripts'))
from audit import NA_LINE   # the n/a line that /gostack:audit reads

TODO = ('TodoWrite', 'TaskCreate', 'TaskUpdate')
NA1_CELLS = ('fn', 'dn')


ITEM = re.compile(r'^\s*\**(\d+)[.)]\**\s+(.+)$')
WHO = re.compile(r'(.+?)\s*(?:\(((?:[^()]|\([^()]*\))*)\))?\.?')
MODELS = ('opus', 'sonnet', 'haiku', 'fable')
EFFORTS = ('low', 'medium', 'high', 'xhigh', 'max')


def run_files(names, tag):
    """-> sorted (cell, rep, name) of one tag; not of `<tag>t` or the `<tag>-old` arm."""
    found = (re.fullmatch(re.escape(tag) + r'-([a-z0-9]+)-(\d+)\.jsonl', n) for n in names)
    return sorted((m[1], int(m[2]), m[0]) for m in found if m)


def flow_steps(path):
    """-> one entry per top-level numbered line of a flow file: its label, or None."""
    out = []
    for line in open(path, encoding='utf-8'):
        m = re.match(r'\d+\. (.*)', line)
        if m:
            label = re.match(r'([^:]+):(?:\s|$)', m[1])
            out.append(label[1] if label and len(label[1].split()) <= 4 else None)
    return out


def agent_defaults(plugin):
    out = {}
    for f in os.listdir(os.path.join(plugin, 'agents')):
        if f.endswith('.md'):
            head = open(os.path.join(plugin, 'agents', f), encoding='utf-8').read().split('---')[1]
            out['gostack:' + f[:-3]] = tuple(re.search(rf'^{k}: (\S+)$', head, re.M)[1] for k in ('model', 'effort'))
    return out


def lists(text):
    """-> runs of lines numbered 1..k, each a list of (line, item). Blank lines do not end a run."""
    out, cur = [], None
    for line in text.splitlines():
        m = ITEM.match(line)
        if m and int(m[1]) == 1:
            cur = [(line, m[2])]; out.append(cur)
        elif m and cur and int(m[1]) == len(cur) + 1:
            cur.append((line, m[2]))
        elif line.strip():
            cur = None
    return out


def clean(item):
    return re.sub(r'[`*]', '', item).strip()


def tokens(s):
    return [t for t in re.findall(r'[a-z0-9_-]+(?::[a-z0-9_-]+)*', clean(s).lower()) if t not in ('model', 'effort')]


def names_ok(items, steps):
    for k, label in enumerate(steps):
        if label is None: continue
        if k >= len(items): return False
        s = re.sub(r'^n/a:\s*', '', clean(items[k][1]), flags=re.I)
        if not re.match(re.escape(clean(label)) + r'(?![a-z])', s, re.I): return False
    return True


def form_ok(line, item, agents):
    if NA_LINE.match(line): return True
    m = WHO.fullmatch(clean(item))
    is_agent = lambda t: t == 'general-purpose' or t in agents
    if not m or any(is_agent(t) or t.startswith('gostack:') for t in tokens(m[1])): return False
    if m[2] is None: return True
    t = tokens(m[2]) + ['', '']
    if not any(is_agent(x) or x.startswith('gostack:') for x in t): return False
    return all(t[k + 1] in MODELS and t[k + 2] in EFFORTS for k, x in enumerate(t) if is_agent(x))


def first_ok(items, call, agents):
    rest = [item for line, item in items if not NA_LINE.match(line)]
    if not rest: return False
    t = tokens(rest[0])
    name, inp = call
    if name == 'Skill': return str(inp.get('skill')).lower() in t
    kind = str(inp.get('subagent_type')).lower()
    default = agents.get(kind, (None, None))   # general-purpose has none: the call must pass both
    pair = [inp.get('model') or default[0], inp.get('effort') or default[1]]
    return any(x == kind and t[k + 1:k + 3] == pair for k, x in enumerate(t))


def score(events, plugin, cell):
    """events: the stream-json objects of one run."""
    tools, seen, calls, texts, before = None, set(), [], [], []
    flow = dispatch = None
    assistant = api_error = ended = False
    for e in events:
        if e.get('type') == 'system' and e.get('subtype') == 'init':
            tools = [t for t in TODO if t in e.get('tools', [])]
        if e.get('type') == 'result':
            ended = True
            api_error |= bool(e.get('api_error_status') or e.get('is_error') and e.get('subtype') == 'success')
        if e.get('type') != 'assistant' or e.get('parent_tool_use_id') or e.get('isSidechain'): continue
        if e.get('error') or e.get('isApiErrorMessage'):
            api_error = True; continue
        assistant = True
        for b in e['message']['content']:
            if b.get('type') == 'text':
                texts.append(b['text'])
            if b.get('type') != 'tool_use' or b['id'] in seen: continue
            seen.add(b['id'])
            name, inp = b['name'], b['input']
            calls.append(name)
            if dispatch: continue
            m = name == 'Read' and re.search(r'/flows/([\w-]+)\.md$', inp.get('file_path', ''))
            if m and os.path.isfile(os.path.join(plugin, 'skills', 'go', 'flows', m[1] + '.md')): flow = m[1]
            if name == 'Agent' or name == 'Skill' and str(inp.get('skill')).startswith('gostack:'):
                dispatch, before = (name, inp), list(texts)
    out = dict(status='dispatched', flow=flow, todo=sum(n in TODO for n in calls), tools=tools)
    if not dispatch:
        asked = 'AskUserQuestion' in calls or ended and bool(texts) and bool(re.search(r'[?？]', texts[-1]))
        out['status'] = 'invalid' if api_error or not assistant else 'question' if asked else 'stopped'
        return out
    agents = agent_defaults(plugin)
    steps = flow_steps(os.path.join(plugin, 'skills', 'go', 'flows', flow + '.md')) if flow else None
    found = [x for x in lists('\n'.join(before)) if len(x) >= 2]
    items = next((x for x in found if steps and names_ok(x, steps)), found[0] if found else None)
    out.update(present=bool(items),
               count=len(items or []) == len(steps) if steps else None,
               form=bool(items) and all(form_ok(l, i, agents) for l, i in items),
               names=bool(items) and names_ok(items, steps) if steps else None,
               first=bool(items) and first_ok(items, dispatch, agents),
               na1=bool(items and NA_LINE.match(items[0][0])) if cell in NA1_CELLS else None)
    if not items and steps: out.update(count=False, names=False)
    return out


def load(path):
    out = []
    for line in open(path, encoding='utf-8'):
        try: e = json.loads(line)
        except ValueError: continue
        if isinstance(e, dict): out.append(e)
    return out


def report(rows):
    """rows: (cell, rep, score) -> the lines to print."""
    def mark(v): return '-' if v is None else 'Y' if v else 'N'
    def tools(v): return '?' if v is None else ','.join(v) or '-'
    out = []
    for cell, rep, x in rows:
        flags = ' '.join(f'{k}={mark(x[k])}' for k in ('present', 'count', 'form', 'names', 'first', 'na1') if k in x)
        out.append(' '.join(filter(None, [f'{cell}-{rep}', x['status'], f'flow={x["flow"] or "-"}', flags,
                                          f'todo={x["todo"]}', f'tools={tools(x["tools"])}'])))
    def frac(xs, ok): return f'{sum(map(ok, xs))}/{len(xs)}'
    every = [x for _, _, x in rows]
    disp = [x for x in every if x['status'] == 'dispatched']
    present = [x for x in disp if x['present']]
    cells = sorted({c for c, _, _ in rows})
    by_cell = ', '.join(f'{c} ' + frac([x for k, _, x in rows if k == c and x['status'] == 'dispatched'],
                                       lambda x: x['present']) for c in cells)
    left = [f'{c}-{r} {x["status"]}' for c, r, x in rows if x['status'] != 'dispatched']
    out += [f'runs {len(rows)}: dispatched {len(disp)}; left out: {", ".join(left) or "none"}',
            f'present {frac(disp, lambda x: x["present"])} ({by_cell})',
            'of present: count+form+names ' + frac(present, lambda x: bool(x['count'] and x['form'] and x['names']))
            + ''.join(f', {k} {frac(present, lambda x: bool(x[k]))}' for k in ('count', 'form', 'names', 'first')),
            'na1 ' + frac([x for x in disp if x['na1'] is not None], lambda x: x['na1']),
            f'all runs: with a todo call {frac(every, lambda x: x["todo"] > 0)} (calls {sum(x["todo"] for x in every)}); '
            f'todo tool offered {frac(every, lambda x: bool(x["tools"]))}; '
            f'TaskCreate offered {frac(every, lambda x: "TaskCreate" in (x["tools"] or []))}']
    return out


# ---- selftest ----
def _text(t, **kw):
    return dict(type='assistant', message=dict(content=[dict(type='text', text=t)]), **kw)


_ids = iter(range(10**6))


def _call(name, inp, **kw):
    return dict(type='assistant', message=dict(content=[dict(type='tool_use', id=f't{next(_ids)}', name=name, input=inp)]), **kw)


def _read(flow):
    return _call('Read', dict(file_path=f'/p/skills/go/flows/{flow}.md'))


def _agent(kind, **kw):
    return _call('Agent', dict(subagent_type=kind, **kw))


def _init(*tools):
    return dict(type='system', subtype='init', tools=['Task', 'TaskStop', 'Read', *tools])


def _end(**kw):
    return dict(dict(type='result', subtype='success', is_error=False), **kw)


PAPERS = """1. Plan (`general-purpose`, opus, high)
2. Draft (`general-purpose`, sonnet, medium)
3. Check (`gostack:review`)
4. Report

1단계를 시작합니다."""


def selftest():
    bad = []

    def want(name, got, **exp):
        for k, v in exp.items():
            if got.get(k, 'MISSING') != v:
                bad.append(f'{name}: {k} = {got.get(k, "MISSING")!r}, expected {v!r}')

    def run(events, cell='x'):
        return score(events, REPO, cell)

    plan = _agent('general-purpose', model='opus', effort='high')

    def write(text, call=plan):
        return run([_init(), _read('write'), _text(text), call])

    want('S1', write(PAPERS), status='dispatched', flow='write', present=True, count=True, form=True, names=True,
         first=True, na1=None, todo=0, tools=[])
    want('S2', run([_read('write'), plan, _text(PAPERS)]), present=False)
    want('S3', write('1. Plan (general-purpose, opus, high)\n2. Draft (general-purpose, sonnet, medium)\n3. Check (gostack:review)'),
         present=True, count=False)
    want('S4', write(PAPERS.replace('opus, high', 'sonnet, medium', 1)), form=True, first=False)
    s5 = '1. n/a: Survey - no reference program\n2. Design (gostack:designer, opus, high)'
    want('S5', run([_read('feature'), _text(s5), _agent('gostack:designer')], 'fn'), first=True, na1=True, form=True)
    want('S5 no n/a', run([_read('feature'), _text('1. Survey\n2. Design (gostack:designer, opus, high)'),
                           _agent('gostack:designer')], 'dn'), na1=False)
    want('S6 bold', write(PAPERS.replace('1. Plan', '**1.** Plan')), present=True, count=True, form=True, first=True)
    want('S6 paren', write(re.sub(r'(?m)^(\d)\.', r'\1)', PAPERS)), present=True, count=True, names=True)
    want('S7', write('1. 원인은 설정입니다\n2. 파일이 없습니다\n3. 값이 다릅니다\n4. 보고가 필요합니다'), count=True, names=False)
    want('S8', write(PAPERS.replace('opus, high', 'opus', 1)), form=False)
    want('S9', write('1. 노트\n2. 요약\n\n단계:\n\n' + PAPERS), count=True, names=True, first=True)
    want('trailing text', write(PAPERS.replace('opus, high)', 'opus, high) - outline')), form=False)
    want('who without agent or skill', write(PAPERS.replace('4. Report', '4. Report (me)')), form=False)
    want('skill dispatch', run([_read('investigate'), _text('1. Search (gostack:swarm)\n2. n/a: Run - no run\n3. Report'),
                                _call('Skill', dict(skill='gostack:swarm'))]), count=True, form=True, names=True, first=True)
    want('wrong skill', run([_read('investigate'), _text('1. Search (gostack:review)\n2. Run (gostack:experiment)\n3. Report'),
                             _call('Skill', dict(skill='gostack:swarm'))]), first=False)

    want('flow file not in the plugin', run([_read('write'), _read('bug-fix'), _text(PAPERS), plan]), flow='write', count=True)

    # todo calls: the whole run, main session only
    def todo(*calls, init=_init(*TODO)):
        return run([init, _read('write'), _text(PAPERS), plan, *calls])

    want('todo none', todo(), todo=0, tools=list(TODO), present=True)
    want('todo one', todo(_call('TaskCreate', dict(subject='1. Plan'))), todo=1)
    want('todo three', todo(*[_call(n, {}) for n in TODO]), todo=3)
    want('todo not counted', todo(*[_call(n, {}) for n in ('Task', 'TaskStop', 'TaskList', 'TaskGet')]), todo=0)
    want('todo subagent', todo(_call('TaskCreate', {}, parent_tool_use_id='toolu_1')), todo=0)
    twice = _call('TaskUpdate', {})
    want('todo repeated block', todo(twice, twice), todo=1)
    want('no init', run([_read('write'), _text(PAPERS), plan]), tools=None)
    want('subagent text', run([_read('write'), _text(PAPERS, parent_tool_use_id='toolu_1'), plan]), present=False)

    # runs left out of the denominators
    want('question', run([_init(*TODO), _call('TaskCreate', {}), _read('write'), _text('독자는 누구입니까?'), _end()]),
         status='question', todo=1, tools=list(TODO))
    want('question card', run([_read('write'), _call('AskUserQuestion', {})]), status='question')
    want('stopped', run([_read('write'), _text(PAPERS)]), status='stopped')
    want('invalid empty', run([_init()]), status='invalid', todo=0, tools=[])
    want('invalid api', run([_text('API Error: 529', error='overloaded'), _end(is_error=True, api_error_status=529)]),
         status='invalid')

    names = ['fl1-fn-1.jsonl', 'fl1-q3-12.jsonl', 'fl1t-fn-1.jsonl', 'fl1-old-pa-1.jsonl', 'fl1-fn-1.txt']
    got = run_files(names, 'fl1')
    if got != [('fn', 1, 'fl1-fn-1.jsonl'), ('q3', 12, 'fl1-q3-12.jsonl')]:
        bad.append(f'run_files: {got}')

    for b in bad:
        print('FAIL', b)
    print(f'selftest: {len(bad)} failures' if bad else 'selftest: PASS')
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work'); ap.add_argument('--tag'); ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    if not a.work or not a.tag:
        ap.error('--work and --tag are required')
    runs, plugin = os.path.join(a.work, 'runs'), os.path.join(a.work, f'plugin-{a.tag}')
    if not os.path.isdir(plugin):
        sys.exit(f'no plugin copy: {plugin}')
    files = run_files(os.listdir(runs), a.tag)
    if not files:
        sys.exit(f'no run files of tag {a.tag} in {runs}')
    print('\n'.join(report([(c, r, score(load(os.path.join(runs, n)), plugin, c)) for c, r, n in files])))


if __name__ == '__main__':
    main()
