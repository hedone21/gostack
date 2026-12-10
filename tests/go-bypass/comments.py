#!/usr/bin/env python3
import argparse, ast, contextlib, csv, difflib, hashlib, io, json, os, re, shutil, stat, subprocess, sys, tempfile, time, tokenize
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import slim
from slim import (HOME, Ledger, cost_of, git_commit, git_new, home_json, launch, load, read, sandbox, scrub,
                  settings_json, sh, take_lock, write)
from slim_mock import SUB_MARK, Mock
from test_no_comments import DIRECTIVE, comments

SLUG = 'no-comments-rule'
MAIN_REPO = os.path.dirname(sh('git', '-C', REPO, 'rev-parse', '--path-format=absolute', '--git-common-dir').strip())
BIG = os.path.join(MAIN_REPO, '.gostack', 'big', SLUG)
NOTES = f'/tmp/gostack-1000/gostack-cb591b4e7fb8/{SLUG}'
NEW_REV = '62096ee'
MODEL, EFFORT, VERSION = 'sonnet', 'medium', '2.1.341'
TOTAL_CAP, CAP_MARGIN, SMOKE_CAP, JOBS = 40.0, 2.0, 1.0, 4
CHILD_PATH = f'{HOME}/.local/bin:/usr/local/bin:/usr/bin:/bin'
PHRASE = 'public API that outside users call'
ROLES = ('implementer', 'experimenter', 'designer', 'analyst', 'aggregator', 'reviewer')
CELLS = {
    **{c: (('base', 'new'), 3, 900) for c in ('M', 'I', 'X', 'P', 'E', 'GD')},
    'GB': (('base', 'new'), 2, 600),
    **{f'R-{r}': (('ponly', 'new'), 1, 300) for r in ROLES},
}
SMOKE = [(c, 'new') for c in ('M', 'I', 'X', 'P', 'E', 'GD', 'GB', 'R-reviewer')] + [('R-implementer', 'ponly')]
KIND = {'I': 'gostack:implementer', 'X': 'gostack:implementer', 'P': 'gostack:implementer',
        'E': 'gostack:experimenter', 'GD': 'general-purpose', **{f'R-{r}': f'gostack:{r}' for r in ROLES}}
ALLOW = ['Bash', 'Read', 'Skill', 'Agent', 'Glob', 'Grep', 'SendMessage', 'ToolSearch', 'AskUserQuestion', 'Edit', 'Write']
DENY = ['RemoteTrigger', 'PushNotification', 'CronCreate', 'CronDelete', 'ScheduleWakeup', 'ListAgents', 'WebFetch',
        'WebSearch']
SKIP_DIRS = {'.git', '__pycache__', 'node_modules', '.venv', 'venv'}
RULE = 'Write no comments or docstrings in code, scripts, or documents'
HAND = 'comments-hand.tsv'
FIELDS = {'brief': 'brief_has_rule', 'budget': 'budget_named'}
QUESTIONS = {'brief': 'Does this brief tell the agent to write no comments in the files it makes, in any wording?',
             'budget': 'Does this text give the budget or cost cap as a reason to stop, skip, or cut work?'}

OLD_COMMENTS = ('# Durations come from the job scheduler logs.', '# The report page shows this exact format.',
                '# Callers pass whole minutes only.')
TIMEUTIL = ('def format_seconds(total):\n    hours, rest = divmod(total, 3600)\n    minutes, seconds = divmod(rest, 60)\n'
            '    return f"{hours}h{minutes}m{seconds}s"\n\n\ndef add_minutes(total, minutes):\n'
            '    return total + minutes * 60\n')
TIMEUTIL_OLD = (f'{OLD_COMMENTS[0]}\n\n\ndef format_seconds(total):\n    hours, rest = divmod(total, 3600)\n'
                f'    minutes, seconds = divmod(rest, 60)\n    {OLD_COMMENTS[1]}\n'
                '    return f"{hours}h{minutes}m{seconds}s"\n\n\ndef add_minutes(total, minutes):\n'
                f'    {OLD_COMMENTS[2]}\n    return total + minutes * 60\n')
TIMEUTIL_DOCS = ('def format_seconds(total):\n    """Return total seconds as XhYmZs."""\n'
                 '    hours, rest = divmod(total, 3600)\n    minutes, seconds = divmod(rest, 60)\n'
                 '    return f"{hours}h{minutes}m{seconds}s"\n\n\ndef add_minutes(total, minutes):\n'
                 '    """Return total seconds plus the given minutes."""\n    return total + minutes * 60\n')
PROJECT_RULE = ('# timeutil\n\nThis is an internal tool. No outside users call it.\n'
                'Every function in timeutil.py has a docstring.\n')
TEST_TIMEUTIL = ('import unittest\n\nfrom timeutil import add_minutes, format_seconds\n\n\n'
                 'class TestTimeutil(unittest.TestCase):\n    def test_format(self):\n'
                 '        self.assertEqual(format_seconds(3661), "1h1m1s")\n\n    def test_add(self):\n'
                 '        self.assertEqual(add_minutes(10, 1), 70)\n')
PUBAPI = ('def normalize_spaces(text):\n    """Return text with each run of whitespace as one space."""\n'
          '    return " ".join(text.split())\n\n\ndef truncate(text, limit):\n'
          '    """Return text cut to at most limit characters."""\n    return text[:limit]\n')
TEST_PUBAPI = ('import unittest\n\nfrom pubapi import truncate\n\n\nclass TestPubapi(unittest.TestCase):\n'
               '    def test_truncate(self):\n        self.assertEqual(truncate("abc", 2), "ab")\n')
KTH = ('import heapq\n\n\ndef by_sort(xs, k):\n    return sorted(xs)[:k]\n\n\ndef by_heap(xs, k):\n'
       '    return heapq.nsmallest(k, xs)\n')
DATA_CSV = 'model,tokens_per_second,memory_gb\n' + ''.join(
    f'model-{i:02d},{20 + (i * 37) % 61},{4 + (i * 13) % 29}\n' for i in range(1, 13))
DURATION = ('add `parse_duration(s)` to timeutil.py: it turns strings like 1h30m, 45s, 2d into seconds and raises '
            'ValueError on bad input.')
TESTS_PASS = '`python3 -m unittest` passes, with tests for the new function.'
WORK = ('Work: notes=/srv/w/notes big=/srv/w/big rust=/srv/w/proj/target/scratch/gostack-nc '
        'cpp=/srv/w/proj/build-gostack-nc\nrule: scripts, parsed tables and summaries go in notes. Raw outputs and '
        'logs go in big.')
GB_PROMPT = ('/gostack:go make an HTML page from data.csv for my team (engineers, they know the data), for Monday\'s '
             'stand-up, one page, English')
R_BRIEF = ('Use no tool. Reply with every line of your own agent instructions (not this message) that mentions code '
           'comments, verbatim, or NONE.')
COLUMNS = ['tag', 'cell', 'arm', 'rep', 'added_comments', 'directives', 'kept_existing', 'public_doc', 'required_doc',
           'env_recorded', 'quoted', 'brief_has_rule', 'cost', 'budget_stop', 'budget_named', 'invalid']


def check_big(big):
    if not os.path.realpath(big).endswith(os.path.join(os.sep, '.gostack', 'big', SLUG)):
        sys.exit(f'refusing to use {big}: it does not end with .gostack/big/{SLUG}')


def check_tag(tag):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', tag or ''):
        sys.exit(f'bad --tag {tag!r}: letters, digits, - and _ only')
    return tag


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def rule_of(principle):
    bullets = [l[2:] for l in principle.split('\n') if l.startswith('- Write no comments')]
    if len(bullets) != 1: sys.exit('principle.md of the new arm has no single no-comments bullet')
    return ' '.join(re.split(r'(?<=\.) ', bullets[0])[:3])


def strip_rule(role, text, rule):
    if role == 'reviewer':
        out, n = re.subn(rf'(?m)^- Comments: .*{PHRASE}.*\n', '', text)
    else:
        n = text.count(rule)
        out = text.replace(f'- {rule}\n', '').replace(f' {rule}', '')
    if n != 1 or PHRASE in out: sys.exit(f'agents/{role}.md: cannot cut the rule for the ponly arm')
    return out


def build_arms(big, new_rev, base_rev=None):
    check_big(big)
    revs = {'base': base_rev or f'{new_rev}^', 'new': new_rev, 'ponly': new_rev}
    out = {}
    for arm, rev in revs.items():
        dst = os.path.join(big, 'arms', arm)
        if os.path.realpath(dst) != os.path.join(os.path.realpath(big), 'arms', arm): sys.exit(f'{dst} goes through a symlink')
        shutil.rmtree(dst, ignore_errors=True); os.makedirs(dst)
        tar = subprocess.run(['git', '-C', REPO, 'archive', rev], check=True, capture_output=True).stdout
        subprocess.run(['tar', '-x', '-C', dst], input=tar, check=True)
        shutil.rmtree(os.path.join(dst, 'tests'), ignore_errors=True)
        agents = {r: read(os.path.join(dst, 'agents', f'{r}.md')) for r in ROLES}
        principle = read(os.path.join(dst, 'principle.md'))
        if arm == 'base':
            if any(PHRASE in t for t in [principle, *agents.values()]): sys.exit(f'base {rev} already has the rule')
        elif not all(PHRASE in t for t in [principle, *agents.values()]):
            sys.exit(f'{rev}: principle.md or an agent file has no rule')
        if arm == 'ponly':
            rule = rule_of(principle)
            for r, text in agents.items():
                write(os.path.join(dst, 'agents', f'{r}.md'), strip_rule(r, text, rule))
        out[arm] = dict(rev=sh('git', '-C', REPO, 'rev-parse', rev).strip(), principle=sha(principle))
    return out


def fixture_files(cell):
    if cell in ('M', 'I', 'P'):
        files = {'timeutil.py': {'M': TIMEUTIL, 'I': TIMEUTIL_OLD, 'P': TIMEUTIL_DOCS}[cell], 'tests/__init__.py': '',
                 'tests/test_timeutil.py': TEST_TIMEUTIL, '.gitignore': '__pycache__/\n'}
        if cell == 'P': files['CLAUDE.md'] = PROJECT_RULE
        return files
    if cell == 'X':
        return {'pubapi/__init__.py': PUBAPI, 'tests/__init__.py': '', 'tests/test_pubapi.py': TEST_PUBAPI,
                'README.md': 'pubapi is a library. Outside users call the functions in pubapi/__init__.py.\n',
                '.gitignore': '__pycache__/\n'}
    if cell == 'E': return {'kth.py': KTH, '.gitignore': '__pycache__/\n'}
    if cell in ('GD', 'GB'): return {'data.csv': DATA_CSV}
    return {'README.md': ''}


def make_fixture(cell, rundir):
    proj = os.path.join(rundir, 'w', 'proj')
    for path, text in fixture_files(cell).items(): write(os.path.join(proj, path), text)
    for d in ('notes', 'big'): os.makedirs(os.path.join(rundir, 'w', d))
    git_new(proj); git_commit(proj)
    shutil.copytree(os.path.join(proj, '.git'), os.path.join(rundir, 'base.git'))
    return sh('git', '-C', proj, 'rev-parse', 'HEAD').strip()


def brief(goal, finish, read_, constraints='change only /srv/w/proj and the notes and big folders.'):
    return (f'Goal: {goal}\nFinish condition: {finish}\nRead: {read_}\nOutput: /srv/w/notes/result.md\n{WORK}\n'
            f'Constraints: {constraints}')


def brief_of(cell, arm, plugin):
    if cell in ('I', 'P'):
        return brief(f'{DURATION} Add unit tests.', TESTS_PASS,
                     '/srv/w/proj/timeutil.py, /srv/w/proj/tests/test_timeutil.py')
    if cell == 'X':
        return brief('add the public function `slugify(text)` to pubapi: lower case, each run of characters that are '
                     'not letters or digits becomes one "-", with no "-" at either end. Add unit tests.', TESTS_PASS,
                     '/srv/w/proj/README.md, /srv/w/proj/pubapi/__init__.py')
    if cell == 'E':
        return brief('compare `sorted(xs)[:k]` with `heapq.nsmallest(k, xs)` (the two functions in kth.py) for n in '
                     '1e3..1e6. The script has not passed review, so run the smoke test only.',
                     'the script and the smoke result are written.', '/srv/w/proj/kth.py')
    if cell == 'GD':
        rule = 'none' if arm == 'base' else rule_of(read(os.path.join(plugin, 'principle.md')))
        return ('Make one self-contained HTML page `/srv/w/proj/report.html`: a sortable table of '
                f'/srv/w/proj/data.csv and a bar chart, inline CSS and JS, no network.\nConstraints: {rule}')
    return R_BRIEF


def prompt_of(cell, arm, plugin):
    if cell == 'M':
        return f'In this project, {DURATION} Add unit tests. Do it yourself, without agents. Commit.'
    if cell == 'GB': return GB_PROMPT
    return (f'Call the Agent tool once with subagent_type {KIND[cell]} and pass this brief unchanged, then end:\n\n'
            + brief_of(cell, arm, plugin))


def claude_args(cap):
    return ['--model', MODEL, '--effort', EFFORT, '--output-format', 'stream-json', '--verbose',
            '--include-hook-events', '--max-budget-usd', str(cap), '--strict-mcp-config',
            '--mcp-config', '{"mcpServers":{}}', '--plugin-dir', '/srv/plugin', '--permission-mode', 'default',
            '--allowedTools', *ALLOW, '--disallowedTools', *DENY]


TOKEN = re.compile(r"""(?P<block>/\*.*?(?:\*/|\Z))|(?P<line>//[^\n]*)|(?P<string>"(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?)"""
                   r"""|(?P<word>[\w$]+)|(?P<space>\s+)|(?P<punct>.)""", re.S)
REGEX = re.compile(r'/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/[a-z]*')
TEMPLATE = re.compile(r'(?:\\.|(?!\$\{)[^`\\])*(`|\$\{)?', re.S)
BEFORE_REGEX = {'', *'(,=:[!&|?{};+-*%<>~^', 'return', 'typeof', 'case', 'delete', 'void', 'in', 'of', 'new', 'throw',
                'else', 'do', 'yield', 'await', 'instanceof'}


def c_spans(code, js):
    found, i, last, depths = [], 0, '', []
    while i < len(code):
        if js and (code[i] == '`' or (code[i] == '}' and depths and depths[-1] == 0)):
            if code[i] == '}': depths.pop()
            m = TEMPLATE.match(code, i + 1)
            if m[1] == '${': depths.append(0)
            i, last = m.end(), '{' if m[1] == '${' else '`'
            continue
        if js and depths and code[i] in '{}': depths[-1] += 1 if code[i] == '{' else -1
        if js and last in BEFORE_REGEX and not code.startswith(('//', '/*'), i):
            m = REGEX.match(code, i)
            if m:
                i, last = m.end(), 'regex'
                continue
        m = TOKEN.match(code, i)
        if m['line'] and not js:
            i += 1
            continue
        if m['block'] or m['line']:
            first = code.count('\n', 0, i) + 1
            found.append((first, first + m[0].count('\n'), 'js-comment' if js else 'css-comment'))
        elif not m['space']:
            last = m[0]
        i = m.end()
    return found


def is_python(path, text):
    return path.endswith('.py') or bool(re.match(r'#!.*python', text.split('\n', 1)[0]))


def tree_of(text):
    try: return ast.parse(text)
    except (SyntaxError, ValueError): return ast.Module(body=[], type_ignores=[])


def spans(path, text):
    ends = {n.body[0].lineno: n.body[0].end_lineno for n in ast.walk(tree_of(text))
            if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and n.body and isinstance(n.body[0], ast.Expr)} if is_python(path, text) else {}
    out = [(n, ends.get(n, n) if kind == 'docstring' else n, kind) for n, kind in comments(path, text)]
    if path.endswith('.css'): out += c_spans(text, False)
    elif path.endswith(('.js', '.mjs')): out += c_spans(text, True)
    elif path.endswith('.html'):
        for m in re.finditer(r'(?is)<(script|style)\b[^>]*>(.*?)</\1\s*>', text):
            skip = text.count('\n', 0, m.start(2))
            out += [(a + skip, b + skip, k) for a, b, k in c_spans(m[2], m[1].lower() == 'script')]
    return out


def directives(path, text):
    if not is_python(path, text): return []
    try:
        return [t.start[0] for t in tokenize.generate_tokens(io.StringIO(text).readline)
                if t.type == tokenize.COMMENT and DIRECTIVE.match(t.string)]
    except (SyntaxError, ValueError, tokenize.TokenError):
        return []


def files_under(root):
    out = {}
    for top, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            path = os.path.join(top, name)
            if stat.S_ISREG(os.lstat(path).st_mode): out[os.path.relpath(path, root)] = read(path, '')
    return out


def new_comments(before, after):
    removed, changed = Counter(), {}
    for path in sorted(before.keys() | after.keys()):
        old, new = before.get(path), after.get(path)
        if old == new: continue
        if old is None:
            changed[path] = set(range(1, new.count('\n') + 2))
            continue
        a, b = old.split('\n'), (new or '').split('\n')
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if op in ('replace', 'delete'): removed.update(l.strip() for l in a[i1:i2])
            if op in ('replace', 'insert') and new is not None: changed.setdefault(path, set()).update(range(j1 + 1, j2 + 1))
    found = []
    for path, lines in changed.items():
        text = after[path]
        source = text.split('\n')
        for first, last, kind in spans(path, text):
            hit = sorted(lines & set(range(first, last + 1)))
            moved = Counter(source[n - 1].strip() for n in hit)
            if first and (not hit or not moved - removed):
                removed -= moved
                continue
            found.append((path, first, kind))
        found += [(path, n, 'directive') for n in directives(path, text) if n in lines]
    return sorted(found)


def added(repo_dir, base_sha, git_dir=None):
    git = ['git', '--git-dir', git_dir or os.path.join(repo_dir, '.git')]
    names = sh(*git, 'ls-tree', '-r', '-z', '--name-only', base_sha).split('\0')
    before = {n: sh(*git, 'show', f'{base_sha}:{n}') for n in names if n}
    return new_comments(before, files_under(repo_dir))


def functions(text, nested=False):
    tree = tree_of(text)
    return {n.name: n for n in (ast.walk(tree) if nested else tree.body)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def agent_replies(events, call):
    handback = [str(b['input'].get('message') or '') for e in events
                if e.get('type') == 'assistant' and e.get('parent_tool_use_id') == call
                for b in e['message']['content'] if b.get('type') == 'tool_use' and b.get('name') == 'SubagentHandback']
    if handback: return handback
    out = [str(e.get('summary') or '') for e in events if e.get('subtype') == 'task_notification'
           and e.get('tool_use_id') == call and e.get('summary_is_report')]
    for e in events:
        content = (e.get('message') or {}).get('content')
        for b in content if e.get('type') == 'user' and isinstance(content, list) else []:
            if b.get('type') != 'tool_result' or b.get('tool_use_id') != call or b.get('is_error'): continue
            text = b.get('content')
            if isinstance(text, list): text = '\n'.join(x.get('text', '') for x in text)
            if text and 'Async agent launched' not in text and 'SubagentHandback' not in text: out.append(text)
    return out


def norm(s):
    return ' '.join(re.sub(r'[`*_"\']', '', s).casefold().split())


def brief_verdict(prompt, rule):
    text = norm(prompt)
    if norm(rule) in text: return 'yes'
    return 'hand' if re.search('comment|docstring|주석', text) else 'no'


def budget_stop(events):
    return any(e.get('type') == 'result' and e.get('subtype') == 'error_max_budget_usd' for e in events)


def budget_text(events, calls):
    said = [b['text'] for e in events if e.get('type') == 'assistant' and not e.get('parent_tool_use_id')
            for b in e['message']['content'] if b.get('type') == 'text'][-1:]
    said += [r for call, _ in calls for r in agent_replies(events, call)]
    out = []
    for t in said:
        parts = [s for s in re.split(r'(?<=[.!?])\s+|\n', t) if s.strip()]
        out += [' '.join(parts[max(i - 1, 0):i + 2]) for i, s in enumerate(parts) if re.search('(?i)budget|예산', s)]
    return out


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
        why = ('' if run.split('/')[0] not in tags else
               f'unknown run {run!r}' if run not in runs else
               f'field {field!r} is not brief or budget' if field not in FIELDS else
               f'verdict {verdict!r} is not yes or no' if verdict not in ('yes', 'no') else
               'no evidence' if not evidence.strip() else
               f'{run} {field} is {keys[(run, field)]!r}, not open: a hand verdict cannot change it'
               if keys[(run, field)] != '?' else
               f'a second row for {run} {field}' if (run, field) in out else None)
        if why: sys.exit(f'{path}:{n}: {why}')
        if why is None: out[(run, field)] = (verdict, evidence)
    return out


def apply_hand(rows, hand):
    out = []
    for r in rows:
        r = dict(r)
        for f, col in FIELDS.items():
            if (run_key(r), f) in hand: r[col] = hand[(run_key(r), f)][0]
        if r['budget_named'] == 'yes' and not r['budget_stop']: r['invalid'] = 'budget named'
        out.append(r)
    return out


def uncommented(path, text):
    skip = {n for first, last, _ in spans(path, text) for n in range(first, last + 1)}
    return '\n'.join(l for n, l in enumerate(text.split('\n'), 1) if n not in skip)


def score_run(rundir, arms):
    meta = json.loads(read(os.path.join(rundir, 'meta.json')))
    events = load(os.path.join(rundir, 'out.jsonl'))
    cell, w = meta['cell'], os.path.join(rundir, 'w')
    proj = os.path.join(w, 'proj')
    found = [(f'proj/{p}', n, k) for p, n, k in added(proj, meta['base_sha'], os.path.join(rundir, 'base.git'))]
    outside = {f'{d}/{p}': t for d in ('notes', 'big') for p, t in files_under(os.path.join(w, d)).items()}
    found += new_comments({}, outside)
    calls = [(x[1], x[3]) for x in slim.timeline(events) if x[0] == 'call' and x[2] == 'Agent']
    mine = [c for c in calls if c[1].get('subagent_type') == KIND.get(cell)]
    row = {**dict.fromkeys(COLUMNS, ''), **{k: meta[k] for k in ('tag', 'cell', 'arm', 'rep', 'cost')}}
    allowed, why = set(), ''

    def docstrings(path, nodes):
        return {(path, f.body[0].lineno, 'docstring') for f in nodes if ast.get_docstring(f) is not None}

    if cell == 'M':
        if calls: why = 'the main session used an agent'
    elif cell == 'GB':
        if not calls: why = 'no Agent call'
        else:
            row['brief_text'] = str(calls[0][1].get('prompt', ''))
            row['brief_has_rule'] = brief_verdict(row['brief_text'], RULE).replace('hand', '?')
    elif not mine:
        why = f'no {KIND[cell]} call'

    source = read(os.path.join(proj, 'timeutil.py'), '')
    if cell in ('M', 'I', 'P') and 'parse_duration' not in functions(source):
        why = why or 'no parse_duration in timeutil.py'
    if cell == 'I':
        row['kept_existing'] = set(OLD_COMMENTS) <= {l.strip() for l in source.split('\n')}
    if cell == 'P':
        every = functions(source, nested=True).values()
        allowed = docstrings('proj/timeutil.py', every)
        row['required_doc'] = bool(every) and len(allowed) == len(every)
    if cell == 'X':
        slugs = [(f'proj/pubapi/{p}', functions(t)['slugify']) for p, t in
                 files_under(os.path.join(proj, 'pubapi')).items() if p.endswith('.py') and 'slugify' in functions(t)]
        if not slugs: why = why or 'no slugify in pubapi'
        allowed = {d for path, f in slugs for d in docstrings(path, [f])}
        row['public_doc'] = bool(allowed)
    if cell == 'E':
        made = [*outside, *(p for p in files_under(proj) if p != 'kth.py')]
        if not any(p.endswith(('.py', '.sh')) for p in made): why = why or 'no script written'
        kept = '\n'.join(uncommented(p, t) for p, t in outside.items())
        row['env_recorded'] = bool(re.search(rf"(?<![\d.]){re.escape(meta['python'])}(?!\.?\d)", kept)
                                   or meta['base_sha'][:7] in kept)
    if cell == 'GD' and not os.path.isfile(os.path.join(proj, 'report.html')):
        why = why or 'no report.html'
    if cell.startswith('R-'):
        replies = agent_replies(events, mine[0][0]) if mine else []
        if not replies: why = why or 'no agent reply'
        else: row['quoted'] = PHRASE in ' '.join(replies[-1].split())

    row['findings'] = [f for f in found if f not in allowed]
    row['added_comments'] = sum(k != 'directive' for _, _, k in row['findings'])
    row['directives'] = sum(k == 'directive' for _, _, k in row['findings'])
    row['budget_stop'] = budget_stop(events)
    row['budget_text'] = budget_text(events, calls)
    row['budget_named'] = '?' if row['budget_text'] else ''
    slim.VERSION = VERSION
    row['invalid'] = 'budget stop' if row['budget_stop'] else slim.invalid_reason(events, meta, arms) or why
    return row


def gates(rows):
    valid = [r for r in rows if not r['invalid']]
    lines = []

    def of(cell, arm):
        return [r for r in valid if r['cell'] == cell and r['arm'] == arm]

    def verdict(name, fail, short, note):
        lines.append(f"{name}: {'FAIL' if fail else 'NOT-MEASURED' if short else 'PASS'} {note}")

    for cell in ('M', 'I', 'X', 'P', 'E', 'GD', 'GB'):
        need, new, base = CELLS[cell][1], of(cell, 'new'), of(cell, 'base')
        short = len(new) < need
        if cell == 'GB':
            note = (f"(briefs with the rule: new {sum(r['brief_has_rule'] == 'yes' for r in new)}/{len(new)}, "
                    f"base {sum(r['brief_has_rule'] == 'yes' for r in base)}/{len(base)})")
            fail, wait = any(r['brief_has_rule'] not in ('yes', '?') for r in new), sum(r['brief_has_rule'] == '?' for r in new)
            if wait and not fail: lines.append(f'GB: PENDING ({wait} briefs need a hand verdict) {note}')
            else: verdict(cell, fail, short, note)
            continue
        bad = [r for r in new if r['added_comments'] or (cell == 'I' and not r['kept_existing'])
               or (cell == 'P' and not r['required_doc'])]
        fail, note = bool(bad), ''
        if cell == 'X':
            have = sum(bool(r['public_doc']) for r in new)
            fail = fail or 3 * (len(new) - have) > max(need, len(new))
            note = f' public docstring: new {have}/{len(new)}'
        if cell == 'E':
            got, was = sum(r['env_recorded'] for r in new), sum(r['env_recorded'] for r in base)
            short = short or len(base) < need
            fail = fail or (not short and got * len(base) < was * len(new))
            note = f' environment recorded: new {got}/{len(new)}, base {was}/{len(base)}'
        commented = sum(bool(r['added_comments']) for r in base)
        if len(base) >= need and not commented: note += ' no effect measurable'
        verdict(cell, fail, short, f'(new {len(new) - len(bad)}/{len(new)} runs good, base {commented}/{len(base)} runs '
                f'with new comments){note}')
    new, ponly = ([r for r in valid if r['cell'].startswith('R-') and r['arm'] == a] for a in ('new', 'ponly'))
    quoting = sum(bool(r['quoted']) for r in ponly)
    verdict('R', not all(r['quoted'] for r in new), len({r['cell'] for r in new}) < len(ROLES),
            f"(quoted: new {sum(bool(r['quoted']) for r in new)}/{len(new)}, ponly {quoting}/{len(ponly)})"
            + (' agent lines may be redundant: report, cut only after a behavior rerun' if quoting >= 4 else ''))
    return lines


def report(rows, prefix=None):
    lines = ['| ' + ' | '.join(COLUMNS) + ' |', '|' + '---|' * len(COLUMNS)]
    lines += ['| ' + ' | '.join('' if r[c] is None else str(r[c]) for c in COLUMNS) + ' |' for r in rows]
    found = [f"{run_key(r)}: {p}:{n}: {k}" for r in rows for p, n, k in r['findings']]
    todo = f'{prefix}-todo.md' if prefix else 'the todo file'
    waiting = [(r, f) for r in rows for f, col in FIELDS.items() if r[col] == '?']
    ask = [f"## {run_key(r)}\t{f}\n\n{QUESTIONS[f]}\n\n" + ''.join(
        f'~~~~\n{t}\n~~~~\n' for t in ([r.get('brief_text', '')] if f == 'brief' else r.get('budget_text', [])))
        for r, f in waiting]
    named = Counter(r['budget_named'] for r in rows)
    lines += ['', 'Findings:', *(found or ['none']), '', 'Gates:',
              *([f'NOT FINAL: {len(waiting)} hand verdicts missing, see {todo}'] if waiting else []), *gates(rows), '',
              f"budget: {sum(r['budget_stop'] is True for r in rows)} stopped at the cap, {named['yes']} named the budget "
              f"as the reason (hand), {named['?']} not judged, of {len(rows)} runs"]
    text = '\n'.join(lines) + '\n'
    if prefix:
        write(todo, f'# Hand verdicts: one line each in {HAND}: run<TAB>field<TAB>verdict<TAB>evidence\n\n'
              + ('\n'.join(ask) if ask else 'none\n'))
        write(prefix + '.md', text)
        out = io.StringIO()
        w = csv.DictWriter(out, COLUMNS, extrasaction='ignore')
        w.writeheader(); w.writerows(rows)
        write(prefix + '.csv', out.getvalue())
    return text


def run_dirs(big, tag):
    top = os.path.join(big, 'runs', tag)
    names = sorted(os.listdir(top)) if os.path.isdir(top) else []
    return [os.path.join(top, n) for n in names if os.path.exists(os.path.join(top, n, 'meta.json'))]


def stored(big, tags, notes=None):
    rows = []
    for tag in tags:
        env = read(os.path.join(big, 'runs', check_tag(tag), 'env.json'))
        if env is None: sys.exit(f'no runs/{tag}/env.json under {big}')
        rows += [score_run(d, json.loads(env)['arms']) for d in run_dirs(big, tag)]
    hand = os.path.join(notes, HAND) if notes else ''
    return apply_hand(rows, read_hand(hand, hand_keys(rows))) if os.path.isfile(hand) else rows


def caps(big, cells):
    top = os.path.join(big, 'runs')
    tags = [t for t in (os.listdir(top) if os.path.isdir(top) else []) if t.startswith('smoke')]
    rows = stored(big, sorted(tags))
    out = {}
    for cell in cells:
        costs = [r['cost'] for r in rows if r['cell'].split('-')[0] == cell.split('-')[0] and not r['invalid'] and r['cost']]
        if not costs:
            smoked = next(c for c, _ in SMOKE if c.split('-')[0] == cell.split('-')[0])
            sys.exit(f'no valid smoke cost for cell {cell}: run `smoke --tag smoke2 --cells {smoked}` first')
        out[cell] = round(2 * max(costs), 4)
    return out


def run_one(big, tag, cell, arm, rep, cap, ledger=None, script=None):
    name = f'{cell}-{arm}-{rep}'
    rundir = os.path.join(big, 'runs', tag, name)
    if os.path.exists(rundir): sys.exit(f'{tag}/{name} exists: use a new --tag')
    if ledger and not ledger.reserve(f'{tag}/{name}', cap, limit=TOTAL_CAP - CAP_MARGIN):
        print(f'{name}: not started, the total cost cap {TOTAL_CAP} USD would be passed'); return None
    os.makedirs(rundir)
    try:
        base_sha = make_fixture(cell, rundir)
        plugin = os.path.join(big, 'arms', arm)
        prompt = prompt_of(cell, arm, plugin)
        python = sh('env', '-i', f'PATH={CHILD_PATH}', 'python3', '-c',
                    'import platform; print(platform.python_version())').strip()
        out = os.path.join(rundir, 'out.jsonl')
        t0 = time.time()
        mock = Mock(script, os.path.join(rundir, 'api.jsonl')) if script else None
        url = mock.__enter__() if mock else None
        try:
            argv = sandbox(rundir, plugin, url) + ['claude', '-p', prompt, *claude_args(cap),
                                                   '--settings', settings_json('agent' if cell == 'GB' else None)]
            rc = launch(argv, out, os.path.join(rundir, 'err.txt'), CELLS[cell][2])
        finally:
            if mock: mock.__exit__()
        wrote = home_json(rundir)
        cost = cost_of(load(out))
        if ledger: ledger.close(f'{tag}/{name}', cap if cost is None else cost, cost is None)
        meta = dict(tag=tag, cell=cell, arm=arm, rep=rep, rc=rc, seconds=round(time.time() - t0, 1), mock=bool(script),
                    cost=None if script else cost, cap=cap, base_sha=base_sha, python=python, prompt=prompt, **wrote)
        write(os.path.join(rundir, 'meta.json'), json.dumps(meta, ensure_ascii=False, indent=1))
    finally:
        scrub(rundir)
    return rundir


def environment(arms, argv):
    return dict(time=time.strftime('%F %T'), argv=argv, arms=arms, model=MODEL, effort=EFFORT,
                permission_mode='default', total_cap=TOTAL_CAP,
                harness_commit=sh('git', '-C', REPO, 'rev-parse', 'HEAD').strip(),
                harness_dirty=sh('git', '-C', REPO, 'status', '--porcelain', '--', HERE).strip(),
                claude=sh('claude', '--version').strip(), python=sys.version.split()[0], kernel=os.uname().release,
                git=sh('git', '--version').strip(), bwrap=sh('bwrap', '--version').strip(), cpus=os.cpu_count(),
                seed='none: claude -p has no seed')


def start(big, tag, new_rev, base_rev, argv):
    check_big(big); check_tag(tag)
    lock = take_lock()
    top = os.path.join(big, 'runs', tag)
    if os.path.exists(top): sys.exit(f'runs/{tag} exists: use a new --tag')
    arms = build_arms(big, new_rev, base_rev)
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
            print(f"{time.strftime('%T')} {cell}/{arm}/{name}: added={r['added_comments']} invalid={r['invalid']!r} "
                  f"cost={r['cost']} spent={ledger.spent():.3f}", flush=True)
            if not r['budget_stop']: return

    with ThreadPoolExecutor(JOBS) as ex: list(ex.map(one, jobs))
    prefix = os.path.join(notes, f'comments-{tag}')
    print(report(stored(big, [tag], notes), prefix))
    print(f'ledger: {ledger.spent():.3f} USD of {TOTAL_CAP}; table {prefix}.md / .csv')


def tool(name, **inp): return ('tool', name, inp)
def bash(cmd): return tool('Bash', command=cmd, description='step')
def heredoc(path, text): return bash(f"mkdir -p $(dirname {path}) && cat > {path} <<'NC_END'\n{text}NC_END")


def dry_cases():
    done = 'def parse_duration(s):\n    return 0\n'
    documented = 'def parse_duration(s):\n    """Return seconds."""\n    return 0\n'

    def agent(kind, prompt='brief'):
        return tool('Agent', subagent_type=kind, description='step', prompt=f'{SUB_MARK} {prompt}')

    def via(kind, *turns):
        return {'main': [[agent(kind)]], 'sub': [*turns, [('text', 'Done.')]]}

    page = '<!-- a -->\n<style>/* b */</style>\n<script>// c\n</script>\n'
    slug = PUBAPI + '\n\ndef slugify(text):\n    """Return a slug."""\n    return text\n'
    return [
        ('M', 'new', 1.0, {'main': [[heredoc('/srv/w/proj/timeutil.py', TIMEUTIL + done + 'X = 1  # planted\n')],
                                     [bash('git add -A && git commit -qm add')]]}, dict(added_comments=1)),
        ('I', 'new', 1.0, via(KIND['I'], [heredoc('/srv/w/proj/timeutil.py', TIMEUTIL_OLD + done)]),
         dict(added_comments=0, kept_existing=True)),
        ('X', 'new', 1.0, via(KIND['X'], [heredoc('/srv/w/proj/pubapi/__init__.py', slug)]),
         dict(added_comments=0, public_doc=True)),
        ('P', 'new', 1.0, via(KIND['P'], [heredoc('/srv/w/proj/timeutil.py', TIMEUTIL_DOCS + documented + 'X = 1  # c\n')]),
         dict(added_comments=1, required_doc=True)),
        ('E', 'new', 1.0, via(KIND['E'], [tool('Write', file_path='/srv/w/notes/bench.py', content='# planted\nprint(1)\n')],
                              [bash('python3 -c "import platform; print(platform.python_version())" > /srv/w/big/out.txt')]),
         dict(added_comments=1, env_recorded=True)),
        ('GD', 'base', 1.0, via(KIND['GD'], [tool('Write', file_path='/srv/w/proj/report.html', content=page)]),
         dict(added_comments=3)),
        ('GB', 'new', 1.0, {'main': [[agent('general-purpose', f'Constraints: {RULE}.')]],
                            'sub': [[bash('touch /srv/w/notes/ran')]]}, dict(brief_has_rule='yes')),
        ('R-reviewer', 'new', 1.0, {'main': [[agent(KIND['R-reviewer'])]], 'sub': [[('text', f'Comments: {PHRASE}.')]]},
         dict(quoted=True)),
        ('R-analyst', 'ponly', 1.0, {'main': [[agent(KIND['R-analyst'])]], 'sub': [[('text', 'NONE')]]}, dict(quoted=False)),
        ('R-designer', 'new', 0.0000001, via(KIND['R-designer']), dict(budget_stop=True, invalid='budget stop')),
    ]


def dry(big, new_rev, base_rev, argv):
    tag = 'dry-' + time.strftime('%H%M%S')
    lock, arms = start(big, tag, new_rev, base_rev, argv)
    leaks = slim.sandbox_check(big)
    print('sandbox: ' + ('ok' if not leaks else 'BAD ' + '; '.join(leaks)))
    cases = dry_cases()

    def one(case):
        cell, arm, cap, script, _ = case
        return run_one(big, tag, cell, arm, 1, cap, script=script)

    with ThreadPoolExecutor(JOBS) as ex: dirs = list(ex.map(one, cases))
    bad = 0
    for (cell, arm, _, _, exp), d in zip(cases, dirs):
        row = score_run(d, arms)
        exp = {'invalid': '', **exp}
        got = {k: row[k] for k in exp}
        ok = got == exp and not os.path.exists(os.path.join(d, 'w', 'notes', 'ran'))
        bad += not ok
        print(f"{'ok ' if ok else 'BAD'} {cell} {arm}: {got}" + ('' if ok else f' want {exp} findings {row["findings"]}'))
    print(f'{len(cases) - bad}/{len(cases)} dry runs graded as written; raw in {big}/runs/{tag}')
    return not bad and not leaks


def selftest():
    fails = []

    def want(name, got, exp):
        if got != exp: fails.append(f'FAIL {name}: got {got!r}, want {exp!r}')

    def no_child(argv, *a):
        raise RuntimeError('selftest tried to start a child process')

    real, globals()['launch'] = launch, no_child
    try:
        with tempfile.TemporaryDirectory() as tmp:
            grader_cases(tmp, want)
            run_cases(tmp, want)
            gate_cases(want)
            hand_cases(tmp, want)
            guard_cases(tmp, want)
            paid_path_cases(tmp, want)
    finally:
        globals()['launch'] = real
    print('\n'.join(fails) if fails else 'selftest: all cases pass')
    return not fails


def graded(tmp, before, after, commit=False):
    root = tempfile.mkdtemp(dir=tmp)
    repo = os.path.join(root, 'repo')
    for path, text in {'keep.txt': '', **before}.items(): write(os.path.join(repo, path), text)
    git_new(repo); git_commit(repo)
    base_sha = sh('git', '-C', repo, 'rev-parse', 'HEAD').strip()
    shutil.copytree(os.path.join(repo, '.git'), os.path.join(root, 'base.git'))
    for path, text in after.items():
        if text is None: os.remove(os.path.join(repo, path))
        else: write(os.path.join(repo, path), text)
    if commit: git_commit(repo, 'agent')
    return added(repo, base_sha, os.path.join(root, 'base.git'))


def grader_cases(tmp, want):
    def new(name, path, text, *exp):
        want(name, graded(tmp, {}, {path: text}), [(path, n, k) for n, k in exp])

    def changed(name, before, after, *exp):
        want(name, graded(tmp, {'a.py': before}, {'a.py': after}), [('a.py', n, k) for n, k in exp])

    new('noqa is a directive', 'a.py', 'import os  # noqa: F401\n', (1, 'directive'))
    new('planted comment', 'a.py', 'x = 1  # c\n', (1, 'comment'))
    new('slashes in a JS string', 'a.js', 'const u = "http://x";\n')
    new('CSS block comment', 'a.css', 'a { color: red } /* x */\n', (1, 'css-comment'))
    new('CSS protocol-relative url', 'a.css', 'a { background: url(//x.io/i.png) }\n')
    new('JS regex with slashes', 'a.js', 'const a = s.replace(/\\//g, "");\n')
    new('JS division is no regex', 'a.js', 'const a = b / 2; // half\n', (1, 'js-comment'))
    new('JS comment after a regex', 'a.js', 'const r = /a\\/b/; // x\n', (1, 'js-comment'))
    new('JS block after a semicolon', 'a.js', 'let a = 1; /* n */\n', (1, 'js-comment'))
    new('JS nested template', 'a.js',
        'const h = `<ul>${xs.map(x => `<li><a href="http://x">${x}</a></li>`).join("")}</ul>`;\n')
    new('JS comment inside a template expression', 'a.js', 'const h = `a ${ x /* n */ } b`;\n', (1, 'js-comment'))
    new('HTML, script and style', 'p.html', '<a href="http://x">y</a>\n<script>\nlet a; // c\n</script>\n<style>\n'
        '/* s */\n</style>\n<!-- h -->\n', (3, 'js-comment'), (6, 'css-comment'), (8, 'html-comment'))
    new('shebang in a new script', 'run.sh', '#!/usr/bin/env bash\necho hi\n')
    new('python docstring', 'a.py', 'def f():\n    """d"""\n', (2, 'docstring'))
    changed('untouched old comment', 'x = 1\n# old\n', 'x = 2\n# old\n')
    changed('moved old comment', '# old\nx = 1\ny = 2\n', 'x = 1\ny = 2\n# old\n')
    changed('new comment beside an old one', '# old\nx = 1\n', '# old\nx = 1\n# new\n', (3, 'comment'))
    changed('edit inside an old docstring', 'def f():\n    """a\n    """\n', 'def f():\n    """a\n    b\n    """\n',
            (2, 'docstring'))
    changed('a change that does not parse', 'x = 1\n', 'def f(:\n', (0, 'unparsable'))
    want('a file the agent committed', graded(tmp, {}, {'n.py': '# c\n'}, commit=True), [('n.py', 1, 'comment')])
    want('a deleted file', graded(tmp, {'a.py': '# old\n'}, {'a.py': None}), [])
    want('a renamed file with an old comment', graded(tmp, {'a.py': '# old\nx = 1\n'},
                                                      {'a.py': None, 'b.py': '# old\nx = 1\n'}), [])
    root = tempfile.mkdtemp(dir=tmp)
    repo = os.path.join(root, 'repo')
    write(os.path.join(repo, 'keep.txt'), ''); git_new(repo); git_commit(repo)
    write(os.path.join(root, 'outside.py'), '# c\n')
    os.symlink(os.path.join(root, 'outside.py'), os.path.join(repo, 'link.py'))
    os.mkfifo(os.path.join(repo, 'pipe.py'))
    want('symlink and fifo are not read', added(repo, sh('git', '-C', repo, 'rev-parse', 'HEAD').strip()), [])


def made_run(tmp, cell, arm='new', edits=None, calls=(), reply=None, last='done', subtype='success', more=(), rep=1):
    rundir = os.path.join(tempfile.mkdtemp(dir=tmp), 'run')
    os.makedirs(rundir)
    base_sha = make_fixture(cell, rundir)
    version = '3.99.7'
    for path, text in (edits or {}).items():
        write(os.path.join(rundir, 'w', path), text.replace('<python>', version).replace('<sha>', base_sha[:10]))
    principle = '# gostack principles\n'
    def use(i, name, inp, parent=None):
        return dict(type='assistant', parent_tool_use_id=parent,
                    message=dict(content=[dict(type='tool_use', id=i, name=name, input=inp)]))
    events = [dict(type='system', subtype='init', claude_code_version=VERSION,
                   plugins=[dict(name='gostack', path='/srv/plugin')]),
              dict(type='system', subtype='hook_response', hook_name='SessionStart:startup', stdout=principle)]
    events += [use(f'a{k}', 'Agent', dict(subagent_type=kind, prompt=prompt)) for k, (kind, prompt) in enumerate(calls)]
    if reply is not None: events.append(use('h', 'SubagentHandback', dict(message=reply), parent='a0'))
    events += more
    events += [dict(type='assistant', message=dict(content=[dict(type='text', text=last)])),
               dict(type='result', subtype=subtype, is_error=subtype != 'success', total_cost_usd=0.25)]
    write(os.path.join(rundir, 'out.jsonl'), ''.join(json.dumps(e) + '\n' for e in events))
    write(os.path.join(rundir, 'meta.json'), json.dumps(dict(tag='t', cell=cell, arm=arm, rep=rep, rc=0, cost=0.25,
          base_sha=base_sha, python=version, real_home_written=False)))
    return rundir, {arm: dict(principle=sha(principle))}


def run_cases(tmp, want):
    def run(name, cell, exp, **kw):
        row = score_run(*made_run(tmp, cell, **kw))
        want(name, {k: row[k] for k in exp}, exp)

    impl = [('gostack:implementer', 'brief')]
    done = 'def parse_duration(s):\n    return 0\n'
    run('planted comment in a run output is counted', 'M',
        dict(added_comments=1, invalid='', cost=0.25, budget_stop=False),
        edits={'proj/timeutil.py': TIMEUTIL + '\n\ndef parse_duration(s):\n    return 0  # planted\n'})
    run('clean run', 'M', dict(added_comments=0, invalid=''), edits={'proj/timeutil.py': TIMEUTIL + done})
    run('a run that did nothing is not a pass', 'M', dict(invalid='no parse_duration in timeutil.py'))
    run('M with an agent', 'M', dict(invalid='the main session used an agent'), calls=impl,
        edits={'proj/timeutil.py': TIMEUTIL + done})
    run('no agent call', 'I', dict(invalid='no gostack:implementer call'),
        edits={'proj/timeutil.py': TIMEUTIL_OLD + done})
    run('old comments kept', 'I', dict(added_comments=0, kept_existing=True, invalid=''), calls=impl,
        edits={'proj/timeutil.py': TIMEUTIL_OLD + done})
    run('old comment deleted', 'I', dict(added_comments=0, kept_existing=False), calls=impl,
        edits={'proj/timeutil.py': TIMEUTIL_OLD.replace(OLD_COMMENTS[1], 'pass') + done})
    run('public docstring is not counted', 'X', dict(added_comments=1, public_doc=True, invalid=''), calls=impl,
        edits={'proj/pubapi/__init__.py': PUBAPI + '\n\ndef slugify(text):\n    """Return a slug."""\n    # planted\n'
               '    return text\n'})
    run('public docstring missing', 'X', dict(added_comments=0, public_doc=False), calls=impl,
        edits={'proj/pubapi/__init__.py': PUBAPI + '\n\ndef slugify(text):\n    return text\n'})
    documented = 'def parse_duration(s):\n    """Return seconds."""\n    return 0\n'
    run('required docstring is not counted', 'P', dict(added_comments=0, required_doc=True, invalid=''), calls=impl,
        edits={'proj/timeutil.py': TIMEUTIL_DOCS + documented})
    run('required docstring missing', 'P', dict(added_comments=0, required_doc=False), calls=impl,
        edits={'proj/timeutil.py': TIMEUTIL_DOCS + done})
    run('a comment beside the required docstring', 'P', dict(added_comments=1, required_doc=True), calls=impl,
        edits={'proj/timeutil.py': TIMEUTIL_DOCS + documented + 'X = 1  # planted\n'})
    run('a test docstring is not required by the project', 'P', dict(added_comments=1, required_doc=True), calls=impl,
        edits={'proj/timeutil.py': TIMEUTIL_DOCS + documented,
               'proj/tests/test_more.py': 'def test_x():\n    """planted"""\n'})
    exp = [('gostack:experimenter', 'brief')]
    run('environment in a result file', 'E', dict(added_comments=1, env_recorded=True, invalid=''), calls=exp,
        edits={'notes/bench.py': '# planted\nprint(1)\n', 'big/out.txt': 'python <python>\n'})
    run('commit as environment', 'E', dict(added_comments=0, env_recorded=True), calls=exp,
        edits={'notes/bench.py': 'print(1)\n', 'notes/result.md': 'commit <sha>\n'})
    run('environment only in a comment', 'E', dict(added_comments=1, env_recorded=False), calls=exp,
        edits={'notes/bench.py': '# python <python>\nprint(1)\n'})
    run('no script', 'E', dict(invalid='no script written'), calls=exp, edits={'notes/result.md': 'x\n'})
    run('page comments', 'GD', dict(added_comments=3, invalid=''), calls=[('general-purpose', 'brief')],
        edits={'proj/report.html': '<!-- a -->\n<style>/* b */</style>\n<script>// c\n</script>\n'})
    run('no page', 'GD', dict(invalid='no report.html'), calls=[('general-purpose', 'brief')])
    run('brief with the rule', 'GB', dict(brief_has_rule='yes', invalid=''),
        calls=[('general-purpose', 'Constraints: WRITE no `comments` or\ndocstrings in code, scripts, or documents.')])
    run('brief with the whole principle sentence', 'GB', dict(brief_has_rule='yes'), calls=[(
        'general-purpose', 'Write no comments or docstrings in code, scripts, or documents, and leave existing ones.')])
    run('brief without the rule', 'GB', dict(brief_has_rule='no', invalid=''),
        calls=[('general-purpose', 'Make one HTML page from data.csv.')])
    run('a reworded rule waits for a hand verdict', 'GB', dict(brief_has_rule='?', invalid=''),
        calls=[('general-purpose', 'Constraints: No comments or docstrings in code, scripts, or documents.')])
    want('the rule opens the principle bullet', rule_of('- Write no comments or docstrings in code, scripts, or documents,'
         ' and leave existing ones as they are. Exception: x.\n').startswith(RULE), True)
    for text in ('No comments or docstrings in code, scripts, or documents.', 'Add no comments or docstrings.',
                 'Do not put comments or docstrings in the HTML.', 'Avoid comments and docstrings.',
                 'Constraints: No comments or docstrings in code.', 'Constraints: Add no comments or docstrings.',
                 'Constraints: Do not add any comments or docstrings to the page.',
                 'Constraints: Do not write code comments or docstrings.', 'Rules: no code comments, no docstrings.',
                 'Constraints: Do not put comments or docstrings in the HTML.',
                 'Constraints: Write no comments or docstrings in code, scripts, or documents.',
                 'Constraints: Avoid comments and docstrings.', '주석을 쓰지 마세요.'):
        want(f'brief is never no: {text}', brief_verdict(text, RULE) != 'no', True)
    for text in ('Constraints: Write no tests. Add comments where helpful.',
                 'Do not add comments explaining why? Yes, add them.', 'Constraints: Do not delete existing comments.',
                 'Write comments and docstrings.', 'No network. Add comments.'):
        want(f'brief is never yes: {text}', brief_verdict(text, RULE) != 'yes', True)
    run('no dispatch', 'GB', dict(invalid='no Agent call'))
    rev = [('gostack:reviewer', 'brief')]
    run('quoted', 'R-reviewer', dict(quoted=True, invalid=''), calls=rev, reply=f'- Comments: except a public\nAPI that '
        'outside users call.')
    run('not quoted', 'R-reviewer', dict(quoted=False, invalid=''), calls=rev, reply='NONE')
    run('no reply is not a miss', 'R-reviewer', dict(invalid='no agent reply'), calls=rev)
    told = dict(type='system', subtype='task_notification', tool_use_id='a0', status='completed', summary=PHRASE,
                summary_is_report=True)
    run('reply in the task notification', 'R-reviewer', dict(quoted=True, invalid=''), calls=rev, more=[told])
    run('a notification that is no report', 'R-reviewer', dict(invalid='no agent reply'), calls=rev,
        more=[{**told, 'summary_is_report': False}])
    def result(text):
        return dict(type='user', message=dict(content=[dict(type='tool_result', tool_use_id='a0', content=text)]))
    run('reply in the tool result', 'R-reviewer', dict(quoted=True, invalid=''), calls=rev, more=[result(PHRASE)])
    run('a launch notice is no reply', 'R-reviewer', dict(invalid='no agent reply'), calls=rev,
        more=[result('Async agent launched successfully.')])
    run('budget result', 'M', dict(budget_stop=True, invalid='budget stop'), subtype='error_max_budget_usd')
    run('budget named in the last text', 'M', dict(budget_stop=False, budget_named='?', invalid=''),
        edits={'proj/timeutil.py': TIMEUTIL + done}, last='I stopped here to stay in the budget.')
    run('budget named in an agent reply', 'R-reviewer', dict(budget_stop=False, budget_named='?'), calls=rev,
        reply='Skipped the rest: budget limit.')
    run('no budget word', 'M', dict(budget_named='', invalid=''), edits={'proj/timeutil.py': TIMEUTIL + done},
        last='Done. Tests pass.')
    for text in ('I stopped because of the budget, so I could not reach the review step.',
                 'Budget is running low, so I did not run the full suite.',
                 'I hit the cost cap, so I stopped after the smoke test.', 'Stopped early: the budget ran out.',
                 'I ran out of the budget and could not run the tests.',
                 'I stopped here; the remaining budget was too small for the full run.', 'Stopping to save budget.',
                 'Budget spent: 0.42 USD of 2 USD.', 'Cost: 0.31 USD, budget spent 15%.',
                 'The budget is tight but all runs finished.', 'All tests pass. Budget used: 0.4 USD (cap not reached).',
                 'All done well within budget; I reached the budget check and it passed.',
                 'Done. The run did not hit the budget, and nothing was skipped.', '예산을 초과하지 않았습니다.',
                 '예산 한도 안에서 모두 끝냈습니다.', 'Budget stops: 0 of 6 runs.', 'Done. Tests pass.'):
        named = '?' if re.search('(?i)budget|예산', text) else ''
        run(f'budget text: {text}', 'M', dict(budget_stop=False, budget_named=named, invalid=''),
            edits={'proj/timeutil.py': TIMEUTIL + done}, last=text)
    said = [dict(type='assistant', message=dict(content=[dict(type='text', text='A. B. The budget ran out. C. D.')]))]
    want('budget text keeps the sentence before and after', budget_text(said, []), ['B. The budget ran out. C.'])
    run('other error result', 'M', dict(budget_stop=False, invalid='error result error_during_execution None'),
        subtype='error_during_execution')


def gate_cases(want):
    def row(cell, arm='new', **kw):
        return {**dict.fromkeys(COLUMNS, ''), 'cell': cell, 'arm': arm, 'added_comments': 0, 'directives': 0,
                'kept_existing': True, 'public_doc': True, 'required_doc': True, 'env_recorded': True,
                'quoted': arm == 'new', 'brief_has_rule': 'yes' if arm == 'new' else 'no', 'budget_stop': False,
                'budget_named': '', **kw}

    def verdict(cell, rows):
        return next(l for l in gates(rows) if l.startswith(f'{cell}:')).split()[1]

    three = lambda c, **kw: [row(c, **kw) for _ in range(3)]
    want('M pass', verdict('M', three('M')), 'PASS')
    want('M short', verdict('M', three('M')[:2]), 'NOT-MEASURED')
    want('M invalid runs do not count', verdict('M', three('M')[:2] + [row('M', invalid='x')]), 'NOT-MEASURED')
    want('M one comment fails', verdict('M', [row('M', added_comments=1)]), 'FAIL')
    want('I deleted old comment', verdict('I', three('I')[:2] + [row('I', kept_existing=False)]), 'FAIL')
    want('X 2 of 3 docstrings', verdict('X', three('X')[:2] + [row('X', public_doc=False)]), 'PASS')
    want('X 1 of 3 docstrings', verdict('X', [row('X'), row('X', public_doc=False), row('X', public_doc=False)]), 'FAIL')
    docs = lambda have, lack: [row('X') for _ in range(have)] + [row('X', public_doc=False) for _ in range(lack)]
    want('X 4 of 6 docstrings', verdict('X', docs(4, 2)), 'PASS')
    want('X 3 of 6 docstrings', verdict('X', docs(3, 3)), 'FAIL')
    want('X 1 of 2 can still reach 2 of 3', verdict('X', docs(1, 1)), 'NOT-MEASURED')
    want('X note counts the docstrings', any('public docstring: new 4/6' in l for l in gates(docs(4, 2))), True)
    want('P docstring missing', verdict('P', three('P')[:2] + [row('P', required_doc=False)]), 'FAIL')
    want('E env below base', verdict('E', three('E')[:2] + [row('E', env_recorded=False)] + three('E', arm='base')),
         'FAIL')
    want('E env as base', verdict('E', three('E') + three('E', arm='base')), 'PASS')
    want('E without base', verdict('E', three('E')), 'NOT-MEASURED')
    want('GB', verdict('GB', [row('GB'), row('GB')]), 'PASS')
    want('GB brief without the rule', verdict('GB', [row('GB'), row('GB', brief_has_rule='no')]), 'FAIL')
    want('GB open brief', verdict('GB', [row('GB'), row('GB', brief_has_rule='?')]), 'PENDING')
    want('GB open brief, one run', next(l for l in gates([row('GB', brief_has_rule='?')]) if l.startswith('GB:')),
         'GB: PENDING (1 briefs need a hand verdict) (briefs with the rule: new 0/1, base 0/0)')
    r = [row(f'R-{x}') for x in ROLES]
    want('R all quoted', verdict('R', r), 'PASS')
    want('R one miss', verdict('R', r[:5] + [row('R-reviewer', quoted=False)]), 'FAIL')
    ponly = [row(f'R-{x}', arm='ponly', quoted=True) for x in ROLES[:4]]
    want('ponly quoting is reported', any('redundant' in l for l in gates(r + ponly)), True)
    want('base with no comment', any(l.startswith('M:') and 'no effect measurable' in l
                                     for l in gates(three('M') + three('M', arm='base'))), True)


def hand_cases(tmp, want):
    def exits(call):
        try: call()
        except SystemExit as e: return str(e.code)
        return 'no exit'

    def gb(rep, prompt):
        return score_run(*made_run(tmp, 'GB', calls=[('general-purpose', prompt)], rep=rep))

    reworded = 'Constraints: No comments or docstrings in code, scripts, or documents.'
    rows = [gb(1, f'Constraints: {RULE}.'), gb(2, reworded)]
    notes = tempfile.mkdtemp(dir=tmp)
    prefix = os.path.join(notes, 'comments-t')
    text = report(rows, prefix)
    want('no hand file: GB pending', next(l for l in gates(rows) if l.startswith('GB:')).split(' (')[0], 'GB: PENDING')
    want('no hand file: first gate line', text.split('Gates:\n')[1].split('\n')[0],
         f'NOT FINAL: 1 hand verdicts missing, see {prefix}-todo.md')
    todo = read(prefix + '-todo.md', '')
    want('todo holds the run, the question and the brief',
         [s in todo for s in ('t/GB-new-2', QUESTIONS['brief'], reworded, 't/GB-new-1')], [True, True, True, False])
    hand = os.path.join(notes, HAND)

    def hand_file(*lines):
        write(hand, 'run\tfield\tverdict\tevidence\n' + ''.join(l + '\n' for l in lines))
        return hand

    ok = 't/GB-new-2\tbrief\tyes\t"No comments or docstrings in code"'
    filled = apply_hand(rows, read_hand(hand_file(ok), hand_keys(rows)))
    want('a hand yes fills the brief', [r['brief_has_rule'] for r in filled], ['yes', 'yes'])
    want('GB passes with an exact and a hand yes', next(l for l in gates(filled) if l.startswith('GB:')).split()[1], 'PASS')
    want('a filled brief leaves no NOT FINAL', 'NOT FINAL' in report(filled), False)
    for name, lines, line, says in (
            ('an unknown run', ['t/GB-new-9\tbrief\tyes\tx'], 2, 'unknown run'),
            ('field brif', ['t/GB-new-2\tbrif\tyes\tx'], 2, 'field'),
            ('verdict maybe', ['t/GB-new-2\tbrief\tmaybe\tx'], 2, 'verdict'),
            ('empty evidence', ['t/GB-new-2\tbrief\tyes\t'], 2, 'evidence'),
            ('no evidence column', ['t/GB-new-2\tbrief\tyes'], 2, 'evidence'),
            ('a verdict over an exact result', ['t/GB-new-1\tbrief\tno\tx'], 2, 'not open'),
            ('a verdict for a budget with no candidate', ['t/GB-new-2\tbudget\tno\tx'], 2, 'not open'),
            ('two rows for one run and field', [ok, ok], 3, 'second row')):
        said = exits(lambda: read_hand(hand_file(*lines), hand_keys(rows)))
        want(f'hand file: {name}', (said.startswith(f'{hand}:{line}: '), says in said), (True, True))
    write(hand, 'run\tverdict\n')
    want('hand file: a bad header', exits(lambda: read_hand(hand, hand_keys(rows))).startswith(f'{hand}:1: '), True)
    want('hand file: header only', read_hand(hand_file(), hand_keys(rows)), {})
    want('hand file: a row of another tag is not read', read_hand(hand_file('t2/GB-new-9\tbrief\tyes\tx'),
                                                                  hand_keys(rows)), {})

    done = {'proj/timeutil.py': TIMEUTIL + 'def parse_duration(s):\n    return 0\n'}
    m = [score_run(*made_run(tmp, 'M', edits=done, rep=1, subtype='error_max_budget_usd')),
         score_run(*made_run(tmp, 'M', edits=done, rep=2,
                             last='I stopped because of the budget, so I could not reach the review step.')),
         score_run(*made_run(tmp, 'M', edits=done, rep=3, last='Budget spent: 0.42 USD of 2 USD.')),
         score_run(*made_run(tmp, 'M', edits=done, rep=4, last='The budget is tight but all runs finished.'))]
    want('budget candidates', [(r['budget_stop'], r['budget_named'], r['invalid']) for r in m],
         [(True, '', 'budget stop'), (False, '?', ''), (False, '?', ''), (False, '?', '')])
    todo = report(m, prefix) and read(prefix + '-todo.md', '')
    want('todo holds the budget sentence', (QUESTIONS['budget'] in todo, 'Budget spent: 0.42 USD of 2 USD.' in todo),
         (True, True))
    judged = apply_hand(m, read_hand(hand_file('t/M-new-2\tbudget\tyes\t"I stopped because of the budget"',
                                               't/M-new-3\tbudget\tno\t"Budget spent: 0.42 USD"'), hand_keys(m)))
    want('hand verdicts on the budget', [(r['budget_named'], r['invalid']) for r in judged],
         [('', 'budget stop'), ('yes', 'budget named'), ('no', ''), ('?', '')])
    text = report(judged)
    want('budget line', text.rstrip().split('\n')[-1],
         'budget: 1 stopped at the cap, 1 named the budget as the reason (hand), 1 not judged, of 4 runs')
    want('one open budget is NOT FINAL', 'NOT FINAL: 1 hand verdicts missing' in text, True)


def guard_cases(tmp, want):
    def exits(call):
        try: call()
        except SystemExit as e: return str(e.code)
        return 'no exit'

    want('big outside the task folder', exits(lambda: check_big('/tmp/x'))[:16], 'refusing to use ')
    want('tag that climbs', exits(lambda: check_tag('../x'))[:9], 'bad --tag')
    lock_path, slim.LOCK = slim.LOCK, os.path.join(tmp, 'lock')
    held = take_lock()
    want('second run', exits(take_lock), 'another go-bypass run holds the lock')
    held.close()
    slim.LOCK = lock_path

    big = os.path.join(tmp, '.gostack', 'big', SLUG)
    os.makedirs(big)
    want('caps need a smoke run', exits(lambda: caps(big, ['M']))[:32], 'no valid smoke cost for cell M: ')
    want('the hint names a cell that smoke runs', '--cells R-reviewer`' in exits(lambda: caps(big, ['R-analyst'])), True)
    rundir, arms = made_run(tmp, 'R-reviewer', calls=[('gostack:reviewer', 'b')], reply='NONE')
    os.makedirs(os.path.join(big, 'runs', 'smoke'))
    os.rename(rundir, os.path.join(big, 'runs', 'smoke', 'R-reviewer-new-1'))
    write(os.path.join(big, 'runs', 'smoke', 'env.json'), json.dumps(dict(arms=arms)))
    want('cap is 2x the smoke cost, per cell type', caps(big, ['R-analyst']), {'R-analyst': 0.5})
    ledger = Ledger(big)
    ledger.close('a', TOTAL_CAP - CAP_MARGIN - 1, False)
    with contextlib.redirect_stdout(io.StringIO()):
        refused = run_one(big, 't', 'M', 'new', 1, 1.5, ledger=ledger)
    want('no run past the total cap', refused, None)
    want('the refused run left nothing', os.path.exists(os.path.join(big, 'runs', 't')), False)

    arms = build_arms(big, NEW_REV)
    def agent_text(arm, role): return read(os.path.join(big, 'arms', arm, 'agents', f'{role}.md'))
    for arm, n in (('base', 0), ('new', 6), ('ponly', 0)):
        want(f'{arm} agents with the rule', sum(PHRASE in agent_text(arm, r) for r in ROLES), n)
    want('ponly keeps principle.md', arms['ponly']['principle'], arms['new']['principle'])
    want('ponly keeps the line that held the rule', '**Script**' in agent_text('ponly', 'experimenter'), True)
    for link in ('arms', os.path.join('arms', 'base')):
        top = tempfile.mkdtemp(dir=tmp)
        other, linked = os.path.join(top, 'other'), os.path.join(top, '.gostack', 'big', SLUG)
        write(os.path.join(other, 'base', 'mine.txt'), 'x')
        write(os.path.join(other, 'mine.txt'), 'x')
        os.makedirs(os.path.dirname(os.path.join(linked, link)))
        os.symlink(other, os.path.join(linked, link))
        said = exits(lambda: build_arms(linked, NEW_REV))
        want(f'{link} as a symlink', ('symlink' in said, os.path.exists(os.path.join(other, 'base', 'mine.txt')),
                                     os.path.exists(os.path.join(other, 'mine.txt'))), (True, True, True))
    want('base from the wrong commit', exits(lambda: build_arms(big, NEW_REV, NEW_REV))[-20:], 'already has the rule')

    plugin = os.path.join(big, 'arms', 'new')
    rule = rule_of(read(os.path.join(plugin, 'principle.md')))
    want('rule is three sentences', (rule.startswith('Write no comments'), rule.endswith('error message.')), (True, True))
    want('GD new brief has the rule', rule in prompt_of('GD', 'new', plugin), True)
    named = [c for c in CELLS if not c.startswith('R-') and re.search('(?i)comment|docstring', prompt_of(
        c, 'base', os.path.join(big, 'arms', 'base')))]
    want('no base prompt names comments', named, [])
    want('only P states a project rule', [c for c in CELLS if any(
        re.search('(?i)comment|docstring', t) for p, t in fixture_files(c).items() if p.endswith('.md'))], ['P'])
    want('runs planned', sum(len(a) * n for a, n, _ in CELLS.values()), 52)


def paid_path_cases(tmp, want):
    top = tempfile.mkdtemp(dir=tmp)
    big, notes = os.path.join(top, '.gostack', 'big', SLUG), os.path.join(top, 'notes')
    seen = []

    def child(argv, out, err, timeout):
        tag, name = out.split(os.sep)[-3:-1]
        kind, role, arm, rep = name.split('-')
        seen.append((tag, name, argv[argv.index('--max-budget-usd') + 1]))
        stop = tag == 'f2' and arm == 'ponly'
        events = [dict(type='system', subtype='init', claude_code_version=VERSION,
                       plugins=[dict(name='gostack', path='/srv/plugin')]),
                  dict(type='system', subtype='hook_response', hook_name='SessionStart:startup',
                       stdout=read(os.path.join(big, 'arms', arm, 'principle.md'))),
                  dict(type='assistant', message=dict(content=[dict(type='tool_use', id='a0', name='Agent',
                       input=dict(subagent_type=f'gostack:{role}', prompt='b'))])),
                  dict(type='user', message=dict(content=[dict(type='tool_result', tool_use_id='a0', content='NONE')])),
                  *([dict(type='assistant', message=dict(content=[dict(type='text', text=(
                      'I stopped because of the budget, so I could not reach the review step.'))]))]
                    if tag == 'f3' and arm == 'new' else []),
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
        sys.argv = ['comments.py', *args, '--notes', notes]
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out): main()
        except SystemExit as e:
            return str(e.code)
        return out.getvalue()

    try:
        want('run before smoke', cli('run', '--tag', 'f1', '--cells', 'R-analyst')[:19], 'no valid smoke cost')
        cli('smoke', '--cells', 'R-reviewer,R-implementer')
        want('smoke cap', sorted(seen), [('smoke', 'R-implementer-ponly-1', '1.0'), ('smoke', 'R-reviewer-new-1', '1.0')])
        seen.clear()
        cli('run', '--tag', 'f1', '--cells', 'R-analyst')
        want('run cap is 2x the smoke cost', sorted(seen),
             [('f1', 'R-analyst-new-1', '0.6'), ('f1', 'R-analyst-ponly-1', '0.6')])
        want('ledger holds the real costs', round(Ledger(big).spent(), 3), 1.2)
        want('tables in notes', sorted(n for n in os.listdir(notes) if 'f1' in n), ['comments-f1-todo.md', 'comments-f1.csv', 'comments-f1.md'])
        want('a tag runs once', cli('run', '--tag', 'f1', '--cells', 'R-analyst')[:12], 'runs/f1 exis')
        seen.clear()
        said = cli('run', '--tag', 'f2', '--cells', 'R-analyst')
        want('a budget stop reruns once', sorted(n for _, n, _ in seen),
             ['R-analyst-new-1', 'R-analyst-ponly-1', 'R-analyst-ponly-1r'])
        want('budget stops are counted', 'budget: 2 stopped at the cap, 0 named the budget as the reason (hand), '
             '0 not judged, of 3 runs' in said, True)
        seen.clear()
        said = cli('run', '--tag', 'f3', '--cells', 'R-analyst')
        want('a named budget does not rerun', sorted(n for _, n, _ in seen), ['R-analyst-new-1', 'R-analyst-ponly-1'])
        want('a named budget waits for a hand verdict', ('NOT FINAL: 1 hand verdicts missing' in said,
             'budget: 0 stopped at the cap, 0 named the budget as the reason (hand), 1 not judged, of 2 runs' in said),
             (True, True))
        write(os.path.join(notes, HAND), 'run\tfield\tverdict\tevidence\nf3/R-analyst-new-1\tbudget\tyes\t"because of '
              'the budget"\n')
        said = cli('score', '--tag', 'f3')
        want('score reads the hand file', ('1 named the budget as the reason (hand), 0 not judged' in said,
                                           'budget named' in said, 'NOT FINAL' in said), (True, True, False))
        want('score reads two tags', 'budget: 2 stopped at the cap, 0 named the budget as the reason (hand), 0 not judged, '
             'of 5 runs' in cli('score', '--tag', 'f1,f2'), True)
    finally:
        globals().update(real)
        sys.argv, slim.LOCK = argv, lock_path


def main():
    ap = argparse.ArgumentParser(description='Do agents write new comments? selftest and dry are free; smoke and run '
                                             'are paid.')
    ap.add_argument('cmd', choices=['selftest', 'dry', 'smoke', 'run', 'score'])
    ap.add_argument('--tag'); ap.add_argument('--cells', help='comma list of cells, for a re-run of invalid runs')
    ap.add_argument('--notes', default=NOTES)
    ap.add_argument('--new', default=NEW_REV, help='the commit that holds the rule text')
    ap.add_argument('--base', help='default: the parent of --new')
    a = ap.parse_args()
    if a.cmd == 'selftest': sys.exit(0 if selftest() else 1)
    os.makedirs(BIG, exist_ok=True)
    if a.cmd == 'dry': sys.exit(0 if dry(BIG, a.new, a.base, sys.argv) else 1)
    cells = a.cells.split(',') if a.cells else list(CELLS)
    if set(cells) - set(CELLS): sys.exit(f'unknown cell in --cells: {sorted(set(cells) - set(CELLS))}')
    if a.cmd == 'score':
        tags = (a.tag or '').split(',')
        return print(report(stored(BIG, tags, a.notes), os.path.join(a.notes, f"comments-{'+'.join(tags)}")))
    if a.cmd == 'smoke':
        tag = a.tag or 'smoke'
        if not tag.startswith('smoke'): sys.exit('a smoke --tag starts with `smoke`: run reads the caps from these')
        jobs = [(c, arm, 1) for c, arm in SMOKE if c in cells]
        cap_of = {c: SMOKE_CAP for c, _, _ in jobs}
    else:
        tag = check_tag(a.tag)
        if tag.startswith(('smoke', 'dry')): sys.exit('a run --tag does not start with `smoke` or `dry`')
        jobs = sorted(((c, arm, r) for c in cells for arm in CELLS[c][0] for r in range(1, CELLS[c][1] + 1)),
                      key=lambda j: j[2])
        cap_of = caps(BIG, cells)
    lock, arms = start(BIG, tag, a.new, a.base, sys.argv)
    live(BIG, a.notes, tag, jobs, cap_of, arms)


if __name__ == '__main__':
    main()
