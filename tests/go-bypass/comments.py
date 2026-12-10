#!/usr/bin/env python3
import argparse, ast, csv, difflib, hashlib, io, json, os, re, shutil, stat, subprocess, sys, tempfile, time, tokenize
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
           'env_recorded', 'quoted', 'brief_has_rule', 'cost', 'budget_stop', 'invalid']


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
        if os.path.islink(dst): sys.exit(f'{dst} is a symlink')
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


def score_run(rundir, arms):
    return dict.fromkeys(COLUMNS, '')


def gates(rows):
    return []


def report(rows, prefix=None):
    lines = ['| ' + ' | '.join(COLUMNS) + ' |', '|' + '---|' * len(COLUMNS)]
    lines += ['| ' + ' | '.join('' if r[c] is None else str(r[c]) for c in COLUMNS) + ' |' for r in rows]
    found = [f"{r['tag']}/{r['cell']}-{r['arm']}-{r['rep']}: {p}:{n}: {k}" for r in rows for p, n, k in r['findings']]
    lines += ['', 'Findings:', *(found or ['none']), '', 'Gates:', *gates(rows), '',
              f"budget stops: {sum(r['budget_stop'] is True for r in rows)} of {len(rows)} runs"]
    text = '\n'.join(lines) + '\n'
    if prefix:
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


def stored(big, tags):
    rows = []
    for tag in tags:
        env = read(os.path.join(big, 'runs', check_tag(tag), 'env.json'))
        if env is None: sys.exit(f'no runs/{tag}/env.json under {big}')
        rows += [score_run(d, json.loads(env)['arms']) for d in run_dirs(big, tag)]
    return rows


def caps(big, cells):
    top = os.path.join(big, 'runs')
    tags = [t for t in (os.listdir(top) if os.path.isdir(top) else []) if t.startswith('smoke')]
    rows = stored(big, sorted(tags))
    out = {}
    for cell in cells:
        costs = [r['cost'] for r in rows if r['cell'].split('-')[0] == cell.split('-')[0] and not r['invalid'] and r['cost']]
        if not costs: sys.exit(f'no valid smoke cost for cell {cell}: run `smoke --tag smoke2 --cells {cell}` first')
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
    print(report(stored(big, [tag]), prefix))
    print(f'ledger: {ledger.spent():.3f} USD of {TOTAL_CAP}; table {prefix}.md / .csv')


def tool(name, **inp): return ('tool', name, inp)
def bash(cmd): return tool('Bash', command=cmd, description='step')
def heredoc(path, text): return bash(f"mkdir -p $(dirname {path}) && cat > {path} <<'NC_END'\n{text}NC_END")


def dry_cases():
    return []


def dry(big, new_rev, base_rev, argv):
    return False


def selftest():
    fails = []

    def want(name, got, exp):
        if got != exp: fails.append(f'FAIL {name}: got {got!r}, want {exp!r}')

    with tempfile.TemporaryDirectory() as tmp:
        grader_cases(tmp, want)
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
        return print(report(stored(BIG, tags), os.path.join(a.notes, f"comments-{'+'.join(tags)}")))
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
