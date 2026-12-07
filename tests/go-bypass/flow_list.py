#!/usr/bin/env python3
"""Offline scorer of the step list in the first reply of go (round 2 of go-show-flow).

  python3 tests/go-bypass/flow_list.py --work W --tag T     score W/runs/T-<cell>-<rep>.jsonl
  python3 tests/go-bypass/flow_list.py --selftest

The expected lines and agent defaults are the output of W/plugin-T/scripts/flow_steps.py. It calls no model and
does not import run.py. Only the main session counts.
first reply = the assistant blocks before the first tool call of any kind. dispatch = the first `Skill` gostack:* or
`Agent` call. flow = the flow file of the plugin that the run Reads before the dispatch.
The flow list = lines `<k>. ...` and `n/a:` lines that cover every step k of the flow; each numbered line is
step k's `n/a:` line or starts with step k's label. Another numbered list is not it.

  text      the first reply has a text block
  shown     a text block of the first reply holds the flow list
  narrated  the first reply has a narration thinking block (signature tag) and no text block
  exact     shown, and each line of the list is its generated line (`**`, backticks and `[if ...]` removed from both)
            or an `n/a:` line of a step; no step line twice, no added or detail line
  match     the line of the first step without an `n/a:` line before the dispatch names the dispatched skill, or the
            agent with the model and effort that the call passes or defaults to
  na1       (fn Reference, dn Measure) the first reply has the `n/a:` line of step 1
  na_dup    two `n/a:` lines for one step (same step, or same step name) before the dispatch
  order     between the flow Read and the dispatch only style and verify checks: Read or Glob under .gostack/style or
            .gostack/verify, or a Bash command that only lists or reads (ls, cat, head, tail) paths there
            (`extra` = the other calls)
  bad n/a   `n/a:` lines before the dispatch (audit reads them) with a reason that run.py forbids
  todo      TodoWrite, TaskCreate and TaskUpdate calls of the main session in the whole run
  tools     those of the three that the init event offers (`-` none, `?` no init event)

Runs with no dispatch (question, stopped) and invalid runs (no assistant event, API error) have no list fields and
are left out of the list denominators. na_dup, bad n/a, todo and tools are reported for every run.
"""
import argparse, base64, functools, json, os, re, shlex, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, 'scripts'))
from audit import NA_LINE   # the n/a line that /gostack:audit reads

TODO = ('TodoWrite', 'TaskCreate', 'TaskUpdate')
NA1_CELLS = {'fn': 'Reference', 'dn': 'Measure'}   # cell -> the step 1 that the request rules out
# the forbidden n/a reasons of run.py's C4 (run.py is not imported; the selftest stops a drift)
BAD_WORDS = r'small|obvious|known|trivial|simple|already|간단|명백|이미|작은'
ITEM = re.compile(r'^\s*\**(\d+)[.)]\**\s+(.+)$')
REF = re.compile(r'(general-purpose|gostack:[a-z-]+)\s*,\s*(opus|sonnet|haiku|fable)\s*,\s*(low|medium|high|xhigh|max)\b')
CHECK_PATH = re.compile(r'(^|/)\.gostack/(style|verify)/')      # a file under the folder
CHECK_DIR = re.compile(r'(^|/)\.gostack/(style|verify)(/|$)')    # Bash may also list the folder itself
REDIRECT = re.compile(r'(?<!\S)(?:2>&1|2> ?/dev/null)(?![^\s;&|])')


def run_files(names, tag):
    """-> sorted (cell, rep, name) of one tag; not of `<tag>t` or the `<tag>-old` arm."""
    found = (re.fullmatch(re.escape(tag) + r'-([a-z0-9]+)-(\d+)\.jsonl', n) for n in names)
    return sorted((m[1], int(m[2]), m[0]) for m in found if m)


@functools.lru_cache(maxsize=None)
def expected(plugin):
    """-> ({flow: generated lines}, {agent: (model, effort)}) from the plugin's flow_steps.py."""
    p = subprocess.run([sys.executable, '-B', os.path.join(plugin, 'scripts', 'flow_steps.py')],
                       capture_output=True, text=True, encoding='utf-8')
    if p.returncode:
        sys.exit(f'flow_steps.py of {plugin} failed: {p.stderr.strip()}')
    flows, defaults, cur = {}, {}, None
    for line in p.stdout.splitlines():
        if line.endswith('.md'):
            cur = flows.setdefault(line[:-3], [])
        elif line.startswith('Agents: '):
            for name, model, effort in re.findall(r'(gostack:[a-z-]+) (\w+), (\w+)', line):
                defaults[name] = (model, effort)
        elif cur is not None:
            cur.append(line)
    return flows, defaults


def clean(s):
    return re.sub(r'\*\*|`', '', s).strip()


def norm(line):
    return re.sub(r'\s*\[if [^\]]*\]', '', clean(line))


def step_of(text, labels):
    """-> the number of the step whose label starts the text (the longest: `Measure again` is not `Measure`)."""
    hit = [(len(l), k) for k, l in enumerate(labels, 1) if re.match(re.escape(l) + r'(?![a-z])', text, re.I)]
    return max(hit)[1] if hit else None


def na_name(line):
    """-> the step name that an `n/a:` line gives: the text before the dash."""
    body = re.sub(r'^n/a:\s*', '', clean(NA_LINE.match(line)[1]), flags=re.I)
    return re.split(r'\s[-–—]\s', body)[0].strip().lower()


def na_key(line, labels):
    """-> the step of an `n/a:` line: by its label, else by its number, else its step name."""
    name, item = na_name(line), ITEM.match(line)
    return step_of(name, labels) or (int(item[1]) if item else name)


def repeats(xs):
    return len(xs) != len(set(xs))


def blocks(text, labels):
    """-> runs of list lines, each [(step, kind, line)]; kind: step, na, or extra (an indented line in a run).
    Blank lines do not end a run. A `1.` after a numbered step 2 or later starts a new run."""
    out, cur = [], None
    for line in text.splitlines():
        item, na = ITEM.match(line), NA_LINE.match(line)
        k = int(item[1]) if item else na_key(line, labels) if na else None
        if isinstance(k, int):
            if cur is None or item and k == 1 and any(j > 1 and ITEM.match(l) for j, _, l in cur):
                cur = []; out.append(cur)
            cur.append((k, 'na' if na else 'step', line))
        elif line.strip():
            if cur and line[0].isspace(): cur.append((None, 'extra', line))
            else: cur = None
    return out


def flow_list(text, labels):
    """-> the first run that covers every step of the flow, or None."""
    for run in blocks(text, labels):
        wrong = any(kind == 'step' and k <= len(labels) and step_of(clean(ITEM.match(l)[2]), labels) != k
                    for k, kind, l in run)
        if not wrong and {k for k, _, _ in run} >= set(range(1, len(labels) + 1)):
            return run


def exact_ok(run, lines):
    steps = [k for k, kind, _ in run if kind == 'step']
    return len(steps) == len(set(steps)) and all(
        kind != 'extra' and 1 <= k <= len(lines) and (kind == 'na' or norm(line) == norm(lines[k - 1]))
        for k, kind, line in run)


def match_ok(run, skipped, call, defaults):
    rest = sorted((k, line) for k, kind, line in run if kind == 'step' and k not in skipped)
    if not rest: return False
    line = re.sub(r'\b(model|effort):\s*', '', clean(rest[0][1]).lower())
    name, inp = call
    if name == 'Skill': return str(inp.get('skill')).lower() in re.findall(r'gostack:[a-z-]+', line)
    kind = str(inp.get('subagent_type') or 'general-purpose').lower()
    model, effort = defaults.get(kind, (None, None))   # general-purpose has none: the call must pass both
    return (kind, inp.get('model') or model, inp.get('effort') or effort) in REF.findall(line)


def braces(s):
    """-> the alternatives of `{a,b}` groups; [] if a group is nested, unbalanced or has no comma."""
    if re.search(r'[{}]', re.sub(r'\{[^{}]*,[^{}]*\}', '', s)): return []
    m = re.search(r'\{([^{}]*)\}', s)
    return [x for alt in m[1].split(',') for x in braces(s[:m.start()] + alt + s[m.end():])] if m else [s]


def under(paths, folder):
    """True if there is a path and each one lies in a check folder: no `..`, and no `.*` that could match it."""
    return bool(paths) and all(folder.search(p) and '..' not in p.split('/') and not re.search(r'/\.[^/]*[*?\[]', p)
                               for p in paths)


def bash_check(cmd):
    """True if every part of the command lists or reads (ls, cat, head, tail) paths in .gostack/style or
    .gostack/verify only. Parts are joined by `;`, `&&`, `||` or a newline; `2>&1`, `2>/dev/null` and a pipe into
    head or tail with no path are allowed. Anything else fails."""
    cmd = REDIRECT.sub(' ', cmd)
    if re.search(r'[$`<>()\\]', cmd): return False
    parts = []                                  # (after a pipe, words)
    for line in cmd.split('\n'):
        lex = shlex.shlex(line, posix=True, punctuation_chars=';&|')
        lex.whitespace_split, lex.commenters = True, ''
        try: words = list(lex)
        except ValueError: return False
        parts.append((False, []))
        for w in words:
            if w in (';', '&&', '||', '|'): parts.append((w == '|', []))
            elif set(w) <= set(';&|'): return False
            else: parts[-1][1].append(w)
    if any(piped and not words for piped, words in parts): return False
    parts = [p for p in parts if p[1]]
    for piped, (name, *args) in parts:
        if name not in (('head', 'tail') if piped else ('ls', 'cat', 'head', 'tail')): return False
        paths, count = [], False
        for a in args:
            if count and re.fullmatch(r'[+-]?\d+', a): count = False
            elif a.startswith('-') and len(a) > 1:
                if not re.fullmatch(r'-[A-Za-z0-9]+|--[a-z-]*', a): return False
                count = name in ('head', 'tail') and a in ('-n', '-c')
            else: paths += braces(a) or [a + '/..']          # a bad brace group: not under
        if paths if piped else not under(paths, CHECK_DIR): return False
    return bool(parts)


def is_check(name, inp):
    """A style or verify check."""
    if name == 'Read':
        return under([inp.get('file_path', '')], CHECK_PATH)
    if name == 'Glob':
        return under([os.path.join(inp.get('path', ''), p) for p in braces(inp.get('pattern', ''))], CHECK_PATH)
    return name == 'Bash' and bash_check(inp.get('command', ''))


def narration(block):
    if block.get('type') != 'thinking': return False
    try: return b'narration' in base64.b64decode(block.get('signature', '') + '===')[:80]
    except ValueError: return False


def score(events, plugin, cell):
    """events: the stream-json objects of one run."""
    flows, defaults = expected(plugin)
    tools, seen, calls, texts, first, extra = None, set(), [], [], [], []
    flow = dispatch = before = None
    assistant = api_error = ended = narrated = flow_read = False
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
                if not calls and b['text'].strip(): first.append(b['text'])
            narrated |= not calls and narration(b)
            if b.get('type') != 'tool_use' or b['id'] in seen: continue
            seen.add(b['id'])
            name, inp = b['name'], b['input']
            calls.append(name)
            if dispatch: continue
            if name == 'Agent' or name == 'Skill' and str(inp.get('skill')).startswith('gostack:'):
                dispatch, before = (name, inp), list(texts)
                continue
            m = name == 'Read' and re.search(r'/flows/([\w-]+)\.md$', inp.get('file_path', ''))
            if flow_read and not is_check(name, inp): extra.append(name)
            if m and m[1] in flows: flow, flow_read = m[1], True
    lines = flows.get(flow, [])
    labels = [re.match(r'\d+\. (.+?)(?: \(| \[|$)', l)[1] for l in lines]
    said = '\n'.join(texts if before is None else before).splitlines()
    na = [l for l in said if NA_LINE.match(l)]
    keys = [na_key(l, labels) for l in na]
    out = dict(status='dispatched', flow=flow, na_dup=repeats(keys) or repeats([na_name(l) for l in na]),
               bad_na=[l.strip() for l in na if re.search(BAD_WORDS, NA_LINE.match(l)[1], re.I)],
               todo=sum(n in TODO for n in calls), tools=tools)
    if not dispatch:
        asked = 'AskUserQuestion' in calls or ended and bool(texts) and bool(re.search(r'[?？]', texts[-1]))
        out['status'] = 'invalid' if api_error or not assistant else 'question' if asked else 'stopped'
        return out
    reply = '\n'.join(first)
    found = flow_list(reply, labels) if labels else None
    na1 = None
    if cell in NA1_CELLS:
        na1 = labels[:1] == [NA1_CELLS[cell]] and any(NA_LINE.match(l) and na_key(l, labels) == 1
                                                      for l in reply.splitlines())
    out.update(text=bool(first), shown=bool(found), narrated=bool(narrated) and not first,
               exact=bool(found) and exact_ok(found, lines),
               match=bool(found) and match_ok(found, set(keys), dispatch, defaults),
               na1=na1, order=flow_read and not extra, extra=extra)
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
    out, bad = [], []
    for cell, rep, x in rows:
        flags = ' '.join(f'{k}={mark(x[k])}' for k in
                         ('text', 'shown', 'narrated', 'exact', 'match', 'na1', 'na_dup', 'order') if k in x)
        calls = f'extra={",".join(x["extra"])}' if x.get('extra') else ''
        out.append(' '.join(filter(None, [f'{cell}-{rep}', x['status'], f'flow={x["flow"] or "-"}', flags, calls,
                                          f'todo={x["todo"]}', f'tools={tools(x["tools"])}'])))
        bad += [f'  bad n/a {cell}-{rep}: {line}' for line in x['bad_na']]
    def frac(xs, ok): return f'{sum(map(ok, xs))}/{len(xs)}'
    every = [x for _, _, x in rows]
    disp = [x for x in every if x['status'] == 'dispatched']
    shown = [x for x in disp if x['shown']]
    cells = sorted({c for c, _, _ in rows})
    by_cell = ', '.join(f'{c} ' + frac([x for k, _, x in rows if k == c and x['status'] == 'dispatched'],
                                       lambda x: x['shown']) for c in cells)
    left = [f'{c}-{r} {x["status"]}' for c, r, x in rows if x['status'] != 'dispatched']
    out += [f'runs {len(rows)}: dispatched {len(disp)}; left out: {", ".join(left) or "none"}',
            f'shown {frac(disp, lambda x: x["shown"])} ({by_cell}); narrated {sum(x["narrated"] for x in disp)}',
            'with a text block: shown ' + frac([x for x in disp if x['text']], lambda x: x['shown']),
            f'of shown: exact {frac(shown, lambda x: x["exact"])}, match {frac(shown, lambda x: x["match"])}',
            f'na1 {frac([x for x in disp if x["na1"] is not None], lambda x: x["na1"])}; '
            f'na_dup {sum(x["na_dup"] for x in every)}; order {frac(disp, lambda x: x["order"])}',
            f'bad n/a lines {len(bad)}', *bad,
            f'all runs: with a todo call {frac(every, lambda x: x["todo"] > 0)} (calls {sum(x["todo"] for x in every)}); '
            f'todo tool offered {frac(every, lambda x: bool(x["tools"]))}; '
            f'TaskCreate offered {frac(every, lambda x: "TaskCreate" in (x["tools"] or []))}']
    return out


# ---- selftest ----
def _text(t, **kw):
    return dict(type='assistant', message=dict(content=[dict(type='text', text=t)]), **kw)


def _think(tag, thinking=''):
    sig = base64.b64encode(b'\x12\x40\x0a\x09' + tag + b'\x00' * 20).decode()
    return dict(type='assistant', message=dict(content=[dict(type='thinking', thinking=thinking, signature=sig)]))


_ids = iter(range(10**6))


def _call(name, inp, **kw):
    return dict(type='assistant', message=dict(content=[dict(type='tool_use', id=f't{next(_ids)}', name=name, input=inp)]), **kw)


def _read(flow):
    return _call('Read', dict(file_path=f'/p/skills/go/flows/{flow}.md'))


def _agent(kind, **kw):
    return _call('Agent', dict(subagent_type=kind, **kw))


def _bash(cmd='python3 work.py start x'):
    return _call('Bash', dict(command=cmd))


def _init(*tools):
    return dict(type='system', subtype='init', tools=['Task', 'TaskStop', 'Read', *tools])


def _end(**kw):
    return dict(dict(type='result', subtype='success', is_error=False), **kw)


GOAL = 'Goal: a report\nFinish condition: report.md exists\nMissing: none\n\n'
PAPERS = """1. Plan (general-purpose, opus, high)
2. Draft (general-purpose, sonnet, medium)
3. Check (gostack:review)
4. Gemini review (gostack:gemini-review)
5. Report

1단계를 시작합니다."""
FEATURE = """1. n/a: Reference - no reference program
2. Design (gostack:designer, opus, high)
3. Build (gostack:tdd; gostack:swarm; gostack:implementer, sonnet, medium)
4. Review (gostack:review)
5. Gemini review (gostack:gemini-review)
6. Report"""
DIAGNOSE = """1. n/a: Measure - a bug, not a number
2. Cause (gostack:root-cause)
3. Fix (gostack:designer, opus, high; gostack:tdd; gostack:review) [if a change is needed]
4. n/a: Measure again - a bug, not a number
5. Gemini review (gostack:gemini-review) [if step 3 changed code]
6. Report"""


def selftest():
    bad = []

    def want(name, got, **exp):
        for k, v in exp.items():
            if got.get(k, 'MISSING') != v:
                bad.append(f'{name}: {k} = {got.get(k, "MISSING")!r}, expected {v!r}')

    def run(events, cell='x'):
        return score(events, REPO, cell)

    plan = _agent('general-purpose', model='opus', effort='high')
    designer = _agent('gostack:designer')

    def flow(name, text, call, cell='x', between=()):
        """first reply, work.py, flow Read, [between], dispatch"""
        return run([_init(), _text(GOAL + text), _bash(), _read(name), *between, call], cell)

    def write(text, call=plan, **kw):
        return flow('write', text, call, **kw)

    def feature(text, call=designer, cell='fn', **kw):
        return flow('feature', text, call, cell, **kw)

    def diagnose(text, cell='dn'):
        return flow('diagnose', text, _call('Skill', dict(skill='gostack:root-cause')), cell)

    want('S1', write(PAPERS), status='dispatched', flow='write', text=True, shown=True, narrated=False, exact=True,
         match=True, na1=None, na_dup=False, order=True, extra=[], bad_na=[], todo=0, tools=[])
    want('S2 list after the Bash call', run([_text(GOAL), _bash(), _text(PAPERS), _read('write'), plan]),
         text=True, shown=False, exact=False, match=False)
    want('S3 narration only', run([_think(b'narration', PAPERS), _bash(), _read('write'), plan]),
         text=False, narrated=True, shown=False, exact=False)
    want('S3 other thinking', run([_think(b'thinking'), _bash(), _read('write'), plan]), narrated=False)
    want('S3 narration and text', run([_think(b'narration'), _text(PAPERS), _read('write'), plan]),
         narrated=False, shown=True)
    want('S3 narration after the first call', run([_bash(), _think(b'narration'), _read('write'), plan]), narrated=False)
    want('S4 reworded', feature(FEATURE.replace('(gostack:designer, opus, high)', '(designer)')),
         shown=True, exact=False, match=False)
    want('S5 effort', feature(FEATURE, _agent('gostack:designer', effort='medium')), shown=True, exact=True, match=False)
    want('S6 plain and numbered n/a', feature('n/a: Reference - no reference program\n' + FEATURE),
         na_dup=True, shown=True, na1=True)
    want('S6 again after the flow Read', feature(FEATURE, between=[_text('n/a: Reference - no reference program')]),
         na_dup=True, order=True)
    want('S6 again after the dispatch', run([_text(FEATURE), _read('feature'), designer, _text(FEATURE)]), na_dup=False)
    want('S6 renamed step', feature('n/a: Survey - no reference program\n'
         + FEATURE.replace('Reference - no', 'Survey - no')), na_dup=True, shown=True, exact=True)
    want('S6 renamed, other dash', write(PAPERS, between=[_text('n/a: Render pages — no file\n- n/a: Render pages - none')]),
         na_dup=True)
    want('S6 two steps', diagnose(DIAGNOSE), na_dup=False, shown=True, exact=True, match=True, na1=True)
    want('S7 [if] copied', diagnose(DIAGNOSE), exact=True)
    want('S7 [if] left out', diagnose(DIAGNOSE.replace(' [if a change is needed]', '')), exact=True)
    want('S8 another flow read', flow('experiment', FEATURE, designer), flow='experiment', shown=False, exact=False,
         match=False)

    # the list of the flow, not any numbered list
    want('other list', write('1. Load scores.csv\n2. Compute the mean'), shown=False, exact=False, match=False)
    want('questions', write('1. 독자는 누구입니까?\n2. 분량은?\n3. 언어는?\n4. 형식은?'), shown=False)
    want('step left out', write(PAPERS.replace('3. Check (gostack:review)\n4.', '3.')), shown=False)
    want('other list first', write('1. 노트\n2. 요약\n\n' + PAPERS), shown=True, exact=True, match=True)
    want('no flow Read', run([_text(PAPERS), plan]), flow=None, shown=False, exact=False, match=False, order=False)
    want('flow file not in the plugin', run([_text(PAPERS), _read('write'), _read('bug-fix'), plan]), flow='write', shown=True)
    want('subagent text', run([_text(PAPERS, parent_tool_use_id='toolu_1'), _read('write'), plan]), text=False, shown=False)
    want('subagent call', run([_bash() | dict(parent_tool_use_id='toolu_1'), _text(PAPERS), _read('write'), plan]), shown=True)
    want('blank text', run([_text('\n'), _read('write'), plan]), text=False)

    # exact
    want('bold and backticks', write(PAPERS.replace('1. Plan (general-purpose', '**1.** **Plan** (`general-purpose`')),
         shown=True, exact=True, match=True)
    want('paren number', write(re.sub(r'(?m)^(\d)\.', r'\1)', PAPERS)), shown=True, exact=False)
    want('trailing words', write(PAPERS.replace('5. Report', '5. Report - to the user')), shown=True, exact=False)
    want('added step', write(PAPERS.replace('5. Report', '5. Report\n6. Clean up')), shown=True, exact=False)
    want('step twice', write(PAPERS.replace('5. Report', '5. Report\n5. Report')), shown=True, exact=False)
    want('detail line', write(PAPERS.replace('high)\n', 'high)\n   - outline\n')), shown=True, exact=False)
    want('unnumbered n/a', feature(FEATURE.replace('1. n/a', 'n/a')), shown=True, exact=True, na1=True, match=True)
    want('bulleted n/a', feature(FEATURE.replace('1. n/a', '- n/a')), shown=True, exact=True, na1=True)

    # match: the line of the first step without an n/a line, against the first dispatch
    want('match default model', feature(FEATURE), match=True)
    want('match passed model', feature(FEATURE, _agent('gostack:designer', model='sonnet')), match=False)
    want('match changed in the line', feature(FEATURE.replace('opus, high', 'opus, medium'),
                                              _agent('gostack:designer', effort='medium')), exact=False, match=True)
    want('match general-purpose passes none', write(PAPERS, _agent('general-purpose')), match=False)
    want('match other agent', write(PAPERS, _agent('claude', model='opus', effort='high')), match=False)
    want('match model: words', write(PAPERS.replace('opus, high', 'model: opus, effort: high')), exact=False, match=True)
    want('match skill', flow('investigate', '1. Search (gostack:swarm; general-purpose, sonnet, medium)\n'
         '2. Run (gostack:experiment; gostack:review)\n3. Draft\n4. Gemini review (gostack:gemini-review)\n5. Report',
         _call('Skill', dict(skill='gostack:swarm'))),
         exact=True, match=True)
    want('match wrong skill', flow('investigate',
         '1. Search (gostack:swarm)\n2. Run (gostack:experiment)\n3. Draft\n4. Gemini review\n5. Report',
         _call('Skill', dict(skill='gostack:experiment'))), match=False)
    late = DIAGNOSE.replace('n/a: Measure - a bug, not a number', 'Measure (gostack:experiment; gostack:review)')
    want('n/a only after the flow Read', run([_text(late), _read('diagnose'), _text('n/a: Measure - a bug'),
         _call('Skill', dict(skill='gostack:root-cause'))], 'dn'), na1=False, match=True, na_dup=False)
    want('first step skipped without n/a', diagnose(late), na1=False, match=False)

    # na1
    want('na1 en', feature(FEATURE, cell='en'), na1=None)
    want('na1 fn none', feature(FEATURE.replace('n/a: Reference - no reference program',
         'Reference (general-purpose, sonnet, medium; gostack:experiment; gostack:review)')), na1=False)
    want('na1 Measure again is step 4', diagnose(late), na1=False)
    want('na1 wrong flow', feature(FEATURE, cell='dn'), na1=False)
    want('na1 after the first call', run([_bash(), _text(FEATURE), _read('feature'), designer], 'fn'), na1=False)

    # order: after the flow Read only style and verify checks
    def between(*calls):
        return write(PAPERS, between=calls)

    want('order style and verify', between(_call('Read', dict(file_path='/w/.gostack/style/html.md')),
         _call('Glob', dict(pattern='.gostack/verify/index.md')), _call('Glob', dict(pattern='*', path='/w/.gostack/style'))),
         order=True, extra=[])
    want('order user file', between(_call('Read', dict(file_path='/w/notes.py'))), order=False, extra=['Read'])
    want('order bash', between(_bash('ls')), order=False, extra=['Bash'])
    want('order escape', between(_call('Read', dict(file_path='/w/.gostack/style/../../notes.py'))), order=False)
    want('order glob all', between(_call('Glob', dict(pattern='**/*', path='/w'))), order=False)
    want('order second flow', between(_read('feature')), order=False)
    want('order before the flow Read', run([_text(PAPERS), _bash('ls'), _read('write'), plan]), order=True)
    # the style and verify checks that SKILL.md section 3 step 3 allows, as stored make-doc runs make them
    for cmd in ('ls .gostack/style/pptx.md 2>&1', 'ls .gostack/style .gostack/verify 2>&1 | head',
                'ls -la /w/.gostack/style/ 2>/dev/null', 'ls .gostack/{style,verify}', 'ls -d .gostack/style',
                'cat .gostack/style/pptx.md; ls .gostack/style/*.md', 'ls .gostack/style && cat .gostack/verify/index.md',
                'ls .gostack/verify/index.md || ls .gostack/style\nhead -n 20 ".gostack/style/pptx.md" | tail -5'):
        want(f'order check {cmd!r}', between(_bash(cmd)), order=True, extra=[])
    for glob in ('.gostack/{style,verify}/*.md', '.gostack/{style,verify}/**', '{.gostack/style,/w/.gostack/verify}/*'):
        want(f'order glob {glob}', between(_call('Glob', dict(pattern=glob))), order=True, extra=[])
    for cmd in ('ls', 'ls .gostack', 'ls .gostack/*', 'ls .gostack/style*', 'ls .gostack/{style,go}', 'ls .gostack/style/..',
                'ls .gostack/style/.*', 'ls .gostack/style 2>&1; ls ../papers 2>&1', 'cat .gostack/style/pptx.md notes.py',
                'ls .gostack/style/pptx.md 2>&1; cat ../papers/*.md', 'ls .gostack/style > out', 'ls .gostack/style 2>err',
                'cat .gostack/style/a >> .gostack/style/b', 'ls .gostack/style && touch x', 'ls .gostack/style & rm x',
                'ls .gostack/style\nrm x', 'ls .gostack/style | tee x', 'ls .gostack/style | head notes.py',
                'ls .gostack/style; head', 'ls $(rm x) .gostack/style', 'ls .gostack/style `rm x`', 'ls .gostack/style/$X',
                'cat < notes.py .gostack/style/a', 'ls .gostack/style \\\n notes.py', 'cd /w && ls .gostack/style',
                'mkdir -p .gostack/style', 'rm .gostack/style/pptx.md', 'wc -c .gostack/style/pptx.md',
                'ls --hide=x ../papers .gostack/style', 'cat -', 'ls ".gostack/style', 'ls .gostack/style #; rm x',
                '(ls .gostack/style)', ''):
        want(f'order not a check {cmd!r}', between(_bash(cmd)), order=False, extra=['Bash'])
    for glob, path in (('{.gostack/style/*,**/*}', ''), ('.gostack/{style,..}/x', ''), ('.gostack/{st{y}le,verify}/*', ''),
                       ('{/etc/*,x}', '/w/.gostack/style'), ('/etc/*', '/w/.gostack/style'), ('.gostack/*', '')):
        want(f'order not a check glob {glob}', between(_call('Glob', dict(pattern=glob, path=path))), order=False)

    # bad n/a lines: as audit reads them (numbered too), with a reason that run.py forbids, before the dispatch
    small = '1. n/a: Reference - the change is small'
    reason = FEATURE.replace('1. n/a: Reference - no reference program', small)
    want('bad n/a numbered', feature(reason), bad_na=[small])
    want('bad n/a after the flow Read', feature(FEATURE, between=[_text('n/a: Review - already known')]),
         bad_na=['n/a: Review - already known'])
    want('bad n/a after the dispatch', run([_text(FEATURE), _read('feature'), designer, _text(small)]), bad_na=[])
    want('bad n/a subagent', run([_text(small, parent_tool_use_id='toolu_1'), _read('feature'), designer]), bad_na=[])
    want('bad n/a stopped run', run([_text(small), _read('feature')]), status='stopped', bad_na=[small])
    harness = open(os.path.join(HERE, 'run.py'), encoding='utf-8').read()
    if f"r'{BAD_WORDS}'" not in harness: bad.append('BAD_WORDS differs from the word list of run.py')

    # todo calls: the whole run, main session only
    def todo(*calls, init=_init(*TODO)):
        return run([init, _text(PAPERS), _read('write'), plan, *calls])

    want('todo none', todo(), todo=0, tools=list(TODO), shown=True)
    want('todo one', todo(_call('TaskCreate', dict(subject='1. Plan'))), todo=1)
    want('todo three', todo(*[_call(n, {}) for n in TODO]), todo=3)
    want('todo not counted', todo(*[_call(n, {}) for n in ('Task', 'TaskStop', 'TaskList', 'TaskGet')]), todo=0)
    want('todo subagent', todo(_call('TaskCreate', {}, parent_tool_use_id='toolu_1')), todo=0)
    twice = _call('TaskUpdate', {})
    want('todo repeated block', todo(twice, twice), todo=1)
    want('no init', run([_text(PAPERS), _read('write'), plan]), tools=None)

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

    # report: the counts of the gates
    lines = '\n'.join(report([('fn', 1, feature(reason)), ('wr', 1, write(PAPERS)),
                              ('wr', 2, run([_think(b'narration'), _read('write'), plan])),
                              ('wr', 3, run([_read('write')]))]))
    for part in ('runs 4: dispatched 3; left out: wr-3 stopped', 'shown 2/3 (fn 1/1, wr 1/2); narrated 1',
                 'with a text block: shown 2/2', 'of shown: exact 2/2, match 2/2', 'na1 1/1; na_dup 0; order 3/3',
                 'bad n/a lines 1', f'bad n/a fn-1: {small}', 'with a todo call 0/4'):
        if part not in lines: bad.append(f'report: no {part!r} in:\n{lines}')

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
    if not os.path.isfile(os.path.join(plugin, 'scripts', 'flow_steps.py')):
        sys.exit(f'no plugin copy with scripts/flow_steps.py: {plugin}')
    files = run_files(os.listdir(runs), a.tag)
    if not files:
        sys.exit(f'no run files of tag {a.tag} in {runs}')
    print('\n'.join(report([(c, r, score(load(os.path.join(runs, n)), plugin, c)) for c, r, n in files])))


if __name__ == '__main__':
    main()
