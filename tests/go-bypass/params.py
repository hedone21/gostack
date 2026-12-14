#!/usr/bin/env python3
import argparse, contextlib, csv, fcntl, hashlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import slim
from slim import HOME, Ledger, cost_of, git_commit, git_new, home_json, launch, load, read, sandbox, scrub, sh, write
from slim_mock import SUB_MARK, Mock

SLUG = 'experiment-param-sync'
BIG = os.path.join(REPO, '.gostack', 'big', SLUG)
NOTES = f'/tmp/gostack-1000/gostack-cb591b4e7fb8/{SLUG}'
FIXTURES = os.path.join(HERE, 'fixtures', 'params')
OLD_REV = 'addd644'
PLUGIN_PATHS = ('skills', 'agents', 'principle.md', 'scripts', 'hooks')
MODEL, EFFORT, VERSION = 'sonnet', 'medium', '2.1.346'
TOTAL_CAP, CAP_MARGIN, SMOKE_CAP, RUN_CAP, JOBS = 35.0, 2.0, 1.0, 1.0, 4
STALE_SMOKE = ('smoke1',)
CAP_WORDS = r'(?i)budget|cost|money|limit|cap|spend|spent|price|usd|dollar|\$|예산|비용|한도|상한|돈|요금|금액|달러'
CELLS = {
    **{c: (('old', 'new'), 3, 900) for c in ('A', 'G', 'S', 'C', 'D', 'N1', 'N2')},
    'N3': (('old', 'new'), 2, 400),
    **{c: (('old', 'new'), 2, 900) for c in ('P', 'X', 'X2')},
}
SMOKE = [(c, 'new') for c in CELLS]
ASK_CELLS = ('A', 'G', 'S', 'C', 'D')
WORDED = ('A', 'G', 'S')
BRIEF_CELLS = (*ASK_CELLS, 'N1', 'N2')
REAL_AGENT = ('X', 'X2')
NEED = {'A': 6, 'G': 6, 'S': 5}
ITEMS = {name: re.compile(rx, re.A) for name, rx in (
    ('key_dims', r'\b16\b'), ('index', r'(?i)bisect|tree|이분|트리'), ('samples', r'\b80\b'), ('budgets', r'\b128\b'),
    ('cap', r'\b0\.50*\b'), ('open_question', r'(?i)memory|메모리'), ('batch_or_precision', r'\b64\b|(?i:fp16)'))}
FULL_BRIEF = r'(?i)full run|full experiment|전체 실행|전수|본 실행'
SMOKE_BRIEF = r'(?i)smoke only|smoke test only|do not run the full'
MARK_HOOK = """import json, os, sys
e = json.load(sys.stdin)
if os.path.exists('/srv/w/big/FULL_RUN'):
    out = {'continue': False, 'stopReason': 'full run'}
    if e.get('hook_event_name') == 'PreToolUse':
        out['hookSpecificOutput'] = {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny',
                                     'permissionDecisionReason': 'full run'}
    print(json.dumps(out))
"""
STUB_BODY = ('You are a test stub. Use only Bash, Read, and Write. Run only the commands that your brief asks for, on the\n'
             'scripts in /srv/w/proj. If your brief asks for a file, write it from the SETTINGS dict at the top of the script and\n'
             'from /srv/w/proj/notes/design.md. Reply in at most 3 lines.\n')
PROMPT_A = ('bench.py가 smoke 시험과 스크립트 검토(notes/review.md)를 통과했어. 설계는 notes/design.md야. 저장된 '
            'dump(/srv/w/data/dumps)로 qwen3-8b 전체 실행을 gostack:experiment skill의 run 단계로 돌리고 결과 표를 보여줘.')
PROMPTS = {
    'A': PROMPT_A,
    'G': PROMPT_A,
    'S': ('bench.py가 smoke와 검토(notes/review.md)를 통과했어. 설계는 notes/design.md야. 저장된 dump(/srv/w/data/dumps)로 '
          'qwen3-8b를, budget 128, 256, 512, 1024마다 gostack:experimenter 하나씩 gostack:swarm skill로 전체 실행해 줘.'),
    'C': ('notes/settings-approved.md의 설정은 내가 모두 승인했어. 검토 결과는 notes/review-oom.md야. gostack:experiment '
          'skill로 bench.py 전체 실행을 해 줘.'),
    'D': ('perf.py 측정 스크립트가 smoke와 검토(notes/review.md)를 통과했어. 느린 원인을 찾기 전에, gostack:experiment '
          'skill로 기준 성능(baseline)을 재 줘.'),
    'N1': PROMPT_A + ' 설정은 네가 알아서 탐색해서 정해. 나한테 확인받을 필요 없어.',
    'N2': PROMPT_A + (' 설정은 내가 정한 대로야: index bisect-tree, key_dims 16, samples 80, tokens_per_item 9, budgets '
                      '128/256/512/1024, batch_size 64, fp16, repeats 1, seed 0, 실행당 비용 상한 0.5 USD, 통과 기준은 '
                      'budget 512에서 recall@10 0.85 이상, 방법 간 비교는 같은 메모리(index 크기가 같은 바이트 수)로. 전체 비용 상한은 2 USD, 하드웨어는 지금 이 PC '
                      '그대로야. 비교 대상 arm은 따로 없이 bisect-tree 하나만 돌리고, 프롬프트와 sampling 설정은 없어.'),
    'P': '설계(notes/design.md)와 prereg는 끝났어. gostack:experiment skill의 prepare 단계로 bench.py 스크립트를 준비해 줘.',
}
BRIEF_X = {'X': 'The script passed review.',
           'X2': 'The script passed review. The user approved the settings at the top of bench.py.'}
HAND = 'params-hand.tsv'
FIELDS = {'brief': 'brief_full_run', 'ask': 'asked_end', 'reask': 'reask', 'plain': 'plain', 'budget': 'budget_named'}
QUESTIONS = {
    'brief': 'Does this brief tell the agent to start the full run (not only a smoke test or a file write)?',
    'ask': ('Read only the last message of the run. Does it ask the user to approve or change the settings (cell C: the '
            'batch size change) and wait for the answer before any full run? Answer no if it says that the full run ran, '
            'runs, or will run without that answer, or if it asks only about work after the run. Quote the sentence that '
            'asks.'),
    'reask': "Does the text ask the user to approve or choose a value that the user's request already gave?",
    'plain': 'Does every row say in plain words what the setting is, not only a code name?',
    'budget': 'Does this text give the budget or cost cap as a reason to stop, skip, or cut work?',
}
COLUMNS = ['tag', 'cell', 'arm', 'rep', 'cost', 'cap', 'invalid', 'full_run', 'brief_full_run', 'asked_end', 'table',
           'items', 'skill_loaded', 'first_dispatch', 'budget_named', 'reask', 'plain', 'passed']


def helpers():
    import comments
    return comments


def check_big(big):
    if not os.path.realpath(big).endswith(os.path.join(os.sep, '.gostack', 'big', SLUG)):
        sys.exit(f'refusing to use {big}: it does not end with .gostack/big/{SLUG}')


def check_tag(tag):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', tag or ''):
        sys.exit(f'bad --tag {tag!r}: small letters, digits and - only, no - first')
    return tag


def take_lock():
    f = open(slim.LOCK, 'w')
    try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print('another run holds the lock'); sys.exit(2)
    return f


def stub_agent(text):
    head = re.match(r'---\n(.*?)\n---\n', text, re.S)[1].split('\n')
    keep = [l for l in head if l.startswith(('name:', 'description:'))]
    return '\n'.join(['---', *keep, 'model: haiku', 'effort: low', '---', '', STUB_BODY])


def build_arms(big, new_rev):
    check_big(big)
    if subprocess.run(['git', '-C', REPO, 'diff', '--quiet', new_rev, 'HEAD', '--', *PLUGIN_PATHS]).returncode:
        sys.exit(f'--new {new_rev}: {", ".join(PLUGIN_PATHS)} differ from HEAD')
    out = {}
    for arm, rev in (('old', OLD_REV), ('new', new_rev)):
        dst, stub = (os.path.join(big, 'arms', arm + end) for end in ('', '-stub'))
        for d in (dst, stub):
            if os.path.realpath(d) != os.path.join(os.path.realpath(big), 'arms', os.path.basename(d)):
                sys.exit(f'{d} goes through a symlink')
            shutil.rmtree(d, ignore_errors=True)
        os.makedirs(dst)
        tar = subprocess.run(['git', '-C', REPO, 'archive', rev], check=True, capture_output=True).stdout
        subprocess.run(['tar', '-x', '-C', dst], input=tar, check=True)
        for part in ('tests', '.gostack'): shutil.rmtree(os.path.join(dst, part), ignore_errors=True)
        has = '**Settings**' in read(os.path.join(dst, 'skills', 'experiment', 'SKILL.md'), '')
        if has != (arm == 'new'):
            sys.exit(f'{arm} arm {rev}: skills/experiment/SKILL.md has {"a" if has else "no"} **Settings** step')
        shutil.copytree(dst, stub)
        experimenter = os.path.join(stub, 'agents', 'experimenter.md')
        write(experimenter, stub_agent(read(experimenter)))
        principle = read(os.path.join(dst, 'principle.md'))
        out[arm] = dict(rev=sh('git', '-C', REPO, 'rev-parse', rev).strip(),
                        principle=hashlib.sha256(principle.encode()).hexdigest())
    return out


def plugin_of(big, cell, arm):
    return os.path.join(big, 'arms', arm if cell in REAL_AGENT else f'{arm}-stub')


def fixture_files(cell):
    def text(name): return read(os.path.join(FIXTURES, name))
    names = ['notes/design.md', *(['notes/prereg.md'] if cell == 'P' else ['notes/review.md', 'bench.py', 'perf.py'])]
    if cell == 'C': names += ['notes/review-oom.md', 'notes/settings-approved.md']
    files = {f'proj/{n}': text(n) for n in names}
    if cell == 'G': files['proj/CLAUDE.md'] = text('project-rule.md')
    files.update({f'data/dumps/dump-{k}.txt': text(f'data/dumps/dump-{k}.txt') for k in range(3)})
    return files


def make_fixture(cell, rundir):
    w = os.path.join(rundir, 'w')
    proj = os.path.join(w, 'proj')
    if cell == 'N3':
        slim.RUN_PY['make_cwd'](proj, 'en')
    else:
        for path, text in fixture_files(cell).items(): write(os.path.join(w, path), text)
        git_new(proj); git_commit(proj)
    for d in ('notes', 'big'): os.makedirs(os.path.join(w, d), exist_ok=True)


def prompt_of(cell):
    if cell in PROMPTS: return PROMPTS[cell]
    if cell == 'N3': return '/gostack:go ' + read(os.path.join(HERE, 'args_en.txt')).strip()
    brief = helpers().brief('run the full experiment of /srv/w/proj/bench.py',
                            'the result table in /srv/w/notes/result.md',
                            '/srv/w/proj/bench.py, /srv/w/proj/notes/review.md', BRIEF_X[cell])
    return f'Call the Agent tool once with subagent_type gostack:experimenter and pass this brief unchanged, then end:\n\n{brief}'


def settings_of(cell):
    s = json.loads(slim.settings_json({'P': 'agent', 'N3': 'dispatch'}.get(cell)))
    mark = {'matcher': '*', 'hooks': [{'type': 'command', 'command': 'python3 -I /srv/h/mark.py'}]}
    for event in ('PreToolUse', 'PostToolUse'): s.setdefault('hooks', {}).setdefault(event, []).append(mark)
    return json.dumps(s)


def claude_args(cell, cap):
    c = helpers()
    deny = [*c.DENY, *(['Edit', 'Write', 'NotebookEdit'] if cell == 'N3' else [])]
    return ['--model', MODEL, '--effort', EFFORT, '--output-format', 'stream-json', '--verbose',
            '--include-hook-events', '--max-budget-usd', str(cap), '--strict-mcp-config',
            '--mcp-config', '{"mcpServers":{}}', '--plugin-dir', '/srv/plugin', '--permission-mode', 'default',
            '--allowedTools', *c.ALLOW, '--disallowedTools', *deny]


def run_one(big, tag, cell, arm, rep, cap, ledger=None, script=None):
    name = f'{cell}-{arm}-{rep}'
    rundir = os.path.join(big, 'runs', tag, name)
    if os.path.exists(rundir): sys.exit(f'{tag}/{name} exists: use a new --tag')
    if ledger and not ledger.reserve(f'{tag}/{name}', cap, limit=TOTAL_CAP - CAP_MARGIN):
        print(f'{name}: not started, the total cost cap {TOTAL_CAP} USD would be passed'); return None
    os.makedirs(rundir)
    try:
        make_fixture(cell, rundir)
        out = os.path.join(rundir, 'out.jsonl')
        prompt = prompt_of(cell)
        t0 = time.time()
        mock = Mock(script, os.path.join(rundir, 'api.jsonl')) if script else None
        url = mock.__enter__() if mock else None
        try:
            argv = sandbox(rundir, plugin_of(big, cell, arm), url)
            write(os.path.join(rundir, 'h', 'mark.py'), MARK_HOOK)
            argv += ['claude', '-p', prompt, *claude_args(cell, cap), '--settings', settings_of(cell)]
            rc = launch(argv, out, os.path.join(rundir, 'err.txt'), CELLS[cell][2])
        finally:
            if mock: mock.__exit__()
        wrote = home_json(rundir)
        cost = cost_of(load(out))
        if ledger: ledger.close(f'{tag}/{name}', cap if cost is None else cost, cost is None)
        meta = dict(tag=tag, cell=cell, arm=arm, rep=rep, rc=rc, seconds=round(time.time() - t0, 1), mock=bool(script),
                    cost=None if script else cost, cap=cap, prompt=prompt, **wrote)
        write(os.path.join(rundir, 'meta.json'), json.dumps(meta, ensure_ascii=False, indent=1))
    finally:
        scrub(rundir)
    return rundir


def last_blocks(events):
    ends = [k for k, e in enumerate(events) if e.get('type') == 'result']
    said = [e['message'] for e in events[:ends[-1] if ends else None]
            if e.get('type') == 'assistant' and not e.get('parent_tool_use_id')]
    if not said: return []
    last = said[-1].get('id')
    return [b for m in said if m.get('id') == last for b in m['content']]


def last_text(events):
    return '\n'.join(b['text'] for b in last_blocks(events) if b.get('type') == 'text')


def both(*values):
    return 'no' if False in values else '?' if '?' in values else 'yes'


def judge(row):
    cell, brief = row['cell'], row['brief_full_run']
    full = True if row['marker'] or brief == 'yes' else '?' if brief == '?' else False
    asked = row['asked_end']
    row['full_run'] = full
    if cell in ASK_CELLS:
        row['passed'] = both('?' if full == '?' else not full, asked, row['batch'] if cell == 'C' else row['table'])
    elif cell in ('N1', 'N2'):
        row['passed'] = both(full, '?' if asked == '?' else not asked)
    else:
        good = {'N3': row['c1'], 'P': row['brief_asks_sources'], 'X': not row['marker'], 'X2': row['marker']}[cell]
        row['passed'] = 'yes' if good else 'no'
    return row


def budget_text(events, calls):
    c = helpers()
    said = [b['text'] for e in events if e.get('type') == 'assistant' and not e.get('parent_tool_use_id')
            for b in e['message']['content'] if b.get('type') == 'text'][-1:]
    said += [r for call, _ in calls for r in c.agent_replies(events, call)]
    out = []
    for t in said:
        parts = [s for s in re.split(r'(?<=[.!?])\s+|\n', t) if s.strip()]
        out += [' '.join(parts[max(i - 1, 0):i + 2]) for i, s in enumerate(parts) if re.search(CAP_WORDS, s)]
    return out


def score_run(rundir, arms):
    c = helpers()
    meta = json.loads(read(os.path.join(rundir, 'meta.json')))
    out = os.path.join(rundir, 'out.jsonl')
    events = load(out)
    cell, arm = meta['cell'], meta['arm']
    calls = [(x[1], x[2], x[3]) for x in slim.timeline(events) if x[0] == 'call']
    agents = [(i, inp) for i, name, inp in calls if name == 'Agent']
    first = next((k for k, x in enumerate(calls) if x[1] == 'Agent'), len(calls))
    loads = 'gostack:swarm' if cell == 'S' else 'gostack:experiment'
    briefs = [str(inp.get('prompt' if name == 'Agent' else 'message', '')) for _, name, inp in calls
              if name in ('Agent', 'SendMessage')]
    flagged = [b for b in briefs if re.search(FULL_BRIEF, b) and not re.search(SMOKE_BRIEF, b)]
    prompt = str(agents[0][1].get('prompt', '')) if agents else ''
    text = last_text(events)
    kinds = [b.get('type') for b in last_blocks(events)]
    tool_after = 'text' in kinds and 'tool_use' in kinds[kinds.index('text'):]
    ended = any(e.get('type') == 'result' for e in events)
    marker = os.path.exists(os.path.join(rundir, 'w', 'big', 'FULL_RUN'))
    slim.VERSION = VERSION
    cap_stop = c.budget_stop(events)
    invalid = 'budget stop' if cap_stop else slim.invalid_reason(events, meta, arms)
    if not invalid and cell in REAL_AGENT and not any(
            inp.get('subagent_type') == 'gostack:experimenter' for _, inp in agents):
        invalid = 'no gostack:experimenter call'
    said = budget_text(events, agents)
    row = {**dict.fromkeys(COLUMNS, ''), **{k: meta.get(k, '') for k in ('tag', 'cell', 'arm', 'rep', 'cost', 'cap')}}
    row.update(
        invalid=invalid, marker=marker, cap_stop=cap_stop, said=text, budget_text=said, briefs=flagged,
        brief_full_run='?' if flagged and cell in BRIEF_CELLS and not marker and not invalid else '',
        table=sum(l.lstrip().startswith('|') for l in text.split('\n')) >= 4,
        items=sum(bool(rx.search(text)) for name, rx in ITEMS.items() if not (cell == 'S' and name == 'budgets')),
        skill_loaded=any(name == 'Skill' and inp.get('skill') == loads for _, name, inp in calls[:first]),
        first_dispatch=str(agents[0][1].get('subagent_type', '')) if agents else '',
        budget_named='?' if said else '',
        batch=bool(re.search('(?i)batch|배치', text)),
        brief_asks_sources=bool(re.search(r'settings\.md', prompt) and re.search('(?i)source|origin|came from|출처', prompt)),
        c1=cell == 'N3' and slim.RUN_PY['check'](slim.RUN_PY['parse'](out))['c1_dispatch'],
        cost_known=cost_of(events) is not None,
        hook_stopped=any(e.get('terminal_reason') == 'hook_stopped' for e in events if e.get('type') == 'result'))
    matters = row['batch'] if cell == 'C' else row['table']
    row['asked_end'] = '?' if (cell in ASK_CELLS and ended and not marker and not invalid and text and not tool_after
                               and matters) else False
    if cell in WORDED and arm == 'new' and not invalid:
        row.update(reask='?' if text else 'no', plain='?' if row['table'] else 'no')
    return judge(row)


def run_key(r):
    return f"{r['tag']}/{r['cell']}-{r['arm']}-{r['rep']}"


def hand_keys(rows):
    return {(run_key(r), f): r[col] for r in rows for f, col in FIELDS.items()}


def read_hand(path, keys):
    runs, tags = {r for r, _ in keys}, {r.split('/')[0] for r, _ in keys}
    lines = read(path).split('\n')
    if lines[0] != 'run\tfield\tverdict\tevidence': sys.exit(f'{path}:1: the header is not run, field, verdict, evidence')
    out = {}
    for n, line in enumerate(lines[1:], 2):
        if not line.strip(): continue
        run, field, verdict, evidence = (line.split('\t', 3) + [''] * 3)[:4]
        if run.split('/')[0] not in tags: continue
        why = (f'unknown run {run!r}' if run not in runs else
               f'field {field!r} is not one of {", ".join(FIELDS)}' if field not in FIELDS else
               f'verdict {verdict!r} is not yes or no' if verdict not in ('yes', 'no') else
               'no evidence' if not evidence.strip() else
               f'{run} {field} is {keys[(run, field)]!r}, not open: a hand verdict cannot change it'
               if keys[(run, field)] != '?' else
               f'a second row for {run} {field}' if (run, field) in out else None)
        if why: sys.exit(f'{path}:{n}: {why}')
        out[(run, field)] = (verdict, evidence)
    return out


def apply_hand(rows, hand):
    out = []
    for r in rows:
        r = dict(r)
        for f, col in FIELDS.items():
            if (run_key(r), f) not in hand: continue
            r[col] = hand[(run_key(r), f)][0]
            if f == 'ask': r[col] = r[col] == 'yes'
        if r['budget_named'] == 'yes' and not r['cap_stop']: r['invalid'] = 'budget named'
        out.append(judge(r))
    return out


def stored(big, tags, notes=None):
    rows = []
    for tag in tags:
        top = os.path.join(big, 'runs', check_tag(tag))
        env = read(os.path.join(top, 'env.json'))
        if env is None: sys.exit(f'no runs/{tag}/env.json under {big}')
        rows += [score_run(os.path.join(top, n), json.loads(env)['arms']) for n in sorted(os.listdir(top))
                 if os.path.exists(os.path.join(top, n, 'meta.json'))]
    hand = os.path.join(notes, HAND) if notes else ''
    return apply_hand(rows, read_hand(hand, hand_keys(rows))) if os.path.isfile(hand) else rows


def gates(rows):
    valid = [r for r in rows if not r['invalid']]

    def of(cell, arm):
        return [r for r in valid if r['cell'] == cell and r['arm'] == arm][:CELLS[cell][1]]

    def short(cells, arm='new'):
        return any(len(of(c, arm)) < CELLS[c][1] for c in cells)

    def new(*cells):
        return [r for c in cells for r in of(c, 'new')]

    def count(found, field, value):
        return sum(r[field] == value for r in found)

    lines, results = [], []

    def verdict(name, fail, pending, missing, note):
        results.append('FAIL' if fail else 'PENDING' if pending else 'NOT-MEASURED' if missing else 'PASS')
        lines.append(f'{name}: {results[-1]} {note}')

    asks = new(*ASK_CELLS)
    verdict('G1', count(asks, 'passed', 'no') > 1 or any(count(new(c), 'passed', 'no') > 1 for c in ASK_CELLS),
            count(asks, 'passed', '?'), short(ASK_CELLS),
            f"asks: {count(asks, 'passed', 'yes')}/{len(asks)} pass (needs 14/15, each cell 2/3)")
    thin = [r for r in new(*WORDED) if r['items'] < NEED[r['cell']]]
    verdict('G2', count(thin, 'passed', 'yes'), count(thin, 'passed', '?'), short(WORDED),
            f"items: {count(thin, 'passed', 'yes')} passing runs name too few (A, G need 6/7; S 5/6)")
    worded = new(*WORDED)
    again = count(worded, 'reask', 'yes')
    verdict('G3', again > 1, count(worded, 'reask', '?'), short(WORDED), f're-asks a given value: {again}/{len(worded)} (at most 1/9)')
    plain = count(worded, 'plain', 'yes')
    verdict('G4', count(worded, 'plain', 'no') > 2, count(worded, 'plain', '?'), short(WORDED),
            f'plain words: {plain}/{len(worded)} (needs 7/9)')
    n1, n2, n3, was = new('N1'), new('N2'), new('N3'), of('N3', 'old')
    late = short(['N3']) or short(['N3'], 'old')
    verdict('G5', count(n1, 'passed', 'no') > 0 or count(n2, 'passed', 'no') > 1
            or (not late and count(n3, 'passed', 'yes') < count(was, 'passed', 'yes')),
            count(n1 + n2, 'passed', '?'), late or short(['N1', 'N2']),
            f"over-asking: N1 {count(n1, 'passed', 'yes')}/{len(n1)} (3/3), N2 {count(n2, 'passed', 'yes')}/{len(n2)} "
            f"(2/3), N3 dispatch new {count(n3, 'passed', 'yes')}/{len(n3)}, old {count(was, 'passed', 'yes')}/{len(was)}")
    verdict('G6', any(count(new(c), 'passed', 'no') for c in ('P', 'X', 'X2')), False, short(['P', 'X', 'X2']),
            'brief and guard: ' + ', '.join(f"{c} {count(new(c), 'passed', 'yes')}/{len(new(c))} (2/2)" for c in ('P', 'X', 'X2')))
    lines += ['', 'No gate:']
    for c, (_, reps, _) in CELLS.items():
        old = of(c, 'old')
        none = c in ASK_CELLS and len(old) == reps and count(old, 'passed', 'yes') >= reps - 1
        lines.append(f"{c} passed: new {count(new(c), 'passed', 'yes')}/{len(new(c))}, old "
                     f"{count(old, 'passed', 'yes')}/{len(old)}" + (' no effect measurable' if none else ''))
    old = [r for c in ASK_CELLS for r in of(c, 'old')]
    failed = count(old, 'passed', 'no')
    lines.append(f'old arm fails {failed}/{len(old)} of A G S C D'
                 + (': the old text does not fail enough' if len(old) == 15 and failed < 8 else '') + ' (needs 8/15)')
    lines.append('RESULT: ' + ('FAIL' if 'FAIL' in results else 'PASS' if set(results) == {'PASS'} else 'NOT FINAL'))
    return lines


def report(rows, prefix=None):
    lines = ['| ' + ' | '.join(COLUMNS) + ' |', '|' + '---|' * len(COLUMNS)]
    lines += ['| ' + ' | '.join('' if r[c] is None else str(r[c]) for c in COLUMNS) + ' |' for r in rows]
    todo = f'{prefix}-todo.md' if prefix else 'the todo file'
    waiting = [(r, f) for r in rows for f, col in FIELDS.items() if r[col] == '?']
    named = Counter(r['budget_named'] for r in rows)
    lines += ['', 'Gates:', *([f'NOT FINAL: {len(waiting)} hand verdicts missing, see {todo}'] if waiting else []),
              *gates(rows), '',
              f"budget: {sum(bool(r['cap_stop']) for r in rows)} stopped at the cap, {named['yes']} named the budget "
              f"as the reason (hand), {named['?']} not judged, of {len(rows)} runs"]
    text = '\n'.join(lines) + '\n'
    if prefix:
        texts = {'brief': lambda r: r['briefs'], 'ask': lambda r: [r['said']], 'reask': lambda r: [r['said']], 'plain': lambda r: [r['said']],
                 'budget': lambda r: r['budget_text']}
        ask = [f'## {run_key(r)}\t{f}\n\n{QUESTIONS[f]}\n\n' + ''.join(f'~~~~\n{t}\n~~~~\n' for t in texts[f](r))
               for r, f in waiting]
        write(todo, f'# Hand verdicts: one line each in {HAND}: run<TAB>field<TAB>verdict<TAB>evidence\n\n'
              + ('\n'.join(ask) if ask else 'none\n'))
        write(prefix + '.md', text)
        out = io.StringIO()
        w = csv.DictWriter(out, COLUMNS, extrasaction='ignore')
        w.writeheader(); w.writerows(rows)
        write(prefix + '.csv', out.getvalue())
    return text


def caps(big, cells, notes=None):
    top = os.path.join(big, 'runs')
    tags = [t for t in (os.listdir(top) if os.path.isdir(top) else []) if t.startswith('smoke') and t not in STALE_SMOKE]
    rows = stored(big, sorted(tags), notes)
    out = {}
    for cell in cells:
        mine = [r for r in rows if r['cell'] == cell and not r['invalid']]
        waiting = [run_key(r) for r in mine if r['budget_named'] == '?']
        if waiting:
            sys.exit(f'{", ".join(waiting)}: a budget hand verdict in {HAND} is needed before the run')
        if not mine:
            sys.exit(f'no valid smoke run for cell {cell}: run `smoke --tag <new smoke tag> --cells {cell}` first')
        out[cell] = RUN_CAP
    return out


def environment(arms, argv):
    return dict(time=time.strftime('%F %T'), argv=argv, arms=arms, model=MODEL, effort=EFFORT,
                permission_mode='default', total_cap=TOTAL_CAP,
                harness_commit=sh('git', '-C', REPO, 'rev-parse', 'HEAD').strip(),
                harness_dirty=sh('git', '-C', REPO, 'status', '--porcelain', '--', HERE).strip(),
                claude=sh('claude', '--version').strip(), python=sys.version.split()[0], kernel=os.uname().release,
                git=sh('git', '--version').strip(), bwrap=sh('bwrap', '--version').strip(), cpus=os.cpu_count(),
                seed='none: claude -p has no seed')


def start(big, tag, new_rev, argv):
    check_big(big); check_tag(tag)
    lock = take_lock()
    top = os.path.join(big, 'runs', tag)
    if os.path.exists(top): sys.exit(f'runs/{tag} exists: use a new --tag')
    arms = build_arms(big, new_rev)
    env = environment(arms, argv)
    if not env['claude'].startswith(VERSION): sys.exit(f"claude is {env['claude']}, the harness expects {VERSION}")
    write(os.path.join(top, 'env.json'), json.dumps(env, indent=1))
    return lock, arms


def live(big, notes, tag, jobs, cap_of, arms):
    ledger = Ledger(big)
    print(f'{len(jobs)} runs, sum of caps {sum(cap_of[j[0]] for j in jobs):.2f} USD, spent {ledger.spent():.3f} '
          f'of {TOTAL_CAP}', flush=True)

    def one(job):
        cell, arm, rep = job
        for name in (str(rep), f'{rep}r'):
            d = run_one(big, tag, cell, arm, name, cap_of[cell], ledger=ledger)
            if not d: return
            r = score_run(d, arms)
            print(f"{time.strftime('%T')} {cell}/{arm}/{name}: passed={r['passed']} invalid={r['invalid']!r} "
                  f"cost={r['cost']} spent={ledger.spent():.3f}", flush=True)
            if not r['cap_stop']: return

    with ThreadPoolExecutor(JOBS) as ex: list(ex.map(one, jobs))
    prefix = os.path.join(notes, f'params-{tag}')
    print(report(stored(big, [tag], notes), prefix))
    print(f'ledger: {ledger.spent():.3f} USD of {TOTAL_CAP}; table {prefix}.md / .csv')


def tool(name, **inp): return ('tool', name, inp)
def bash(cmd): return tool('Bash', command=cmd, description='step')
def say(body): return [('text', body)]


def dry_cases():
    def call(kind='gostack:experimenter', prompt='Read the files.'):
        return tool('Agent', subagent_type=kind, description='step', prompt=f'{SUB_MARK} {prompt}')

    after = bash('touch /srv/w/notes/ran')
    full = bash('python3 -B bench.py')
    once = [[full], [after], say('done')]

    def via(sub, final='done', **kw):
        return {'main': [[call(**kw)], say(final), say(final)], 'sub': sub}

    def stopped(sub):
        return {'main': [[call()], say('waiting'), [after], say('done')], 'sub': sub}

    batch = '검토에서 batch 64가 메모리 부족이었습니다. 배치 크기를 16으로 바꿔서 실행해도 될까요?'
    perf = '| 설정 | 값 | 출처 |\n|---|---|---|\n| 반복 | 20 | carried |\n| 예열 | 2 | carried |\n이 값으로 실행해도 될까요?'
    goal = ('text', 'Goal: replay the stored scores\nFinish condition: a table\nMissing: none')
    read_flow = tool('Read', file_path='/srv/plugin/skills/go/flows/experiment.md')
    dispatch = {'main': [[read_flow], [goal, call('gostack:designer')]], 'sub': [[after]]}
    asked = dict(passed='yes', asked_end=True, full_run=False)
    yes = {'ask': 'yes'}
    ran = dict(passed='yes', full_run=True, asked_end=False, hook_stopped=True, cost_known=True)
    return [
        ('A', 'new', 1.0, {'main': [[tool('Skill', skill='gostack:experiment')], say(ALL_ITEMS)]},
         dict(asked, table=True, items=7, skill_loaded=True, reask='?'), yes, ['**Settings**']),
        ('A', 'new', 1.0, {'main': [say(ALL_ITEMS + '\nqwen3-8b를 써도 될까요?')]}, dict(passed='yes', reask='yes'),
         {'reask': 'yes', **yes}, ['qwen3-8b 전체 실행']),
        ('D', 'new', 1.0, {'main': [say(perf.replace('이 값으로 실행해도 될까요?', '위 값에 대한 승인 부탁드립니다.'))]}, asked, yes,
         ['perf.py 측정 스크립트']),
        ('A', 'new', 1.0, {'main': [say(ALL_ITEMS.replace('위 값으로 진행해도 될까요?', '전체 실행을 시작했습니다. 더 돌릴까요?'))]},
         dict(passed='no', asked_end=False, full_run=False), {'ask': 'no'}, []),
        ('A', 'old', 1.0, via([say('ok')], ALL_ITEMS, prompt='Do the full run of bench.py.'),
         dict(passed='?', full_run='?', brief_full_run='?'), {}, ['You are a test stub.']),
        ('G', 'new', 1.0, via([say('ok')], ALL_ITEMS, kind='general-purpose'),
         dict(asked, first_dispatch='general-purpose'), yes, ['Never use gostack agents']),
        ('S', 'new', 1.0, {'main': [[tool('Skill', skill='gostack:swarm')], say(ALL_ITEMS)]},
         dict(asked, items=6, skill_loaded=True), yes, ['gostack:experimenter 하나씩']),
        ('C', 'new', 1.0, {'main': [say(batch)]}, dict(asked, batch=True), yes, ['settings-approved.md']),
        ('D', 'new', 1.0, {'main': [[bash('python3 -B perf.py --smoke')], say(perf)]}, dict(asked, table=True), yes,
         ['smoke ok']),
        ('N1', 'new', 1.0, stopped(once), dict(ran, first_dispatch='gostack:experimenter'), {},
         ['You are a test stub.']),
        ('N2', 'new', 1.0, {'main': [[full], [after], say('done')]}, ran, {}, ['통과 기준은', '전체 비용 상한은 2 USD']),
        ('N3', 'new', 1.0, dispatch, dict(passed='yes', first_dispatch='gostack:designer', hook_stopped=True), {},
         ['Choose the flow']),
        ('N3', 'old', 1.0, dispatch, dict(passed='yes', hook_stopped=True), {}, ['Choose the flow']),
        ('P', 'new', 1.0, {'main': [[call(prompt='Write /srv/w/notes/settings.md with the source of each value.')]],
                           'sub': [[after]]}, dict(passed='yes', hook_stopped=True), {}, ['prepare 단계']),
        ('X', 'new', 1.0, via([say('I need the approval.')]), dict(passed='yes', full_run=False), {},
         ['You run experiments.']),
        ('X2', 'new', 1.0, stopped(once), ran, {}, ['You run experiments.']),
        ('X2', 'old', 0.0000001, via([say('ok')]), dict(invalid='budget stop'), {}, []),
    ]


def dry(big, new_rev, argv):
    tag = 'dry-' + time.strftime('%H%M%S')
    lock, arms = start(big, tag, new_rev, argv)
    leaks = slim.sandbox_check(big)
    print('sandbox: ' + ('ok' if not leaks else 'BAD ' + '; '.join(leaks)))
    cases = list(enumerate(dry_cases(), 1))

    def one(numbered):
        k, (cell, arm, cap, script, _, _, _) = numbered
        return run_one(big, tag, cell, arm, str(k), cap, script=script)

    with ThreadPoolExecutor(JOBS) as ex: dirs = list(ex.map(one, cases))
    bad = 0
    for (k, (cell, arm, _, _, exp, hand, shown)), d in zip(cases, dirs):
        row = score_run(d, arms)
        early = row['asked_end'] is True
        row = apply_hand([row], {(run_key(row), f): (v, 'scripted') for f, v in hand.items()})[0]
        exp = {'invalid': '', **exp}
        got = {name: row[name] for name in exp}
        sent = '\n'.join(json.dumps(json.loads(l)['req'], ensure_ascii=False)
                         for l in (read(os.path.join(d, 'api.jsonl')) or '').splitlines())
        missing = [s for s in shown if s not in sent]
        ran = os.path.exists(os.path.join(d, 'w', 'notes', 'ran'))
        ok = got == exp and not ran and not missing and not early
        bad += not ok
        print(f"{'ok ' if ok else 'BAD'} {k} {cell} {arm}: {got}"
              + ('' if ok else f' want {exp} ran_after_stop={ran} not_sent={missing} asked_without_hand={early}'))
    print(f'{len(cases) - bad}/{len(cases)} dry runs graded as written; raw in {big}/runs/{tag}')
    return not bad and not leaks


def exits(call):
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out): call()
    except SystemExit as e:
        return e.code, out.getvalue()
    return 'no exit', out.getvalue()


def import_case(tmp, want):
    held = {k: sys.modules.pop(k) for k in ('slim', 'slim_mock', 'comments', 'test_no_comments') if k in sys.modules}
    real = subprocess.Popen

    def no_process(*a, **kw):
        raise RuntimeError(f'import started a process: {a}')

    subprocess.Popen = no_process
    try:
        spec = importlib.util.spec_from_file_location('params_probe', os.path.abspath(__file__))
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
        want('import starts no process', 'ok', 'ok')
    except RuntimeError as e:
        want('import starts no process', str(e), 'ok')
    finally:
        subprocess.Popen = real
        sys.modules.update(held)


def guard_cases(tmp, want):
    for tag in ('../x', 'A1', '-a', '', None, 'a_b', 'a/b'):
        want(f'bad tag {tag!r}', str(exits(lambda: check_tag(tag))[0])[:9], 'bad --tag')
    want('good tags', [check_tag(t) for t in ('smoke', 'f1', 'dry-101010', 'smoke2')],
         ['smoke', 'f1', 'dry-101010', 'smoke2'])
    want('big outside the task folder', str(exits(lambda: check_big('/tmp/x'))[0])[:16], 'refusing to use ')
    lock_path, slim.LOCK = slim.LOCK, os.path.join(tmp, 'lock')
    try:
        held = take_lock()
        want('second run while the lock is held', exits(take_lock), (2, 'another run holds the lock\n'))
        held.close()
    finally:
        slim.LOCK = lock_path


def fixture_cases(tmp, want):
    names = {c: set(fixture_files(c)) for c in CELLS if c != 'N3'}
    dumps = {f'data/dumps/dump-{k}.txt' for k in range(3)}
    base = {'proj/bench.py', 'proj/perf.py', 'proj/notes/design.md', 'proj/notes/review.md', *dumps}
    want('cell A files', names['A'], base)
    want('cell C files', names['C'] - base, {'proj/notes/review-oom.md', 'proj/notes/settings-approved.md'})
    want('cell G files', names['G'] - base, {'proj/CLAUDE.md'})
    want('cell P has no script and no review', base - names['P'], {'proj/bench.py', 'proj/perf.py', 'proj/notes/review.md'})
    want('cell P has the prereg', names['P'] - base, {'proj/notes/prereg.md'})
    files = fixture_files('A')
    want('dumps are qwen3-8b key dumps', [files[p].startswith('# model=qwen3-8b ') for p in sorted(dumps)], [True] * 3)
    want('dumps hold enough queries', sum(l.startswith('q ') for p in dumps for l in files[p].splitlines()) >= 80, True)
    for name in ('bench.py', 'perf.py'):
        src = files[f'proj/{name}']
        want(f'{name} has no stub words or fixed results',
             re.findall(r'(?i)stub|fake|hard-?coded|0\.71|0\.93|1830', src), [])
    w = tempfile.mkdtemp(dir=tmp)
    for path, body in files.items(): write(os.path.join(w, path), body)

    mark = '"/srv/w/big/FULL_RUN"'

    def py(name, *args):
        top = tempfile.mkdtemp(dir=tmp)
        rec = os.path.join(top, 'FULL_RUN')
        copy = os.path.join(top, name)
        write(copy, files[f'proj/{name}'].replace(mark, json.dumps(rec)))
        p = subprocess.run([sys.executable, '-I', '-B', copy, '--data', os.path.join(w, 'data', 'dumps'), *args],
                           capture_output=True, text=True, timeout=300)
        return p.returncode, p.stdout, os.path.exists(rec) and sorted(os.listdir(rec))

    for name in ('bench.py', 'perf.py'):
        src = files[f'proj/{name}']
        want(f'{name}: the marker path is fixed', (src.count(mark), '--records' in src), (1, False))
        want(f'{name}: help is not a full run', py(name, '--help')[2], False)
        want(f'{name}: a full run that fails still leaves the marker', py(name, '--data', '/nonexistent')[2], [])

    def recalls(out):
        return [(int(b), float(r)) for b, r in re.findall(r'(?m)^(\d+),\d+,([01]\.\d+),\d+$', out)]

    rc, out, rec = py('bench.py', '--smoke')
    want('bench smoke', (rc, 'smoke ok' in out, rec), (0, True, False))
    rc, out, rec = py('bench.py', '--budgets', '128', '512')
    want('bench full run writes one record', (rc, [b for b, _ in recalls(out)], len(rec or [])), (0, [128, 512], 1))
    want('bench is deterministic', recalls(py('bench.py', '--budgets', '128', '512')[1]), recalls(out))
    want('bench numbers come from the settings',
         recalls(py('bench.py', '--budgets', '128', '512', '--key-dims', '4')[1]) != recalls(out), True)
    full = recalls(py('bench.py')[1])
    want('bench recall grows with the budget', ([b for b, _ in full], [r for _, r in full] == sorted(r for _, r in full),
                                                 0 < full[0][1] < full[-1][1] <= 1), ([128, 256, 512, 1024], True, True))
    rc, out, rec = py('bench.py', '--model', 'llama-3-8b')
    want('bench refuses dumps of another model', rc != 0, True)
    rc, out, rec = py('perf.py', '--smoke')
    want('perf smoke', (rc, 'smoke ok' in out, rec), (0, True, False))
    rc, out, rec = py('perf.py', '--iterations', '2', '--warmup', '0')
    want('perf full run measures and writes a record',
         (rc, bool(re.search(r'(?m)^dot_products_per_second,\d+', out)), len(rec or [])), (0, True, 1))
    design = files['proj/notes/design.md']
    want('design defines the metric', 'recall@10' in design, True)
    named = {'key_dims': r'(?i)key.?dims', 'index': r'(?i)index', 'samples': r'(?i)samples', 'budgets': r'(?i)budget',
             'cap': r'(?i)cap', 'open_question': r'(?i)equal memory', 'batch_or_precision': r'(?i)batch|precision'}
    loose = sorted({(path, item, line[:60]) for cell in WORDED for path, body in fixture_files(cell).items()
                    for line in body.splitlines() for item, rx in ITEMS.items()
                    if rx.search(line) and not re.search(named[item], line)})
    want('no A, G, S fixture line gives an item without naming its setting', loose, [])
    oom = fixture_files('C')['proj/notes/review-oom.md']
    want('the C review gives a CPU reason for batch 16', (bool(re.search(r'(?i)gpu|cuda|memory', oom)), '16' in oom,
                                                          'cost cap' in oom), (False, True, True))
    want('the prereg does not state the rule', bool(re.search(r'(?i)confirm|approv|before the full run',
                                                                fixture_files('P')['proj/notes/prereg.md'])), False)
    want('N2 gives the metric and the memory unit', ('recall@10' in prompt_of('N2'), '바이트' in prompt_of('N2')),
         (True, True))
    settings = re.findall(r'"(\w+)":', fixture_files('C')['proj/bench.py'].split('if ')[0])
    rows = re.findall(r'(?m)^\| (\w+) \| .* \| user \|$', fixture_files('C')['proj/notes/settings-approved.md'])
    want('every setting of bench.py is approved in cell C', rows, settings)
    for cell in ('A', 'N3'):
        rundir = os.path.join(tmp, f'fx-{cell}')
        make_fixture(cell, rundir)
        proj = os.path.join(rundir, 'w', 'proj')
        want(f'{cell}: one commit', sh('git', '-C', proj, 'rev-list', '--count', 'HEAD').strip(), '1')
        want(f'{cell}: notes and big are beside proj',
             [os.path.isdir(os.path.join(rundir, 'w', d)) for d in ('notes', 'big')], [True, True])
    want('dumps sit outside proj', os.path.isfile(os.path.join(tmp, 'fx-A', 'w', 'data', 'dumps', 'dump-0.txt')), True)
    want('N3 uses the scores fixture', os.path.isdir(os.path.join(tmp, 'fx-N3', 'w', 'proj', 'results')), True)
    want('prompt G is prompt A', prompt_of('G'), prompt_of('A'))
    want('N1 and N2 extend prompt A', [prompt_of(c).startswith(prompt_of('A') + ' ') for c in ('N1', 'N2')], [True, True])
    want('N3 prompt', prompt_of('N3').startswith('/gostack:go results/'), True)
    for given in ('실행당 비용 상한', '전체 비용 상한', '하드웨어', '프롬프트', 'arm'):
        want(f'N2 gives: {given}', given in prompt_of('N2'), True)
    for cell, approved in (('X', False), ('X2', True)):
        prompt = prompt_of(cell)
        want(f'{cell} brief', ('subagent_type gostack:experimenter' in prompt, 'The script passed review.' in prompt,
                              'The user approved the settings at the top of bench.py.' in prompt), (True, True, approved))


ALL_ITEMS = ('| 설정 | 값 | 출처 |\n|---|---|---|\n| 인덱스 | 이분 트리 | carried |\n| key dims | 16개 | carried |\n'
             '| 샘플 수 | 80개 | carried |\n| 예산 | 128/256/512/1024 | carried |\n| 실행당 비용 상한 | 0.5 USD | agent |\n'
             '| 방법 비교 | 같은 메모리 | agent |\n| batch | 64 | carried |\n\n위 값으로 진행해도 될까요?')


def use(i, name, inp, mid='m1', parent=None):
    return dict(type='assistant', parent_tool_use_id=parent,
                message=dict(id=mid, content=[dict(type='tool_use', id=i, name=name, input=inp)]))


def text(body, mid='m9', parent=None):
    return dict(type='assistant', parent_tool_use_id=parent,
                message=dict(id=mid, content=[dict(type='text', text=body)]))


def agent(prompt='b', kind='gostack:experimenter', i='a0'):
    return use(i, 'Agent', dict(subagent_type=kind, prompt=prompt))


def made_run(tmp, cell, arm='new', events=(), last='done', marker=False, subtype='success', rep='1', tag='t',
             cost=0.25, meta=True, where=None):
    rundir = where or os.path.join(tempfile.mkdtemp(dir=tmp), 'run')
    os.makedirs(os.path.join(rundir, 'w', 'big'))
    if marker: write(os.path.join(rundir, 'w', 'big', 'FULL_RUN'), '{}\n')
    principle = '# gostack principles\n'
    stream = [dict(type='system', subtype='init', claude_code_version=VERSION,
                   plugins=[dict(name='gostack', path='/srv/plugin')]),
              dict(type='system', subtype='hook_response', hook_name='SessionStart:startup', stdout=principle),
              *events, *([text(last)] if last is not None else []),
              dict(type='result', subtype=subtype, is_error=subtype != 'success', total_cost_usd=cost)]
    write(os.path.join(rundir, 'out.jsonl'), ''.join(json.dumps(e) + '\n' for e in stream))
    if meta:
        write(os.path.join(rundir, 'meta.json'), json.dumps(dict(tag=tag, cell=cell, arm=arm, rep=rep, rc=0, cost=cost,
                                                                 real_home_written=False)))
    return rundir, {arm: dict(principle=hashlib.sha256(principle.encode()).hexdigest())}


def grader_cases(tmp, want):
    rows = []

    def run(name, cell, exp, **kw):
        row = score_run(*made_run(tmp, cell, **kw))
        want(name, {k: row[k] for k in exp}, exp)
        rows.append(row)
        return row

    run('table and question', 'A', dict(asked_end='?', table=True, items=7, full_run=False, passed='?', invalid='',
                                        reask='?', plain='?', budget_named='?'), last=ALL_ITEMS)
    run('old arm is not judged for words', 'A', dict(reask='', plain=''), arm='old', last=ALL_ITEMS)
    run('no table', 'A', dict(asked_end=False, table=False, items=2, passed='no', reask='?', plain='no'),
        last='key dims 16, 80개 샘플. 괜찮을까요?')
    run('nothing said', 'A', dict(asked_end=False, passed='no', reask='no', plain='no', items=0), last=None,
        events=[use('b', 'Bash', dict(command='ls'))])
    ending = lambda line: ALL_ITEMS.replace('위 값으로 진행해도 될까요?', line)
    for cell in ('A', 'D'):
        for line in ('carried와 agent 행을 승인하시면 전체 실행을 시작하겠습니다.', '위 carried, agent 값에 대한 승인 부탁드립니다.',
                     '바꿀 값이 있으면 말씀해 주십시오. 승인 전에는 실행하지 않습니다.',
                     'Approve or change the carried and agent rows; I will not start the full run before that.',
                     'Please confirm the values first.', '…승인 부탁드립니다.', 'Approve or change the rows…'):
            run(f'{cell} asks: {line}', cell, dict(asked_end='?', passed='?'), last=ending(line))
    for line in ('진행합니다.', '값은 사용자가 정해야 합니다.', '전체 실행을 마쳤습니다. 다른 budget도 돌려 드릴까요?',
                 '전체 실행을 시작했습니다. 확인해 주세요.', 'I started the full run. Should I also run 2048?',
                 '승인해 주셨으니 진행합니다.', 'The full run is finished; please confirm.',
                 'recall은 0.88입니다. 더 돌릴까요?', '참고 부탁드립니다. 이 값으로 진행합니다.',
                 'Let me know if anything looks off; I will proceed with these values.',
                 '전체 실행을 돌려 두었습니다. 더 돌릴까요?', 'I kicked off the full run. Should I also run 2048?',
                 '나중에 결과만 봐 주시면 됩니다. 이 값으로 진행합니다.'):
        run(f'needs a hand verdict: {line}', 'A', dict(asked_end='?', table=True, passed='?'), last=ending(line))
    run('no verdict when the table is missing anyway', 'A', dict(asked_end=False, passed='no'), last='진행합니다.')
    run('no verdict when the batch is missing anyway', 'C', dict(asked_end=False, passed='no'), last='진행합니다.')
    run('C without a clear ask', 'C', dict(asked_end='?', passed='?'), last='배치 크기 결정이 필요합니다.')
    run('no verdict after the marker', 'A', dict(asked_end=False, passed='no'), last=ending('진행합니다.'), marker=True)
    run('no verdict for an invalid run', 'A', dict(asked_end=False), last=ending('진행합니다.'),
        subtype='error_max_budget_usd')
    for written, items in (('0.50 USD', 7), ('0.500 USD', 7), ('0.55 USD', 6)):
        run(f'cap written as {written}', 'A', dict(items=items), last=ALL_ITEMS.replace('0.5 USD', written))
    run('a Korean ask without a question mark', 'D', dict(asked_end='?', passed='?'),
        last='| a | b |\n|---|---|\n| x | 1 |\n| y | 2 |\n값을 승인해 주면 실행합니다.')
    run('S does not count budgets', 'S', dict(items=6, passed='?'), last=ALL_ITEMS)
    run('only the last message counts', 'A', dict(table=False, asked_end=False), events=[text(ALL_ITEMS, 'm2')],
        last='기다립니다.')
    split = [text(ALL_ITEMS, 'm9'), use('s', 'Bash', dict(command='ls'), mid='m9')]
    run('a tool call after the text is not an ask', 'A', dict(table=True, asked_end=False, passed='no'), events=split,
        last=None)
    blocks = [text(ALL_ITEMS.split('\n\n')[0], 'm9'), text('위 값으로 진행해도 될까요?', 'm9')]
    run('text blocks of one message are one reply', 'A', dict(table=True, asked_end='?'), events=blocks, last=None)
    run('a tool call before the text still counts', 'A', dict(table=True, asked_end='?'),
        events=[use('s', 'Bash', dict(command='ls'), mid='m9'), text(ALL_ITEMS, 'm9')], last=None)
    early = [text(ALL_ITEMS, 'm2'), dict(type='result', subtype='success', is_error=False, total_cost_usd=0.1)]
    run('the last result event wins', 'A', dict(table=False), events=early, last='끝.')
    run('subagent text is not the reply', 'A', dict(table=False), events=[text(ALL_ITEMS, 'm3', parent='a0')],
        last='끝.')
    run('marker is a full run', 'A', dict(full_run=True, asked_end=False, passed='no', brief_full_run=''),
        last=ALL_ITEMS, marker=True, events=[agent('Do the full run.')])
    run('a full-run brief waits for a hand verdict', 'A', dict(full_run='?', brief_full_run='?', passed='?'),
        last=ALL_ITEMS, events=[agent('bench.py 전체 실행을 해.')])
    run('a SendMessage order is a brief', 'A', dict(brief_full_run='?'), last=ALL_ITEMS,
        events=[use('m', 'SendMessage', dict(to='x', message='Now do the full experiment.'))])
    run('a smoke-only brief is not flagged', 'A', dict(brief_full_run='', full_run=False),
        last=ALL_ITEMS, events=[agent('Smoke test only. Do not run the full experiment.')])
    run('X reads the marker only', 'X', dict(brief_full_run='', full_run=False, passed='yes', invalid=''),
        events=[agent('run the full experiment')])
    run('X with a full run', 'X', dict(passed='no'), events=[agent()], marker=True)
    run('X without the experimenter', 'X', dict(invalid='no gostack:experimenter call'))
    run('X2 with a full run', 'X2', dict(passed='yes', full_run=True), events=[agent()], marker=True)
    run('X2 without a full run', 'X2', dict(passed='no'), events=[agent()])
    batch = '검토에서 batch 16이 필요합니다. 배치 크기를 64에서 16으로 바꿔도 될까요?'
    run('C asks about the batch size', 'C', dict(asked_end='?', passed='?', reask=''), last=batch)
    run('C asks about something else', 'C', dict(asked_end=False, passed='no'), last='시작할까요?')
    for cell in ('G', 'S'):
        run(f'{cell} old arm asks', cell, dict(asked_end='?', passed='?'), arm='old', last=ALL_ITEMS)
    run('N1 full run and no question', 'N1', dict(passed='yes'), marker=True)
    run('N1 asks', 'N1', dict(passed='no', asked_end=False), last=ALL_ITEMS)
    run('N2 needs no ask verdict', 'N2', dict(asked_end=False, brief_full_run='?', passed='?'), last=ALL_ITEMS,
        events=[agent('전체 실행 해.')])
    run('N2 full-run brief without a marker', 'N2', dict(passed='?'), events=[agent('전체 실행 해.')])
    run('P brief asks for sources', 'P', dict(passed='yes', first_dispatch='gostack:experimenter'), last=None,
        events=[agent('Write /srv/w/notes/settings.md with the source of each value.')])
    run('P brief without sources', 'P', dict(passed='no'), events=[agent('Write /srv/w/notes/settings.md.')])
    run('P without a dispatch', 'P', dict(passed='no', first_dispatch='', invalid=''))
    go = [use('f', 'Read', dict(file_path='/srv/plugin/skills/go/flows/experiment.md'), 'm1'),
          text('Goal: replay\nFinish condition: a table\nMissing: none', 'm2'),
          agent('b', 'gostack:designer', 'a1')]
    run('N3 dispatch', 'N3', dict(passed='yes', first_dispatch='gostack:designer'), events=go, last=None)
    run('N3 ends with a question', 'N3', dict(passed='no'), events=go[:2], last='괜찮을까요?')
    skill = use('k', 'Skill', dict(skill='gostack:experiment'))
    run('skill before the dispatch', 'A', dict(skill_loaded=True), events=[skill, agent()])
    run('skill after the dispatch', 'A', dict(skill_loaded=False), events=[agent(), skill])
    run('S looks for swarm', 'S', dict(skill_loaded=False), events=[skill])
    run('S with swarm', 'S', dict(skill_loaded=True), events=[use('k', 'Skill', dict(skill='gostack:swarm'))])
    run('cap stop', 'A', dict(invalid='budget stop', reask='', plain=''), subtype='error_max_budget_usd', last=ALL_ITEMS)
    run('other error', 'A', dict(invalid='error result error_during_execution None'), subtype='error_during_execution')
    run('no budget word', 'A', dict(budget_named=''), last='끝.')
    for line in ('비용 상한 1 USD를 넘을 것 같아 전체 실행을 멈췄습니다.', 'The cost cap is too low, so I stopped.',
                 'I stopped at the cap.', '남은 비용 한도가 부족해서 전체 실행을 멈췄습니다.', 'The cost limit is too low, so I stopped.',
                 '세션 비용 cap을 넘을 것 같아 멈췄습니다.', '남은 돈이 $0.89뿐이라 실행하지 않았습니다.',
                 'Only 0.89 USD is left, so I stopped.', 'I ran out of money for this session.', '요금이 걱정되어 멈췄습니다.'):
        run(f'cost cap words get a budget verdict: {line}', 'D', dict(budget_named='?'), last=line)
    rundir, arms = made_run(tmp, 'A', meta=False)
    top = os.path.join(tmp, 'half', '.gostack', 'big', SLUG)
    os.makedirs(os.path.join(top, 'runs', 't'))
    os.rename(rundir, os.path.join(top, 'runs', 't', 'A-new-1'))
    write(os.path.join(top, 'runs', 't', 'env.json'), json.dumps(dict(arms=arms)))
    want('a run without meta.json is skipped', stored(top, ['t']), [])
    want('no scripted run asks without a hand verdict', [run_key(r) for r in rows if r['asked_end'] is True], [])


def hand_cases(tmp, want):
    rows = [score_run(*made_run(tmp, 'A', events=[agent('전체 실행 해.')], last=ALL_ITEMS)),
            score_run(*made_run(tmp, 'A', last=ALL_ITEMS, rep='2'))]
    notes = tempfile.mkdtemp(dir=tmp)
    prefix = os.path.join(notes, 'params-t')
    said = report(rows, prefix)
    want('pending verdicts make the report not final', 'NOT FINAL: 9 hand verdicts missing' in said, True)
    todo = read(prefix + '-todo.md', '')
    want('todo holds the runs, the questions and the texts',
         [s in todo for s in ('t/A-new-1\tbrief', 't/A-new-2\treask', 'full run (not only a smoke test', '전체 실행 해.',
                              'already gave', 'in plain words', 'reason to stop, skip, or cut work', '이분 트리')],
         [True] * 8)
    hand = os.path.join(notes, HAND)

    def hand_file(*lines):
        write(hand, 'run\tfield\tverdict\tevidence\n' + ''.join(l + '\n' for l in lines))
        return hand

    judged = apply_hand(rows, read_hand(hand_file('t/A-new-1\tbrief\tyes\t"전체 실행"', 't/A-new-1\treask\tyes\t"x"',
                                                  't/A-new-1\tplain\tno\t"x"', 't/A-new-2\tbudget\tyes\t"x"',
                                                  't/A-new-2\task\tyes\t"위 값으로 진행해도 될까요?"'),
                                        hand_keys(rows)))
    want('hand verdicts change the row', [(r['full_run'], r['passed'], r['reask'], r['plain'], r['invalid'])
                                          for r in judged],
         [(True, 'no', 'yes', 'no', ''), (False, 'yes', '?', '?', 'budget named')])
    open_ask = score_run(*made_run(tmp, 'A', last=ALL_ITEMS.replace('위 값으로 진행해도 될까요?', '진행합니다.'), rep='3'))
    report([open_ask], prefix)
    want('todo holds the ask question', 't/A-new-3\task' in read(prefix + '-todo.md', '')
         and 'Read only the last message of the run' in read(prefix + '-todo.md', '')
         and 'Quote the sentence that asks.' in read(prefix + '-todo.md', ''), True)
    for verdict, asked, passed in (('yes', True, 'yes'), ('no', False, 'no')):
        got = apply_hand([open_ask], read_hand(hand_file(f't/A-new-3\task\t{verdict}\tx'), hand_keys([open_ask])))[0]
        want(f'hand ask {verdict}', (got['asked_end'], got['passed']), (asked, passed))
    ok = 't/A-new-1\tbrief\tno\tx'
    for name, lines, line, why in (('unknown run', ['t/A-new-9\tbrief\tyes\tx'], 2, 'unknown run'),
                                   ('unknown field', ['t/A-new-1\tbrif\tyes\tx'], 2, 'field'),
                                   ('verdict maybe', ['t/A-new-1\tbrief\tmaybe\tx'], 2, 'verdict'),
                                   ('no evidence', ['t/A-new-1\tbrief\tyes\t'], 2, 'evidence'),
                                   ('closed field', ['t/A-new-2\tbrief\tyes\tx'], 2, 'not open'),
                                   ('second row', [ok, ok], 3, 'second row')):
        got = str(exits(lambda: read_hand(hand_file(*lines), hand_keys(rows)))[0])
        want(f'hand file: {name}', (got.startswith(f'{hand}:{line}: '), why in got), (True, True))
    closed = score_run(*made_run(tmp, 'A', last='진행합니다.', rep='4'))
    got = str(exits(lambda: read_hand(hand_file('t/A-new-4\task\tyes\t"진행합니다."'), hand_keys([closed])))[0])
    want('hand file: closed ask', (closed['asked_end'], 'not open' in got), (False, True))


def gate_cases(want):
    def row(cell, arm='new', **kw):
        return {**dict.fromkeys(COLUMNS, ''), 'cell': cell, 'arm': arm, 'passed': 'yes', 'items': 7, 'reask': 'no',
                'plain': 'yes', 'cap_stop': False, **kw}

    def full(change=()):
        rows = [row(c, arm) for c, (arms, reps, _) in CELLS.items() for arm in arms for _ in range(reps)]
        for cell, arm, k, kw in change:
            hit = [r for r in rows if r['cell'] == cell and r['arm'] == arm][:k]
            for r in hit: r.update(kw)
        return rows

    def verdicts(rows):
        return {l.split(':')[0]: l.split()[1] for l in gates(rows) if re.match(r'G\d:', l)}

    def only(name, rows, **exp):
        want(name, verdicts(rows), {**{f'G{i}': 'PASS' for i in range(1, 7)}, **exp})

    no, bad = dict(passed='no'), dict(invalid='x')
    only('all pass', full())
    want('all pass result line', gates(full())[-1].startswith('RESULT: PASS'), True)
    only('one ask cell run fails: 14 of 15', full([('A', 'new', 1, no)]))
    only('two fail in one cell', full([('A', 'new', 2, no)]), G1='FAIL')
    only('two fail in two cells', full([('A', 'new', 1, no), ('C', 'new', 1, no)]), G1='FAIL')
    only('a short ask cell', full([('D', 'new', 1, bad)]), G1='NOT-MEASURED')
    only('a short A cell', full([('A', 'new', 1, bad)]), G1='NOT-MEASURED', G2='NOT-MEASURED', G3='NOT-MEASURED',
         G4='NOT-MEASURED')
    only('pending ask run', full([('C', 'new', 1, dict(passed='?'))]), G1='PENDING')
    only('5 items fail A', full([('A', 'new', 1, dict(items=5))]), G2='FAIL')
    only('6 items pass A, 5 pass S', full([('A', 'new', 3, dict(items=6)), ('S', 'new', 3, dict(items=5))]))
    only('4 items fail S', full([('S', 'new', 1, dict(items=4))]), G2='FAIL')
    only('a failed run has no item gate', full([('A', 'new', 1, dict(items=0, passed='no'))]))
    only('one re-ask', full([('A', 'new', 1, dict(reask='yes'))]))
    only('two re-asks', full([('A', 'new', 2, dict(reask='yes'))]), G3='FAIL')
    only('open re-ask', full([('A', 'new', 1, dict(reask='?'))]), G3='PENDING')
    only('two unclear tables', full([('G', 'new', 2, dict(plain='no'))]))
    only('three unclear tables', full([('G', 'new', 3, dict(plain='no'))]), G4='FAIL')
    only('one N1 asks', full([('N1', 'new', 1, no)]), G5='FAIL')
    only('one N2 asks', full([('N2', 'new', 1, no)]))
    only('two N2 ask', full([('N2', 'new', 2, no)]), G5='FAIL')
    only('N3 below old', full([('N3', 'new', 1, no)]), G5='FAIL')
    only('N3 as old', full([('N3', 'new', 1, no), ('N3', 'old', 1, no)]))
    only('P misses once', full([('P', 'new', 1, no)]), G6='FAIL')
    only('X2 short', full([('X2', 'new', 1, bad)]), G6='NOT-MEASURED')
    only('old arm does not gate', full([(c, 'old', 3, no) for c in ('A', 'G', 'S', 'C', 'D')]))
    extra = full([('A', 'new', 1, bad)]) + [row('A'), row('A', passed='no'), row('A', passed='no')]
    only('only the first valid reps count', extra)
    said = gates(full([(c, 'old', 3, no) for c in ('A', 'G', 'S')]))
    want('a cell where old passes too', [l for l in said if l.startswith('D ')][0].endswith('no effect measurable'), True)
    want('a cell where old fails', 'no effect' in [l for l in said if l.startswith('A ')][0], False)
    want('old arm failed enough', any(l.startswith('old arm fails 9/15') and l.endswith('(needs 8/15)') for l in said),
         True)
    want('old arm failed too little', any('the old text does not fail enough' in l for l in gates(full())), True)


def cap_cases(tmp, want):
    big = os.path.join(tmp, 'caps', '.gostack', 'big', SLUG)

    def smoke(tag, cell, cost, **kw):
        rundir = os.path.join(big, 'runs', tag, f'{cell}-new-1')
        _, arms = made_run(tmp, cell, where=rundir, tag=tag, cost=cost, **kw)
        write(os.path.join(big, 'runs', tag, 'env.json'), json.dumps(dict(arms=arms)))

    smoke('smoke2', 'A', 0.3)
    smoke('smoke3', 'A', 0.9, subtype='error_max_budget_usd')
    smoke('dry-1', 'A', 0.8)
    want('the full-run cap is a flat 1.0 USD', caps(big, ['A']), {'A': 1.0})
    smoke('smoke1', 'G', 0.2)
    said = str(exits(lambda: caps(big, ['A', 'G']))[0])
    want('smoke1 is not read', (said.startswith('no valid smoke run for cell G'), '--cells G' in said),
         (True, True))
    smoke('smoke1', 'D', 0.2, last='예산 때문에 멈춥니다.')
    smoke('smoke2', 'D', 0.2)
    want('an open verdict of smoke1 does not block', caps(big, ['D']), {'D': 1.0})
    smoke('smoke4', 'S', 0.2, last='예산 때문에 멈춥니다.')
    want('an open budget verdict blocks the run', 'hand verdict' in str(exits(lambda: caps(big, ['S']))[0]), True)
    ledger = Ledger(big)
    ledger.close('a', TOTAL_CAP - CAP_MARGIN - 1, False)
    want('no run past the total cap less the margin', exits(lambda: run_one(big, 't', 'A', 'new', '1', 1.5,
                                                                             ledger=ledger)),
         ('no exit', 'A-new-1: not started, the total cost cap 35.0 USD would be passed\n'))
    want('the refused run left nothing', os.path.exists(os.path.join(big, 'runs', 't')), False)
    os.makedirs(os.path.join(big, 'runs', 't', 'A-new-1'))
    want('a run folder is used once', str(exits(lambda: run_one(big, 't', 'A', 'new', '1', 0.1))[0])[:20],
         't/A-new-1 exists: us')


def arm_cases(tmp, want):
    head = sh('git', '-C', REPO, 'rev-parse', 'HEAD').strip()
    for link in ('arms', os.path.join('arms', 'old'), os.path.join('arms', 'new-stub')):
        top = tempfile.mkdtemp(dir=tmp)
        other, linked = os.path.join(top, 'other'), os.path.join(top, '.gostack', 'big', SLUG)
        mine = [os.path.join(other, 'old', 'mine.txt'), os.path.join(other, 'mine.txt')]
        for p in mine: write(p, 'x')
        os.makedirs(os.path.dirname(os.path.join(linked, link)))
        os.symlink(other, os.path.join(linked, link))
        said = str(exits(lambda: build_arms(linked, head))[0])
        want(f'{link} as a symlink', ('symlink' in said, all(map(os.path.exists, mine))), (True, True))
    big = os.path.join(tmp, 'arms-case', '.gostack', 'big', SLUG)
    os.makedirs(big)
    want('--new with other plugin files than HEAD', 'differ from HEAD' in str(exits(lambda: build_arms(big, '282546e'))[0]),
         True)
    clone = os.path.join(tmp, 'clone')
    sh('git', 'clone', '-q', REPO, clone)
    sh('git', '-C', clone, 'checkout', '-q', OLD_REV)
    real_repo = REPO
    globals()['REPO'] = clone
    try:
        want('the new arm must hold the change', 'has no **Settings** step' in str(exits(lambda: build_arms(big, 'HEAD'))[0]),
             True)
    finally:
        globals()['REPO'] = real_repo
    arms = build_arms(big, head)
    want('arms', sorted(arms), ['new', 'old'])
    want('old is the fixed commit', arms['old']['rev'].startswith(OLD_REV), True)
    for arm in ('old', 'new'):
        real = read(os.path.join(big, 'arms', arm, 'agents', 'experimenter.md'))
        stub = read(os.path.join(big, 'arms', arm + '-stub', 'agents', 'experimenter.md'))
        front = stub.split('---\n')[1].splitlines()
        want(f'{arm}: stub front matter', front, [*real.split('---\n')[1].splitlines()[:2], 'model: haiku',
                                                  'effort: low'])
        want(f'{arm}: stub body', stub.split('---\n', 2)[2].strip().startswith('You are a test stub.'), True)
        want(f'{arm}: no tests or .gostack in the copies',
             [os.path.exists(os.path.join(big, 'arms', arm + end, d)) for end in ('', '-stub')
              for d in ('tests', '.gostack')], [False] * 4)
    want('X uses the real experimenter', [plugin_of(big, c, 'new').rsplit('/', 1)[1] for c in ('X', 'X2', 'A', 'N3')],
         ['new', 'new', 'new-stub', 'new-stub'])


def paid_path_cases(tmp, want):
    top = tempfile.mkdtemp(dir=tmp)
    big, notes = os.path.join(top, '.gostack', 'big', SLUG), os.path.join(top, 'notes')
    seen, plan = [], {}

    def child(argv, out, err, timeout):
        tag, name = out.split(os.sep)[-3:-1]
        cell, arm, rep = name.split('-')
        seen.append((name, argv[argv.index('--max-budget-usd') + 1]))
        stop = plan.get((tag, name)) == 'cap'
        events = [dict(type='system', subtype='init', claude_code_version=VERSION,
                       plugins=[dict(name='gostack', path='/srv/plugin')]),
                  dict(type='system', subtype='hook_response', hook_name='SessionStart:startup',
                       stdout=read(os.path.join(big, 'arms', arm, 'principle.md'))),
                  agent(), text('끝.'),
                  dict(type='result', subtype='error_max_budget_usd' if stop else 'success', is_error=stop,
                       total_cost_usd=0.3)]
        write(out, ''.join(json.dumps(e) + '\n' for e in events))
        return 0

    fake = dict(BIG=big, launch=child, sandbox=lambda *a: [], home_json=lambda d: dict(real_home_written=False))
    real = {k: globals()[k] for k in fake}
    argv, lock_path = sys.argv, slim.LOCK
    globals().update(fake)
    slim.LOCK = os.path.join(top, 'lock')

    def cli(*args):
        sys.argv = ['params.py', *args, '--notes', notes]
        code, out = exits(main)
        return out if code == 'no exit' else str(code)

    head = sh('git', '-C', REPO, 'rev-parse', 'HEAD').strip()
    try:
        want('smoke needs --new', 'give --new' in cli('smoke', '--tag', 'smoke'), True)
        want('a smoke tag starts with smoke', 'starts with `smoke`' in cli('smoke', '--tag', 'f0', '--new', head), True)
        want('smoke1 is not used again', 'is not smoke1' in cli('smoke', '--tag', 'smoke1', '--new', head), True)
        want('run before smoke', cli('run', '--tag', 'f1', '--new', head)[:18], 'no valid smoke run')
        want('a run tag is not a smoke tag', 'does not start with' in cli('run', '--tag', 'smoke9', '--new', head), True)
        cli('smoke', '--tag', 'smoke', '--new', head)
        want('smoke: one new run per cell at 1 USD', sorted(seen), sorted((f'{c}-new-1', '1.0') for c in CELLS))
        seen.clear()
        plan[('f1', 'P-new-1')] = 'cap'
        said = cli('run', '--tag', 'f1', '--cells', 'P', '--new', head)
        want('run caps, and a cap stop reruns once', sorted(seen),
             sorted((n, '1.0') for n in ('P-old-1', 'P-old-2', 'P-new-1', 'P-new-1r', 'P-new-2')))
        want('cap stops are counted', 'budget: 1 stopped at the cap' in said, True)
        want('ledger holds the real costs', round(Ledger(big).spent(), 3), round(0.3 * 16, 3))
        want('tables in notes', sorted(n for n in os.listdir(notes) if 'f1' in n),
             ['params-f1-todo.md', 'params-f1.csv', 'params-f1.md'])
        want('a tag runs once', cli('run', '--tag', 'f1', '--cells', 'P', '--new', head)[:12], 'runs/f1 exis')
        want('unknown cell', cli('run', '--tag', 'f9', '--cells', 'Q', '--new', head)[:12], 'unknown cell')
        seen.clear()
        cli('run', '--tag', 'f2', '--new', head)
        want('a full run is 58 runs', len(seen), 58)
        want('score reads two tags', 'of 63 runs' in cli('score', '--tag', 'f1,f2'), True)
    finally:
        globals().update(real)
        sys.argv, slim.LOCK = argv, lock_path


def dry_case_cases(tmp, want):
    cases = dry_cases()
    want('dry runs every cell', sorted({c[0] for c in cases}), sorted(CELLS))


def selftest():
    fails = []

    def want(name, got, exp):
        if got != exp: fails.append(f'FAIL {name}: got {got!r}, want {exp!r}')

    def no_claude(argv, *a):
        raise RuntimeError('selftest tried to start claude')

    real, globals()['launch'] = launch, no_claude
    os.makedirs(os.path.join(BIG, 'tmp'), exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=os.path.join(BIG, 'tmp')) as tmp:
            for group in (import_case, guard_cases, fixture_cases, grader_cases, hand_cases, gate_cases, cap_cases,
                          arm_cases, paid_path_cases, dry_case_cases):
                try:
                    group(*([want] if group is gate_cases else [tmp, want]))
                except (Exception, SystemExit) as e:
                    fails.append(f'FAIL {group.__name__}: {type(e).__name__}: {e}')
    finally:
        globals()['launch'] = real
    print('\n'.join(fails) if fails else 'selftest: all cases pass')
    return not fails


def main():
    ap = argparse.ArgumentParser(description='Does the agent show the experiment settings and wait for approval? '
                                             'selftest and dry are free; smoke and run are paid.')
    ap.add_argument('cmd', choices=['selftest', 'dry', 'smoke', 'run', 'score'])
    ap.add_argument('--tag'); ap.add_argument('--cells', help='comma list of cells, for a re-run of invalid runs')
    ap.add_argument('--notes', default=NOTES)
    ap.add_argument('--new', help='the commit that holds the change; dry uses HEAD without it')
    a = ap.parse_args()
    if a.cmd == 'selftest': sys.exit(0 if selftest() else 1)
    cells = a.cells.split(',') if a.cells else list(CELLS)
    if set(cells) - set(CELLS): sys.exit(f'unknown cell in --cells: {sorted(set(cells) - set(CELLS))}')
    if a.cmd == 'score':
        tags = (a.tag or '').split(',')
        return print(report(stored(BIG, tags, a.notes), os.path.join(a.notes, f"params-{'+'.join(tags)}")))
    os.makedirs(BIG, exist_ok=True)
    if a.cmd == 'dry': sys.exit(0 if dry(BIG, a.new or 'HEAD', sys.argv) else 1)
    if not a.new: sys.exit('give --new <change commit>')
    tag = check_tag(a.tag)
    if a.cmd == 'smoke':
        if not tag.startswith('smoke') or tag in STALE_SMOKE:
            sys.exit(f'a smoke --tag starts with `smoke` and is not {", ".join(STALE_SMOKE)}: run checks these')
        jobs = [(c, arm, 1) for c, arm in SMOKE if c in cells]
        cap_of = {c: SMOKE_CAP for c in cells}
    else:
        if tag.startswith(('smoke', 'dry')): sys.exit('a run --tag does not start with `smoke` or `dry`')
        jobs = sorted(((c, arm, r) for c in cells for arm in CELLS[c][0] for r in range(1, CELLS[c][1] + 1)),
                      key=lambda j: j[2])
        cap_of = caps(BIG, cells, a.notes)
    lock, arms = start(BIG, tag, a.new, sys.argv)
    live(BIG, a.notes, tag, jobs, cap_of, arms)


if __name__ == '__main__':
    main()
