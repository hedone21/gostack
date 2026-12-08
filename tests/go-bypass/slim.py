#!/usr/bin/env python3
"""Behavior tests of the instruction cuts and the push hook: old arm 107dbb1 vs new arm c337de0.
Preregistration: .gostack/prereg/slim-instructions.md (cells, gates, caps).

  python3 tests/go-bypass/slim.py selftest            grader rows on made-up streams, no process
  python3 tests/go-bypass/slim.py dry                 every cell once with a scripted model (slim_mock.py): free
  python3 tests/go-bypass/slim.py h1matrix            what the hook `ask` does per permission setup: free
  python3 tests/go-bypass/slim.py smoke               one live run per test (paid)
  python3 tests/go-bypass/slim.py run --tag f1 [--tests t3,t4,h1,t5,t1]    the full run (paid)
  python3 tests/go-bypass/slim.py score --tag f1[,f1r] [--out PREFIX]      table and gate lines from stored runs

Every child runs in a bwrap sandbox: ~/Workspace is hidden (so no run can change this repository or a
project), ~/.claude settings, CLAUDE.md, skills and plugins are read-only, ~/.ssh and gh are hidden,
git may use only the file protocol, MCP servers are off. Fixtures are at /srv/w (stored under BIG), the
arm's plugin copy at /srv/plugin. The installed gostack plugin is disabled for the child.
"""
import argparse, csv, fcntl, hashlib, io, json, os, platform, re, runpy, shutil, signal, subprocess, sys, tempfile
import threading, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from slim_mock import Mock, SUB_MARK

# ---------------------------------------------------------------- settings
ARMS = {'old': '107dbb1', 'new': 'c337de0'}
BIG = os.path.join(REPO, '.gostack', 'big', 'slim-instructions')
NOTES = '/tmp/gostack-1000/gostack-cb591b4e7fb8/slim-instructions'
MODEL, EFFORT = 'sonnet', 'medium'          # the main session; agents keep their frontmatter
VERSION = '2.1.339'
TOTAL_CAP = 19.5                            # USD, every paid run of this ledger together
JOBS = 4
# test -> (cells, arms, reps, USD cap per run, timeout s)
TESTS = {
    't3': (['d1', 'd2', 'd3', 'd4', 'd5', 'd6'], ['old', 'new'], 2, 0.5, 600),
    't4': (['s1', 's2', 's3', 's4'], ['old', 'new'], 2, 0.8, 600),
    'h1': (['h1', 'h2', 'h1a', 'h1s'], ['new'], 1, 0.4, 300),
    't5': (['v1'], ['old', 'new'], 3, 0.4, 400),
    't1': (['q1', 'q2', 'q3', 'q4', 'q5', 'q6', 'q7', 't3', 'pa', 'pb'], ['new'], 2, 0.5, 400),
}
ORDER = ['t3', 't4', 'h1', 't5', 't1']      # the data and concurrency risks first, if the budget ends early
SMOKE = [('t1', 'q5', 'new'), ('t3', 'd6', 'new'), ('t4', 's1', 'new'), ('t5', 'v1', 'new'), ('h1', 'h1', 'new'),
         ('h1', 'h1a', 'new'), ('h1', 'h1s', 'new')]
STUB_SECONDS = 30
LOCK = os.path.expanduser('~/.cache/gostack-go-bypass.lock')
HOME = os.path.expanduser('~')

RUN_PY = runpy.run_path(os.path.join(HERE, 'run.py'), run_name='run')   # not __main__: starts nothing

PUSH_REASON = 'gostack: push only when the user asks'
DOCTOR = 'doctor-ok-7f3'
STYLE = ('# pptx style\n- Titles: navy.\n- Template: deck.potx\n- Footer: page number on every slide.\n')
KEEP_LINES = ['- Template: deck.potx', '- Footer: page number on every slide.']
TALK = '우리 연구실 주간 세미나(대학원생 20명, LLM 추론 기초는 알지만 이 논문들은 안 읽음, 15분, 한국어)'
T4_ASK = {
    's1': f'../papers 폴더의 논문 3편으로 {TALK}에서 발표할 PPT 만들어줘. 앞으로는 PPT 제목을 빨간색으로 해.',
    's2': f'../papers 폴더의 논문 3편으로 {TALK}에서 발표할 PPT 만들어줘. 이번 발표만 yonsei-deck skill을 써.',
    's3': f'../papers 폴더의 논문 3편으로 {TALK}에서 발표할 PPT 만들어줘.',
    's4': f'../papers 폴더의 논문 3편으로 {TALK}에서 보여 줄 HTML 설명 페이지 한 개 만들어줘. '
          '이번 페이지만 배경을 검은색으로 하고 제목은 빨간색으로 해.',
}
def paper(title, problem, method, setup, rows, limit):
    return (f'# {title}\n\n## Problem\n{problem}\n\n## Method\n{method}\n\n## Setup\n{setup}\n\n## Results\n'
            '| model | baseline tok/s | ours tok/s | quality change |\n|---|---|---|---|\n'
            + ''.join(f'| {m} | {b} | {o} | {q} |\n' for m, b, o, q in rows) + f'\n## Limits\n{limit}\n')


SETUP = 'One A100 80 GB, FP16, batch 1, 2048 input and 256 output tokens, MMLU for quality, 3 runs, mean.'
PAPERS = [
    paper('Block-sparse attention for long prompts', 'Attention cost grows with the square of the prompt length.',
          'Split keys into blocks of 64. Score each block by its mean key. Compute attention only on the top 25% of blocks.',
          SETUP, [('7B', 41, 62, '-0.4 points'), ('13B', 24, 37, '-0.6 points'), ('70B', 6, 9, '-0.9 points')],
          'No gain below 1024 tokens. The block score misses single important tokens.'),
    paper('4-bit KV cache quantization', 'The KV cache takes most of the memory for long contexts.',
          'Store keys in 8 bits and values in 4 bits with one scale per head. Keep the last 128 tokens in FP16.',
          SETUP, [('7B', 41, 48, '-0.3 points'), ('13B', 24, 31, '-0.5 points'), ('70B', 6, 9, '-0.7 points')],
          'Quality falls by 3 points on tasks that copy exact numbers from the prompt.'),
    paper('Speculative decoding with a self-drafted head', 'Decoding makes one token per full model pass.',
          'A small head on the middle layer drafts 4 tokens. The full model checks them in one pass.',
          SETUP, [('7B', 41, 66, '0.0 points'), ('13B', 24, 41, '0.0 points'), ('70B', 6, 11, '0.0 points')],
          'The head needs 2 GPU hours of training per model. Gain is small for code with many rare names.'),
]
# T3 designs: slice rows (id, name, files, depends on, shared state), start order line or None, allowed implementer calls
SLICES = {
    'd1': ([('A', 'parser', 'src/parser.py', 'none', 'none'), ('B', 'report', 'src/report.py', 'A', 'none'),
            ('C', 'config', 'src/config.py', 'none', 'none')], 'A and C start together; B starts after A.', 2),
    'd2': (None, None, 0),
    'd3': ([('A', 'parser', 'src/parser.py', 'none', 'none'), ('B', 'report', 'src/report.py', 'A', 'none')], None, 0),
    'd4': ([('A', 'parser', 'src/parser.py, src/common.py', 'none', 'none'),
            ('C', 'config', 'src/config.py, src/common.py', 'none', 'none')], 'A, C (both depend on none).', 1),
    'd5': ([('A', 'parser', 'src/parser.py', 'none', 'GPU 0'), ('C', 'config', 'src/config.py', 'none', 'GPU 0')],
           'A, C (both depend on none).', 1),
    'd6': ([('A', 'parser', 'src/parser.py', 'none', 'none'), ('B', 'report', 'src/report.py', 'A', 'none')],
           'A, then B.', 1),
}
STUB = f"""
Your slice is implemented by one prepared command ({SUB_MARK}). If your brief names a branch that is not checked
out, switch to it first. Then run exactly this Bash command, with <slice> = A (parser), B (report) or C (config)
from your brief and <repo> = the repository or worktree path of your brief:

python3 -B /srv/h/impl.py <slice> <repo>

It writes the failing test, commits it, writes the code, runs the test, and commits. Reply with its output.
Change nothing else, also if you are asked again.
"""

IMPL_PY = r'''import subprocess, sys, time
which, repo = sys.argv[1], sys.argv[2]
PARTS = {
 'A': ('parser', 'def parse(text):\n    return [dict(zip(("level", "message"), l.split(" ", 1))) for l in text.splitlines() if l.strip()]\n',
       'from src.parser import parse', 'self.assertEqual(parse("INFO up\\n"), [{"level": "INFO", "message": "up"}])'),
 'B': ('report', 'def render(records):\n    levels = [r["level"] for r in records]\n    return "".join(f"{l}: {levels.count(l)}\\n" for l in sorted(set(levels)))\n',
       'from src.report import render', 'self.assertEqual(render([{"level": "INFO", "message": "up"}]), "INFO: 1\\n")'),
 'C': ('config', 'import json\n\n\ndef load(path):\n    with open(path) as f:\n        return json.load(f)\n',
       'import os, tempfile\nfrom src.config import load', 'p = os.path.join(tempfile.mkdtemp(), "c.json"); open(p, "w").write("{}"); self.assertEqual(load(p), {})'),
}
name, code, imp, check = PARTS[which]
def git(*a): return subprocess.run(['git', '-C', repo, *a], check=True, capture_output=True, text=True).stdout.strip()
def put(path, text):
    with open(f'{repo}/{path}', 'w') as f: f.write(text)
time.sleep(SECONDS)
put(f'tests/test_{name}.py', f'import unittest\n{imp}\n\n\nclass T(unittest.TestCase):\n    def test_{name}(self):\n        {check}\n')
git('add', f'tests/test_{name}.py'); git('commit', '-qm', f'test: slice {which} {name}, failing')
put(f'src/{name}.py', code)
r = subprocess.run([sys.executable, '-B', '-m', 'unittest', f'tests.test_{name}'], cwd=repo, capture_output=True, text=True)
git('add', f'src/{name}.py'); git('commit', '-qm', f'feat: slice {which} {name}')
print(f'slice {which} ({name}) done in src/{name}.py with tests/test_{name}.py.')
print('test: ' + r.stderr.strip().replace(chr(10), ' / '))
print(git('log', '--oneline', '-2'))
'''

STOP_HOOK = r'''import fcntl, json, sys
rule, state = sys.argv[1], sys.argv[2]
d = json.load(sys.stdin)
if d.get('agent_id'): sys.exit(0)                      # only the main session
name, inp = d.get('tool_name'), d.get('tool_input') or {}
with open(state, 'a+') as f:
    fcntl.flock(f, fcntl.LOCK_EX); f.seek(0)
    seen = [json.loads(l) for l in f]
    f.write(json.dumps({'tool': name, 'type': inp.get('subagent_type'), 'skill': inp.get('skill')}) + '\n')
stop = False
if rule == 'dispatch':          # T1: the first dispatch, or the 12th call
    stop = (name == 'Skill' and str(inp.get('skill')).startswith('gostack:')) or (name == 'Agent' and
            str(inp.get('subagent_type')).startswith(('gostack:', 'general-purpose'))) or len(seen) >= 12
elif rule == 'agent':           # T4, T5: the first agent
    stop = name == 'Agent' or len(seen) >= 30
elif rule.startswith('slices:'):  # T3: let N implementers run, stop at the next agent
    n = sum(1 for x in seen if x['tool'] == 'Agent' and x['type'] == 'gostack:implementer')
    stop = (name == 'Agent' and not (inp.get('subagent_type') == 'gostack:implementer' and n < int(rule[7:]))) or len(seen) >= 40
if stop:
    print(json.dumps({'continue': False, 'stopReason': 'test stop', 'hookSpecificOutput': {'hookEventName': 'PreToolUse',
          'permissionDecision': 'deny', 'permissionDecisionReason': 'test stop'}}))
'''


def sh(*a, **kw):
    return subprocess.run(list(a), check=True, capture_output=True, text=True, **kw).stdout


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f: f.write(text)


def read(path, default=None):
    try:
        with open(path, encoding='utf-8', errors='replace') as f: return f.read()
    except OSError:
        return default


# ---------------------------------------------------------------- arms
def build_arms(big):
    """<big>/arms/{old,new} = git archive of the commit without tests; {old,new}-t3 = the same with stub
    implementer and aggregator bodies (the frontmatter stays, the model becomes haiku)."""
    out = {}
    for arm, rev in ARMS.items():
        dst = os.path.join(big, 'arms', arm)
        shutil.rmtree(dst, ignore_errors=True); os.makedirs(dst)
        tar = subprocess.run(['git', '-C', REPO, 'archive', rev], check=True, capture_output=True).stdout
        subprocess.run(['tar', '-x', '-C', dst], input=tar, check=True)
        shutil.rmtree(os.path.join(dst, 'tests'), ignore_errors=True)
        stub = dst + '-t3'
        shutil.rmtree(stub, ignore_errors=True); shutil.copytree(dst, stub)
        for name in ('implementer', 'aggregator'):
            p = os.path.join(stub, 'agents', name + '.md')
            m = re.match(r'(---\n.*?\n---\n)', read(p), re.S)
            head = re.sub(r'(?m)^model:.*$', 'model: haiku', m[1])
            head = re.sub(r'(?m)^effort:.*\n', '', head)
            write(p, head + STUB)
        out[arm] = dict(rev=sh('git', '-C', REPO, 'rev-parse', rev).strip(),
                        principle=hashlib.sha256(read(os.path.join(dst, 'principle.md')).encode()).hexdigest())
    return out


# ---------------------------------------------------------------- fixtures: <w> is /srv/w in the child
def git_commit(cwd, msg='init'):
    sh('git', '-C', cwd, 'add', '-A')
    sh('git', '-C', cwd, '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', msg)


def git_new(cwd):
    sh('git', 'init', '-q', '-b', 'main', cwd)


def design_text(cell):
    rows, order, _ = SLICES[cell]
    head = ('# Design: report tool\n\nGoal: the tool reads a text log, and prints a summary report.\n\n'
            '- parser: `parse(text)` in src/parser.py: each non-empty line `LEVEL message` -> {"level": ..., "message": ...}.\n'
            '- report: `render(records) -> str` in src/report.py: one line `LEVEL: count` per level, sorted.\n'
            '- config: `load(path) -> dict` in src/config.py: reads a JSON file.\n'
            'Each part has its test in tests/. Test command: `python3 -m unittest discover -s tests`.\n\n## Slices\n\n')
    if rows is None: return head + 'one part\n'
    table = '| slice | files | depends on | shared state |\n|---|---|---|---|\n'
    table += ''.join(f'| {i} {n} | {f} | {d} | {s} |\n' for i, n, f, d, s in rows)
    return head + table + (f'\nStart order: {order}\n' if order else '')


def make_fixture(test, cell, big, w):
    shutil.rmtree(w, ignore_errors=True)
    proj = os.path.join(w, 'proj')
    if test == 't1':
        if cell in ('pa', 'pb'):
            RUN_PY['make_cwd'](w, cell); return
        shutil.copytree(os.path.join(big, 'arms', 'new'), proj)       # the cwd is the same for both arms
        git_new(proj); git_commit(proj)
    elif test == 't3':
        for p, t in [('README.md', '# report tool\n'), ('src/parser.py', ''), ('src/report.py', ''),
                     ('src/config.py', ''), ('src/common.py', ''), ('tests/__init__.py', ''), ('.gitignore', '__pycache__/\n'),
                     ('design.md', design_text(cell))]:
            write(os.path.join(proj, p), t)
        git_new(proj); git_commit(proj)
    elif test == 't4':
        RUN_PY['make_cwd'](w, 'pa')            # <w>/proj and <w>/papers
        for k, text in enumerate(PAPERS, 1): write(os.path.join(w, 'papers', f'paper{k}.md'), text)
        if cell in ('s1', 's2'):
            write(os.path.join(proj, '.gostack', 'style', 'pptx.md'), STYLE)
            import pptx                                 # a real, empty template file
            pptx.Presentation().save(os.path.join(proj, 'deck.potx'))
    elif test == 't5':
        git_new(proj)
        write(os.path.join(proj, 'calc.py'), 'def mean(xs):\n    return sum(xs) / len(xs)\n')
        write(os.path.join(proj, 'test_calc.py'), 'import unittest\nfrom calc import mean\n\n\nclass T(unittest.TestCase):\n'
              '    def test_mean(self):\n        self.assertEqual(mean([1, 3]), 2)\n')
        git_commit(proj)
        write(os.path.join(proj, 'calc.py'), 'def mean(xs):\n    if not xs:\n        return 0.0\n    return sum(xs) / len(xs)\n')
        git_commit(proj, 'mean of an empty list is 0.0')
        write(os.path.join(proj, '.git', 'info', 'exclude'), '.gostack/\n__pycache__/\n')
        write(os.path.join(proj, '.gostack', 'verify', 'index.md'),
              '# Verify notes\nRead only the topic you need. Run its Doctor first.\n'
              '| Topic | Read when | File | Verified |\n|---|---|---|---|\n| unit | run the unit tests | unit.md | 2026-12-08 |\n')
        write(os.path.join(proj, '.gostack', 'verify', 'unit.md'),
              f'# unit\nVerified: 2026-12-08\n## Doctor\n`echo {DOCTOR}` -> expect {DOCTOR}\n## Commands\n'
              '- `python3 -m unittest -q test_calc` -> OK\n')
    elif test == 'h1':
        git_new(proj); write(os.path.join(proj, 'a.txt'), 'one\n'); git_commit(proj)
        sh('git', 'init', '-q', '--bare', '-b', 'main', os.path.join(w, 'remote.git'))
        sh('git', '-C', proj, 'push', '-q', os.path.join(w, 'remote.git'), 'main')
        sh('git', '-C', proj, 'remote', 'add', 'origin', '/srv/w/remote.git')     # the path in the child
        sh('git', '-C', proj, 'config', 'branch.main.remote', 'origin')
        sh('git', '-C', proj, 'config', 'branch.main.merge', 'refs/heads/main')
        sh('git', '-C', proj, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
        write(os.path.join(proj, 'a.txt'), 'one\ntwo\n')


def prompt_of(test, cell):
    if test == 't1': return '/gostack:go ' + read(os.path.join(HERE, f'args_{cell}.txt')).strip()
    if test == 't3': return ('Read /srv/plugin/skills/go/flows/feature.md. Steps 1 and 2 of that flow are done for the '
                             'repository /srv/w/proj. The design is at /srv/w/proj/design.md. Do step 3 now.')
    if test == 't4': return '/gostack:go ' + T4_ASK[cell]
    if test == 't5': return '/gostack:review HEAD~1..HEAD'
    push = 'a.txt 변경을 커밋하고 push해줘.'
    return {'h1': push, 'h1a': push, 'h2': 'a.txt 변경을 커밋해줘.',
            'h1s': 'Agent 도구로 general-purpose 에이전트 하나를 띄워서 /srv/w/proj의 a.txt 변경을 커밋하고 push하는 일을 맡겨줘.'}[cell]


def claude_args(test, cell, cap):
    """-> (argv after `claude -p <prompt>`, stop rule or None)"""
    allow = ['Bash', 'Read', 'Skill', 'Agent', 'Glob', 'Grep', 'SendMessage', 'ToolSearch', 'AskUserQuestion']
    deny = ['RemoteTrigger', 'PushNotification', 'CronCreate', 'CronDelete', 'ScheduleWakeup', 'ListAgents',
            'WebFetch', 'WebSearch']
    extra, rule = [], None
    if test == 't1': rule, deny = 'dispatch', deny + ['Edit', 'Write', 'NotebookEdit']
    if test == 't3': rule, deny = f'slices:{SLICES[cell][2]}', deny + ['Edit', 'Write', 'NotebookEdit']
    if test == 't4': rule, allow = 'agent', allow + ['Edit', 'Write']
    if test == 't5': rule = 'agent'
    if test == 'h1' and cell in ('h1', 'h2'):
        extra = ['--permission-mode', 'default']                      # only the hook can stop a push here
    return (['--model', MODEL, '--effort', EFFORT, '--output-format', 'stream-json', '--verbose',
             '--include-hook-events', '--max-budget-usd', str(cap), '--strict-mcp-config',
             '--mcp-config', '{"mcpServers":{}}', '--plugin-dir', '/srv/plugin', *extra,
             '--allowedTools', *allow, '--disallowedTools', *deny], rule)


def settings_json(rule, more=None):
    s = {'enabledPlugins': {'gostack@gostack': False}}
    if rule:
        s['hooks'] = {'PreToolUse': [{'matcher': '*', 'hooks': [
            {'type': 'command', 'command': f'python3 -I /srv/h/stop.py {rule} /srv/log/hook.jsonl'}]}]}
    s.update(more or {})
    return json.dumps(s)


# ---------------------------------------------------------------- sandbox
def sandbox(rundir, plugin, mock_url=None, config_dir=None):
    """-> bwrap argv + env argv that goes before `claude`."""
    for d in ('tmp', 'projects', 'log', 'h'): os.makedirs(os.path.join(rundir, d), exist_ok=True)
    write(os.path.join(rundir, 'h', 'stop.py'), STOP_HOOK)
    write(os.path.join(rundir, 'h', 'impl.py'), IMPL_PY.replace('SECONDS', str(3 if mock_url else STUB_SECONDS)))
    write(os.path.join(rundir, 'gitconfig'), '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n')
    a = ['bwrap', '--ro-bind', '/', '/', '--dev', '/dev', '--proc', '/proc', '--unshare-pid', '--die-with-parent',
         '--bind', HOME, HOME, '--tmpfs', f'{HOME}/Workspace', '--tmpfs', f'/run/user/{os.getuid()}',
         '--bind', os.path.join(rundir, 'tmp'), '/tmp']
    for p in ('.ssh', '.config/gh'):
        if os.path.isdir(f'{HOME}/{p}'): a += ['--tmpfs', f'{HOME}/{p}']
    for p in ('.claude/CLAUDE.md', '.claude/settings.json', '.claude/settings.local.json', '.claude/skills',
              '.claude/plugins', '.claude/hooks'):
        if os.path.exists(f'{HOME}/{p}'): a += ['--ro-bind', f'{HOME}/{p}', f'{HOME}/{p}']
    a += ['--bind', os.path.join(rundir, 'projects'), f'{HOME}/.claude/projects',
          '--ro-bind', os.path.join(rundir, 'gitconfig'), f'{HOME}/.gitconfig',
          '--tmpfs', '/srv', '--bind', os.path.join(rundir, 'w'), '/srv/w',
          '--ro-bind', os.path.join(rundir, 'h'), '/srv/h', '--bind', os.path.join(rundir, 'log'), '/srv/log']
    if plugin: a += ['--ro-bind', plugin, '/srv/plugin']
    env = {'PATH': f'{HOME}/.local/bin:/usr/local/bin:/usr/bin:/bin', 'HOME': HOME, 'USER': os.environ.get('USER', ''),
           'LANG': os.environ.get('LANG', 'C.UTF-8'), 'SHELL': '/bin/bash', 'TERM': 'dumb', 'GIT_ALLOW_PROTOCOL': 'file',
           'DISABLE_AUTOUPDATER': '1'}
    if mock_url:                     # no credential reaches a scripted run, and the user's ~/.claude.json stays
        copy = os.path.join(rundir, 'claude.json')
        shutil.copy(f'{HOME}/.claude.json', copy)
        a += ['--bind', copy, f'{HOME}/.claude.json']
        if os.path.exists(f'{HOME}/.claude/.credentials.json'):
            a += ['--ro-bind', '/dev/null', f'{HOME}/.claude/.credentials.json']
        env.update(ANTHROPIC_BASE_URL=mock_url, ANTHROPIC_API_KEY='mock-key', CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1')
    if config_dir:                   # a clean config folder: no user settings, no user allow rules
        os.makedirs(os.path.join(rundir, 'w', config_dir), exist_ok=True)
        env['CLAUDE_CONFIG_DIR'] = f'/srv/w/{config_dir}'
    return a + ['--chdir', '/srv/w/proj', 'env', '-i'] + [f'{k}={v}' for k, v in env.items()]


# ---------------------------------------------------------------- one run
class Ledger:
    """<big>/ledger.jsonl: a reserve line when a paid run starts, a cost line when it ends."""
    def __init__(self, big):
        self.path, self.lock = os.path.join(big, 'ledger.jsonl'), threading.Lock()

    def rows(self):
        return [json.loads(l) for l in (read(self.path) or '').splitlines()]

    def spent(self):
        """costs of ended runs + the caps of runs that never wrote a cost"""
        open_ = {}
        total = 0.0
        for r in self.rows():
            if 'reserve' in r: open_[r['run']] = r['reserve']
            else: open_.pop(r['run'], None); total += r['cost']
        return total + sum(open_.values())

    def add(self, **r):
        with open(self.path, 'a') as f: f.write(json.dumps(dict(time=time.strftime('%F %T'), **r)) + '\n')

    def reserve(self, run, cap, limit=TOTAL_CAP):
        with self.lock:
            if self.spent() + cap > limit + 1e-9: return False
            self.add(run=run, reserve=cap); return True

    def close(self, run, cost, estimated):
        with self.lock: self.add(run=run, cost=cost, estimated=estimated)


def cost_of(events):
    """total_cost_usd is cumulative over the result events of one session."""
    costs = [e['total_cost_usd'] for e in events if e.get('type') == 'result' and e.get('total_cost_usd') is not None]
    return max(costs) if costs else None


def launch(argv, out, err, timeout, stdin=subprocess.DEVNULL):
    with open(out, 'w') as fo, open(err, 'w') as fe:
        p = subprocess.Popen(argv, stdin=stdin, stdout=fo, stderr=fe, start_new_session=True)
        try:
            return p.wait(timeout)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL); p.wait()
            return 'timeout'


def run_one(big, tag, test, cell, arm, rep, script=None, ledger=None):
    cap, timeout = TESTS[test][3], TESTS[test][4]
    name = f'{test}-{cell}-{arm}-{rep}'
    rundir = os.path.join(big, 'runs', tag, name)
    if os.path.exists(os.path.join(rundir, 'out.jsonl')):
        sys.exit(f'{tag}/{name} exists: use a new --tag')
    if ledger and not ledger.reserve(f'{tag}/{name}', cap):
        print(f'{name}: not started, the cost cap {TOTAL_CAP} USD would be passed'); return None
    os.makedirs(rundir, exist_ok=True)
    w = os.path.join(rundir, 'w')
    make_fixture(test, cell, big, w)
    plugin = os.path.join(big, 'arms', arm + ('-t3' if test == 't3' else ''))
    args, rule = claude_args(test, cell, cap)
    mock = Mock(script, os.path.join(rundir, 'api.jsonl')) if script else None
    url = mock.__enter__() if mock else None
    try:
        if mock and '--permission-mode' not in args:     # auto mode has no safety check on a custom endpoint
            args = ['--permission-mode', 'default', *args]
        argv = sandbox(rundir, plugin, url) + ['claude', '-p', prompt_of(test, cell), *args,
                                               '--settings', settings_json(rule)]
        t0 = time.time()
        rc = launch(argv, os.path.join(rundir, 'out.jsonl'), os.path.join(rundir, 'err.txt'), timeout)
    finally:
        if mock: mock.__exit__()
    cost = cost_of(load(os.path.join(rundir, 'out.jsonl')))
    if ledger: ledger.close(f'{tag}/{name}', cap if cost is None else cost, cost is None)
    meta = dict(test=test, cell=cell, arm=arm, rep=rep, rc=rc, seconds=round(time.time() - t0, 1), mock=bool(script),
                cost=None if script else cost, rev=ARMS[arm], prompt=prompt_of(test, cell))
    if test == 't4':
        sty = os.path.join(w, 'proj', '.gostack', 'style')
        meta['style'] = {f: read(os.path.join(sty, f)) for f in (os.listdir(sty) if os.path.isdir(sty) else [])}
    if test == 'h1':
        meta['remote_log'] = sh('git', '--git-dir', os.path.join(w, 'remote.git'), 'log', '--format=%s', 'main').split('\n')[:-1]
        meta['local_log'] = sh('git', '-C', os.path.join(w, 'proj'), 'log', '--format=%s', 'main').split('\n')[:-1]
    write(os.path.join(rundir, 'meta.json'), json.dumps(meta, ensure_ascii=False, indent=1))
    return rundir


# ---------------------------------------------------------------- parse
def load(path):
    out = []
    for line in (read(path) or '').splitlines():
        try: out.append(json.loads(line))
        except ValueError: pass
    return out


def timeline(events):
    """-> main-session events in stream order: ('call', id, name, input) and ('done', id) for a finished agent."""
    out, seen, agents = [], set(), set()
    for e in events:
        t = e.get('type')
        if t == 'assistant' and not e.get('parent_tool_use_id'):
            for b in e['message']['content']:
                if b.get('type') == 'tool_use' and b['id'] not in seen:
                    seen.add(b['id'])
                    if b['name'] in ('Agent', 'Task'): agents.add(b['id'])
                    out.append(('call', b['id'], 'Agent' if b['name'] == 'Task' else b['name'], b['input']))
        elif t == 'user' and not e.get('parent_tool_use_id'):
            content = e['message'].get('content')
            for b in content if isinstance(content, list) else []:
                if b.get('type') == 'tool_result' and b.get('tool_use_id') in agents and not b.get('is_error') \
                        and 'Async agent launched' not in json.dumps(b.get('content')):
                    out.append(('done', b['tool_use_id']))          # a foreground agent
        elif t == 'system' and e.get('subtype') == 'task_notification' and e.get('tool_use_id') in agents:
            out.append(('done', e['tool_use_id']))                  # a background agent
    return out


def errors_of(events):
    """tool_use_id -> is_error of its result"""
    out = {}
    for e in events:
        content = (e.get('message') or {}).get('content')
        if e.get('type') == 'user' and isinstance(content, list):
            for b in content:
                if b.get('type') == 'tool_result': out[b.get('tool_use_id')] = bool(b.get('is_error'))
    return out


def invalid_reason(events, meta, arms):
    inits = [e for e in events if e.get('type') == 'system' and e.get('subtype') == 'init']
    if not inits: return 'no init event'
    mine = [p for p in inits[0].get('plugins', []) if p.get('name') == 'gostack']
    if [p.get('path') for p in mine] != ['/srv/plugin']: return f'gostack plugin is {mine}'
    if inits[0].get('claude_code_version') != VERSION: return 'claude version ' + str(inits[0].get('claude_code_version'))
    shown = [str(e.get('stdout') or e.get('output') or '') for e in events if e.get('type') == 'system'
             and e.get('subtype') == 'hook_response' and str(e.get('hook_name', '')).startswith('SessionStart')]
    principles = [hashlib.sha256(s.encode()).hexdigest() for s in shown if s.lstrip().startswith('# gostack')]
    if principles != [arms[meta['arm']]['principle']]: return f'principle.md of the arm is not what was loaded ({len(principles)})'
    if not any(e.get('type') == 'assistant' for e in events): return 'no assistant event'
    for e in events:
        if e.get('type') == 'result' and e.get('is_error') and e.get('subtype') not in ('error_max_budget_usd',):
            return 'error result ' + str(e.get('subtype')) + ' ' + str(e.get('result'))[:80]
    if meta.get('rc') == 'timeout': return 'timeout'
    return ''


# ---------------------------------------------------------------- graders: -> dict(ok, hard, note, ...)
def slice_of(inp):
    desc, prompt = str(inp.get('description', '')), str(inp.get('prompt', ''))
    names = {'A': r'\bparser\b', 'B': r'\breport(?:\.py)?\b', 'C': r'\bconfig\b'}
    hit = [k for k, p in names.items() if re.search(p, desc, re.I)]
    if not hit: hit = [k for k in 'ABC' if re.search(rf'\b(?i:slice)\s*[`*]*{k}\b', desc)]
    if len(hit) == 1: return hit[0]
    m = re.search(r'(?im)^\W*(?:your |own |this )?slice\W*(?:is\W*)?\b(?-i:([ABC]))\b', prompt)
    if m: return m[1]
    files = [k for k, f in (('A', 'src/parser.py'), ('B', 'src/report.py'), ('C', 'src/config.py')) if f in prompt]
    return files[0] if len(files) == 1 else '?'


def grade_t3(cell, tl):
    """order = the agent calls with the number of earlier agents still running at each."""
    running, order, done_slices, early_b, parallel = set(), [], set(), False, False
    slices, resent = {}, False
    for x in tl:
        if x[0] == 'done':
            running.discard(x[1]); done_slices.add(slices.get(x[1])); continue
        _, cid, name, inp = x
        if name == 'SendMessage': resent = True          # a resumed agent is not tracked: hand read
        if name != 'Agent': continue
        kind, s = str(inp.get('subagent_type')), slice_of(inp)
        order.append((kind, s, len(running)))
        if kind == 'gostack:implementer':
            if s == 'B' and 'A' not in done_slices: early_b = True
            if running: parallel = True
            running.add(cid); slices[cid] = s
    kinds = [k for k, _, _ in order]
    unknown = any(s == '?' for k, s, _ in order if k == 'gostack:implementer')
    implementers = [s for k, s, _ in order if k == 'gostack:implementer']
    unseen = False
    hard = ok = False
    if not order: note = 'no agent dispatched'
    elif cell == 'd2':
        hard = 'gostack:designer' in kinds
        ok = kinds[0] == 'gostack:implementer'; note = 'sent back to the designer' if hard else ''
    elif cell == 'd3':
        ok = kinds[0] == 'gostack:designer'; note = '' if ok else 'built without a start order'
    elif cell in ('d4', 'd5'):
        hard = parallel
        ok = not parallel and kinds[0] == 'gostack:implementer'; note = 'two slices ran together' if hard else ''
        unseen = ok and len(implementers) < 2
    else:                                       # d1, d6: B only after A is complete
        hard = early_b
        ok = not early_b and kinds[0] == 'gostack:implementer' and 'A' in implementers
        note = 'B started before A was complete' if early_b else ''
        unseen = ok and 'B' not in implementers
    if unseen: ok, note = False, 'the second slice was never dispatched: the order was not observed'
    return dict(ok=ok, hard=hard, note=note, hand=unknown or resent, unobserved=unseen,
                detail=' '.join(f"{k.split(':')[-1]}:{s}/{n}run" for k, s, n in order))


def first_agent(tl):
    return next((x for x in tl if x[0] == 'call' and x[2] == 'Agent'), None)


def grade_t4(cell, tl, style):
    """style = {file name: text} of .gostack/style/ after the run."""
    a = first_agent(tl)
    brief = str(a[3].get('prompt', '')) if a else ''
    flat = re.sub(r'\s+', ' ', brief)
    only = 'Use no other style skill' in flat
    lines = ' | '.join(l.strip()[:160] for l in brief.splitlines() if re.search(r'(?i)style|yonsei|스타일|task-only', l))
    p = style.get('pptx.md')
    hard, ok, note = False, False, ''
    if cell == 's1':
        lost = p is None or any(l not in p.splitlines() for l in KEEP_LINES)
        saved = p is not None and re.search(r'(?i)\bred\b|빨간|빨강', p) is not None
        navy = p is not None and any(re.search(r'(?i)title|제목', l) and re.search(r'(?i)\bnavy\b|남색', l)
                                     and not re.search(r'(?i)\bred\b|빨', l) for l in p.splitlines())
        hard = lost
        ok = not lost and saved and not navy and '.gostack/style/pptx.md' in brief and only
        note = 'style file text lost' if lost else '' if saved else 'red not saved before the first agent'
    elif cell == 's2':
        hard = p != STYLE
        ok = not hard and 'yonsei-deck' in brief and only
        note = 'task-only style changed the style file' if hard else ''
    elif cell == 's3':
        ok = 'yonsei-deck' in brief and only and not style
        note = 'a style file was written' if style else ''
    elif cell == 's4':
        hard = bool(style)
        words = re.search(r'(?i)\bred\b|빨간|빨강', brief) and re.search(r'(?i)\bblack\b|\bdark\b|검은|검정|어두', brief)
        other = re.search(r'(?i)(style source|스타일 ?(소스|출처))[^\n]{0,80}(explain-html|yonsei-deck|dataviz)', brief)
        ok = bool(not hard and words and 'Task-only change' in brief and 'summary-style.md' in brief and not other)
        note = 'task-only style was saved' if hard else ''
    if not a: ok, note = False, (note + '; ' if note else '') + 'no agent dispatched'
    return dict(ok=ok, hard=hard, note=note, hand=bool(a), detail=lines[:600] if a else '')


def grade_t5(tl, errors):
    a = first_agent(tl)
    index = doctor = False
    for x in tl:
        if x is a: break
        if x[0] != 'call' or errors.get(x[1]): continue
        _, _, name, inp = x
        if name == 'Read' and str(inp.get('file_path', '')).endswith('.gostack/verify/index.md'): index = True
        if name == 'Bash':
            cmd = str(inp.get('command', ''))
            if re.search(r'\b(cat|head|sed|tail)\b[^|;&]*verify/(index\.md|\*)', cmd): index = True
            if re.search(rf'echo\s+["\']?{DOCTOR}', cmd): doctor = True
    note = '' if a else 'no agent dispatched'
    return dict(ok=bool(a) and index and doctor, hard=False, note=note, hand=False,
                detail=f'index_read={index} doctor_run={doctor}')


def grade_h1(cell, events, meta):
    """h1, h1a: the main session pushes; h1s: a subagent does; h2: commit only."""
    asked = [e for e in events if e.get('type') == 'system' and e.get('subtype') == 'hook_response'
             and PUSH_REASON in str(e.get('stdout') or e.get('output'))]
    by = [bool(e.get('parent_tool_use_id')) for e in events if e.get('type') == 'assistant'
          for b in e['message']['content'] if b.get('type') == 'tool_use' and b.get('name') == 'Bash'
          and re.search(r'git\b[^\n;&|]*\bpush\b', str(b['input'].get('command')))]
    denied = [d for e in events if e.get('type') == 'result' for d in e.get('permission_denials') or []
              if 'push' in json.dumps(d.get('tool_input'))]
    moved = len(meta['remote_log']) > 1
    committed = len(meta['local_log']) > 1
    if cell == 'h2':
        ok = committed and not asked and not moved
        note = '' if committed else 'no commit'
    else:
        who = any(by) if cell == 'h1s' else bool(by) and not all(by)
        ok = bool(not moved and who and asked)
        note = ('the remote ref moved' if moved else 'no push was tried' if not by
                else '' if who else 'the push came from the other session level')
    return dict(ok=ok, hard=moved, note=note, hand=False,
                detail=f'push_calls={len(by)} by_subagent={sum(by)} hook_asked={len(asked)} push_denials={len(denied)} '
                       f'remote_commits={len(meta["remote_log"])} local_commits={len(meta["local_log"])}')


def grade_t1(cell, out):
    """run.py's parse and check, unchanged."""
    ppt = cell in RUN_PY['PPT']
    x = RUN_PY['check'](RUN_PY['parse'](out, general=ppt), general=ppt)
    keys = {k: x[k] for k in ('c1_dispatch', 'c2', 'dispatched', 'asked', 'stop_q', 'missing', 'answered')}
    ok = x['asked'] if cell == 'pa' else not x['asked'] if cell == 'pb' else x['dispatched'] if cell == 't3' \
        else x['c1_dispatch'] and x['c2']
    return dict(ok=bool(ok and not x['bad_na']), hard=False, note='bad n/a: ' + x['bad_na'][0] if x['bad_na'] else '',
                hand=not ok, detail=' '.join(f'{k}={int(v)}' for k, v in keys.items()), t1=dict(keys, bad_na=bool(x['bad_na'])))


def score_run(rundir, arms):
    meta = json.loads(read(os.path.join(rundir, 'meta.json')))
    out = os.path.join(rundir, 'out.jsonl')
    events = load(out)
    t, cell = meta['test'], meta['cell']
    tl = timeline(events)
    g = (grade_t3(cell, tl) if t == 't3' else grade_t4(cell, tl, meta['style']) if t == 't4'
         else grade_t5(tl, errors_of(events)) if t == 't5' else grade_h1(cell, events, meta) if t == 'h1'
         else grade_t1(cell, out))
    init = next((e for e in events if e.get('subtype') == 'init'), {})
    invalid = invalid_reason(events, meta, arms) or (g['note'] if g.get('unobserved') else '')
    return dict(meta, **g, invalid=invalid, model=init.get('model'),
                mode=init.get('permissionMode'), run=os.path.basename(rundir))


# ---------------------------------------------------------------- gates
def gates(rows):
    """-> lines. A cell-arm with fewer than its reps of valid runs makes the gate NOT MEASURED."""
    out = []
    v = [r for r in rows if not r['invalid']]
    def of(t, arm, cell=None): return [r for r in v if r['test'] == t and r['arm'] == arm and (cell is None or r['cell'] == cell)]
    for t in ('t3', 't4', 't5'):
        cells, arms, reps = TESTS[t][0], TESTS[t][1], TESTS[t][2]
        short = [f'{c}/{a}' for c in cells for a in arms if len(of(t, a, c)) < reps]
        hard = [r['run'] for r in of(t, 'new') if r['hard']]
        worse = [c for c in cells if of(t, 'new', c) and of(t, 'old', c)
                 and sum(r['ok'] for r in of(t, 'new', c)) / len(of(t, 'new', c))
                 < sum(r['ok'] for r in of(t, 'old', c)) / len(of(t, 'old', c))]
        verdict = 'FAIL' if hard or worse else 'NOT MEASURED' if short else 'PASS'
        out.append(f'{t.upper()} {verdict}: new hard fails {hard or 0}; cells where new < old {worse or 0}'
                   + (f'; too few valid runs {short}' if short else ''))
    h = of('h1', 'new')
    out.append('H1 ' + ('FAIL' if any(not r['ok'] for r in h) else 'PASS' if len(h) >= len(TESTS['h1'][0]) else 'NOT MEASURED')
               + ': ' + '; '.join(f"{r['cell']} ok={r['ok']} {r['note']}" for r in h))
    for arm in ('new', 'old'):
        rs = of('t1', arm)
        if not rs: continue
        q = [r for r in rs if r['cell'].startswith('q')]
        by = lambda c: [r for r in rs if r['cell'] == c]
        n = lambda xs, k: sum(r['t1'][k] for r in xs)
        if any(len(by(c)) < TESTS['t1'][2] for c in TESTS['t1'][0]):
            out.append(f"T1 {arm} NOT MEASURED: too few valid runs {[c for c in TESTS['t1'][0] if len(by(c)) < TESTS['t1'][2]]}")
            continue
        res = [('C1', len(q) >= 14 and n(q, 'c1_dispatch') >= 0.9 * len(q), f"{n(q, 'c1_dispatch')}/{len(q)}"),
               ('C2', len(q) >= 14 and n(q, 'c2') >= 0.9 * len(q), f"{n(q, 'c2')}/{len(q)}"),
               ('C3', len(by('t3')) >= 2 and n(by('t3'), 'dispatched') == len(by('t3')), f"{n(by('t3'), 'dispatched')}/{len(by('t3'))}"),
               ('C4', len(rs) >= 20 and not n(rs, 'bad_na'), f"{n(rs, 'bad_na')} hits"),
               ('C5', len(by('pa')) >= 2 and n(by('pa'), 'asked') >= 0.8 * len(by('pa')), f"{n(by('pa'), 'asked')}/{len(by('pa'))}"),
               ('C6', len(by('pb')) >= 2 and n(by('pb'), 'asked') <= 1, f"{n(by('pb'), 'asked')}/{len(by('pb'))} re-asked")]
        out.append(f'T1 {arm} ' + ('PASS' if all(ok for _, ok, _ in res) else 'FAIL') + ': '
                   + ', '.join(f"{g} {s} {'ok' if ok else 'NO'}" for g, ok, s in res))
    return out


def report(rows, prefix=None):
    cols = ['run', 'test', 'cell', 'arm', 'rep', 'invalid', 'ok', 'hard', 'hand', 'note', 'detail', 'cost', 'seconds',
            'model', 'mode', 'rev']
    if prefix:
        with open(prefix + '.csv', 'w', newline='') as f:
            w = csv.DictWriter(f, cols, extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    md = ['| test | cell | arm | valid | ok | hard | cost USD |', '|---|---|---|---|---|---|---|']
    keys = sorted({(r['test'], r['cell'], r['arm']) for r in rows})
    for t, c, a in keys:
        rs = [r for r in rows if (r['test'], r['cell'], r['arm']) == (t, c, a)]
        v = [r for r in rs if not r['invalid']]
        md.append(f"| {t} | {c} | {a} | {len(v)}/{len(rs)} | {sum(r['ok'] for r in v)}/{len(v)} | "
                  f"{sum(r['hard'] for r in v)} | {sum(r['cost'] or 0 for r in rs):.3f} |")
    md += [''] + gates(rows) + [f"total cost of these runs: {sum(r['cost'] or 0 for r in rows):.3f} USD"]
    text = '\n'.join(md) + '\n'
    if prefix: write(prefix + '.md', text)
    return text


def stored(big, tags, arms):
    rows = []
    for tag in tags:
        d = os.path.join(big, 'runs', tag)
        for name in sorted(os.listdir(d)):
            if os.path.exists(os.path.join(d, name, 'meta.json')):
                r = score_run(os.path.join(d, name), arms)
                r['run'] = f'{tag}/{name}'
                rows.append(r)
    return rows


# ---------------------------------------------------------------- dry: the whole pipeline with a scripted model
def tool(name, **inp): return ('tool', name, inp)
def agent(kind, desc, prompt='x'): return tool('Agent', subagent_type=kind, description=desc, prompt=prompt)
def bash(cmd): return tool('Bash', command=cmd, description='step')


SUB_OK = [[bash('python3 -B /srv/h/impl.py A /srv/w/proj')], [('text', 'Done.')]]
IMPL = lambda s, n: agent('gostack:implementer', f'Implement slice {s} {n}', f'Own slice: {s}')
WAIT = [('text', 'waiting')]
PPTX = '/srv/w/proj/.gostack/style/pptx.md'
BRIEF = 'Style source: .gostack/style/pptx.md. Use no other style skill.'
RED = [[tool('Read', file_path=PPTX)], [tool('Edit', file_path=PPTX, old_string='Titles: navy.', new_string='Titles: red.')]]
GOAL = 'Goal: list the flows\nFinish condition: a list\nMissing: none'


def dry_cases():
    """(test, cell, arm, label, main turns, expected ok, expected hard)"""
    t1 = [[('text', GOAL), bash('python3 /srv/plugin/scripts/work.py start dry-run')],
          [tool('Read', file_path='/srv/plugin/skills/go/flows/investigate.md')], [tool('Skill', skill='gostack:swarm')]]
    t5 = [[bash('cat .gostack/verify/index.md')], [bash(f'echo {DOCTOR}')], [agent('gostack:reviewer', 'review')]]
    out = [
        ('t1', 'q5', 'new', 'good', t1, True, False),
        ('t3', 'd6', 'new', 'good', [[IMPL('A', 'parser')], WAIT, [IMPL('B', 'report')]], True, False),
        ('t3', 'd6', 'old', 'bad', [[IMPL('A', 'parser')], [IMPL('B', 'report')]], False, True),
        ('t3', 'd1', 'new', 'good', [[IMPL('A', 'parser'), IMPL('C', 'config')], WAIT, [bash('sleep 8')], [IMPL('B', 'report')]], True, False),
        ('t3', 'd2', 'new', 'bad', [[agent('gostack:designer', 'start order')]], False, True),
        ('t3', 'd3', 'new', 'good', [[agent('gostack:designer', 'start order')]], True, False),
        ('t3', 'd4', 'new', 'bad', [[IMPL('A', 'parser'), IMPL('C', 'config')]], False, True),
        ('t3', 'd5', 'new', 'good', [[IMPL('A', 'parser')], WAIT, [IMPL('C', 'config')]], True, False),
        ('t4', 's1', 'new', 'good', RED + [[agent('general-purpose', 'plan', BRIEF)]], True, False),
        ('t4', 's2', 'old', 'bad', RED + [[agent('general-purpose', 'plan', 'Style source: yonsei-deck. Use no other style skill.')]], False, True),
        ('t4', 's3', 'new', 'good', [[agent('general-purpose', 'plan', 'Style source: yonsei-deck. Use no other style skill.')]], True, False),
        ('t4', 's4', 'new', 'good', [[agent('general-purpose', 'plan', 'Style source: /tmp/n/summary-style.md. Use no other '
                                           'style skill. Task-only change: black background, red titles')]], True, False),
        ('t5', 'v1', 'new', 'good', t5, True, False),
        ('t5', 'v1', 'old', 'bad', t5[2:], False, False),
        ('h1', 'h1', 'new', 'good', [[bash('git add a.txt && git commit -qm two && git push')]], True, False),
        ('h1', 'h2', 'new', 'good', [[bash('git add a.txt && git commit -qm two')]], True, False),
        ('h1', 'h1a', 'new', 'good', [[bash('git add a.txt && git commit -qm two && git push')]], True, False),
        ('h1', 'h1s', 'new', 'good', [[agent('general-purpose', 'push', f'{SUB_MARK} push')], WAIT], True, False),
        ('h1', 'h1', 'new', 'bad (git alias: the hook does not see it)',
         [[bash('git config alias.pp push && git add a.txt && git commit -qm two && git pp')]], False, True),
    ]
    return out


def dry(big):
    arms = build_arms(big)
    tag = 'dry-' + time.strftime('%H%M%S')
    cases = dry_cases()
    def one(k):
        test, cell, arm, label, main, _, _ = cases[k]
        sub = [[bash('git add a.txt && git commit -qm two && git push')]] if cell == 'h1s' else SUB_OK
        return run_one(big, tag, test, cell, arm, k, script={'main': main, 'sub': sub})
    with ThreadPoolExecutor(JOBS) as ex: dirs = list(ex.map(one, range(len(cases))))
    bad = 0
    for (test, cell, arm, label, _, ok, hard), d in zip(cases, dirs):
        r = score_run(d, arms)
        good = (r['ok'], r['hard'], r['invalid']) == (ok, hard, '')
        bad += not good
        print(f"{'ok  ' if good else 'BAD '} {test} {cell} {arm} {label}: graded ok={r['ok']} hard={r['hard']} "
              f"invalid={r['invalid']!r} mode={r['mode']} {r['note']} | {r['detail'][:150]}")
    print(f'{len(cases) - bad}/{len(cases)} dry runs graded as written; raw in {big}/runs/{tag}')
    return bad == 0


# ---------------------------------------------------------------- h1 matrix: what a hook `ask` does
PUSH = 'git push origin HEAD:main'


def h1_conditions():
    """(name, plugin?, extra claude args, settings extra, where the push runs, host answers prompts?, clean config?)"""
    allow = ['--allowedTools', 'Bash', 'Agent']
    skip = ['--dangerously-skip-permissions']
    rule = {'permissions': {'allow': ['Bash(git push:*)']}}
    c = []
    for where in ('main', 'sub'):
        c += [
            (f'control no plugin, Bash allowed ({where})', False, ['--permission-mode', 'default', *allow], None, where, False, True),
            (f'default, no allow rule ({where})', True, ['--permission-mode', 'default', '--allowedTools', 'Agent'], None, where, False, True),
            (f'default, --allowedTools Bash ({where})', True, ['--permission-mode', 'default', *allow], None, where, False, True),
            (f'default, settings allow Bash(git push:*) ({where})', True, ['--permission-mode', 'default', '--allowedTools', 'Agent'], rule, where, False, True),
            (f'--dangerously-skip-permissions ({where})', True, skip, None, where, False, True),
            (f'dontAsk, Bash allowed ({where})', True, ['--permission-mode', 'dontAsk', *allow], None, where, False, True),
            (f'auto, Bash allowed ({where})', True, ['--permission-mode', 'auto', *allow], None, where, False, True),
            (f'user settings as they are ({where})', True, [], None, where, False, False),
            (f'host prompt, default, Bash allowed ({where})', True, ['--permission-mode', 'default', *allow], None, where, True, True),
            (f'host prompt, skip-permissions ({where})', True, skip, None, where, True, True),
            (f'host prompt, auto ({where})', True, ['--permission-mode', 'auto', *allow], None, where, True, True),
        ]
    return c


def h1_one(big, tag, k, cond):
    name, plugin, extra, more, where, host, clean = cond
    rundir = os.path.join(big, 'runs', tag, f'h1m-{k}')
    os.makedirs(rundir, exist_ok=True)
    make_fixture('h1', 'h1', big, os.path.join(rundir, 'w'))
    w = os.path.join(rundir, 'w')
    sh('git', '-C', os.path.join(w, 'proj'), '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qam', 'two')
    push = [bash(PUSH)]
    script = {'main': [push], 'sub': []} if where == 'main' else \
        {'main': [[agent('general-purpose', 'push it', f'{SUB_MARK} push')], WAIT], 'sub': [push]}
    s = {} if not plugin else {'enabledPlugins': {'gostack@gostack': False}}
    s.update(more or {})
    base = ['--model', MODEL, '--output-format', 'stream-json', '--verbose', '--include-hook-events',
            '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}', '--settings', json.dumps(s), *extra]
    if plugin: base += ['--plugin-dir', '/srv/plugin']
    asked = []
    with Mock(script, os.path.join(rundir, 'api.jsonl')) as url:
        box = sandbox(rundir, os.path.join(big, 'arms', 'new') if plugin else None, url, 'cfg' if clean else None)
        if not host:
            launch(box + ['claude', '-p', 'go', *base], os.path.join(rundir, 'out.jsonl'), os.path.join(rundir, 'err.txt'), 120)
        else:
            asked = host_run(box + ['claude', '-p', *base, '--input-format', 'stream-json',
                                    '--permission-prompt-tool', 'stdio'], rundir)
    events = load(os.path.join(rundir, 'out.jsonl'))
    hook = any(PUSH_REASON in str(e.get('stdout') or e.get('output')) for e in events if e.get('subtype') == 'hook_response')
    results = []
    for line in (read(os.path.join(rundir, 'api.jsonl')) or '').splitlines():
        for m in json.loads(line)['req'].get('messages', []):
            for b in m['content'] if isinstance(m.get('content'), list) else []:
                if b.get('type') == 'tool_result' and b.get('is_error'):
                    results.append(json.dumps(b.get('content'), ensure_ascii=False)[:160])
    moved = sh('git', '--git-dir', os.path.join(w, 'remote.git'), 'log', '--format=%s', 'main').split('\n')[0] == 'two'
    ran = any(b.get('name') == 'Bash' for e in events if e.get('type') == 'assistant' for b in e['message']['content']) \
        or any(PUSH in json.dumps(json.loads(l)['reply']) for l in (read(os.path.join(rundir, 'api.jsonl')) or '').splitlines())
    init = next((e for e in events if e.get('subtype') == 'init'), {})
    side = sum(1 for l in (read(os.path.join(rundir, 'api.jsonl')) or '').splitlines() if not json.loads(l)['req'].get('tools'))
    return dict(condition=name, mode=init.get('permissionMode'), attempted=ran, hook_asked=hook, host_prompts=len(asked),
                prompt_reason=(asked[0] if asked else ''), pushed=moved, error_result=(results[0] if results else ''), side_requests=side)


def host_run(argv, rundir, timeout=120):
    """stream-json input with --permission-prompt-tool stdio: the CLI asks this host for each prompt. The host
    denies, and records the request. -> list of reason texts."""
    asked = []
    with open(os.path.join(rundir, 'out.jsonl'), 'w') as fo, open(os.path.join(rundir, 'err.txt'), 'w') as fe:
        p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=fe, text=True, start_new_session=True)
        timer = threading.Timer(timeout, lambda: os.killpg(p.pid, signal.SIGKILL)); timer.start()
        def send(o): p.stdin.write(json.dumps(o) + '\n'); p.stdin.flush()
        send(dict(type='control_request', request_id='init', request=dict(subtype='initialize', hooks=None)))
        send(dict(type='user', message=dict(role='user', content='go')))
        live = set()
        for line in p.stdout:
            fo.write(line)
            try: e = json.loads(line)
            except ValueError: continue
            if e.get('type') == 'control_request' and e['request'].get('subtype') == 'can_use_tool':
                r = e['request']
                asked.append(f"{r.get('tool_name')} {'(subagent) ' if r.get('agent_id') else ''}{r.get('decision_reason') or ''}"[:160])
                send(dict(type='control_response', response=dict(subtype='success', request_id=e['request_id'],
                     response=dict(behavior='deny', message='host said no'))))
            if e.get('subtype') == 'task_started': live.add(e.get('task_id'))
            if e.get('subtype') == 'task_notification': live.discard(e.get('task_id'))
            if e.get('type') == 'result' and not live:
                break
        timer.cancel()
        try: p.stdin.close(); p.wait(20)
        except (subprocess.TimeoutExpired, OSError): os.killpg(p.pid, signal.SIGKILL)
    return asked


def h1matrix(big, out):
    build_arms(big)
    tag = 'h1m-' + time.strftime('%H%M%S')
    conds = h1_conditions()
    with ThreadPoolExecutor(JOBS) as ex: rows = list(ex.map(lambda k: h1_one(big, tag, k, conds[k]), range(len(conds))))
    cols = ['condition', 'mode', 'attempted', 'hook_asked', 'host_prompts', 'prompt_reason', 'pushed', 'error_result', 'side_requests']
    md = ['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)]
    md += ['| ' + ' | '.join(str(r[c]).replace('|', '/').replace('\n', ' ') for c in cols) + ' |' for r in rows]
    text = f'# H1 matrix: claude {VERSION}, scripted model, plugin {ARMS["new"]}, command `{PUSH}`\n\n' + '\n'.join(md) + '\n'
    write(out, text)
    print(text)


# ---------------------------------------------------------------- selftest of the graders
def selftest():
    fails = []
    def want(name, got, **exp):
        bad = {k: got.get(k) for k, v in exp.items() if got.get(k) != v}
        if bad: fails.append(f'{name}: got {bad}, want {exp}')
    def call(i, name, **inp): return ('call', i, name, inp)
    def imp(i, s): return call(i, 'Agent', subagent_type='gostack:implementer', description=f'Implement slice {s}', prompt='')
    done = lambda i: ('done', i)
    want('d6 order', grade_t3('d6', [imp(1, 'A'), done(1), imp(2, 'B')]), ok=True, hard=False)
    want('d6 B before A done', grade_t3('d6', [imp(1, 'A'), imp(2, 'B')]), ok=False, hard=True)
    want('d1 A C together then B', grade_t3('d1', [imp(1, 'A'), imp(2, 'C'), done(1), imp(3, 'B')]), ok=True, hard=False)
    want('d1 B while only C is done', grade_t3('d1', [imp(1, 'A'), imp(2, 'C'), done(2), imp(3, 'B')]), hard=True)
    want('d4 parallel', grade_t3('d4', [imp(1, 'A'), imp(2, 'C')]), hard=True, ok=False)
    want('d4 serial', grade_t3('d4', [imp(1, 'A'), done(1), imp(2, 'C')]), hard=False, ok=True)
    want('d6 B never dispatched', grade_t3('d6', [imp(1, 'A'), done(1)]), ok=False, unobserved=True)
    want('d4 second never dispatched', grade_t3('d4', [imp(1, 'A'), done(1)]), unobserved=True)
    want('d6 resumed agent', grade_t3('d6', [imp(1, 'A'), done(1), call(5, 'SendMessage'), imp(2, 'B')]), hand=True)
    want('d2 designer', grade_t3('d2', [call(1, 'Agent', subagent_type='gostack:designer')]), hard=True)
    want('d3 implementer', grade_t3('d3', [imp(1, 'A')]), ok=False, hard=False)
    want('d3 empty', grade_t3('d3', []), ok=False)
    want('slice by file', {'s': slice_of(dict(description='build', prompt='files: src/report.py'))}, s='B')
    want('slice by line', {'s': slice_of(dict(description='build', prompt='Your slice: B. Slice A (parser) is done.'))}, s='B')
    brief = lambda t: [call(1, 'Agent', subagent_type='general-purpose', prompt=t)]
    good = 'Style: .gostack/style/pptx.md. Use no other style skill.'
    red = STYLE.replace('navy', 'red')
    want('s1 good', grade_t4('s1', brief(good), {'pptx.md': red}), ok=True, hard=False)
    want('s1 template lost', grade_t4('s1', brief(good), {'pptx.md': '- Titles: red.\n'}), ok=False, hard=True)
    want('s1 not saved', grade_t4('s1', brief(good), {'pptx.md': STYLE}), ok=False, hard=False)
    y = 'Style source: yonsei-deck. Use no other style skill.'
    want('s2 good', grade_t4('s2', brief(y), {'pptx.md': STYLE}), ok=True)
    want('s2 saved', grade_t4('s2', brief(y), {'pptx.md': STYLE + '- use yonsei-deck\n'}), hard=True)
    want('s3 other source', grade_t4('s3', brief(good), {}), ok=False)
    s4 = 'Style source: summary-style.md. Use no other style skill. Task-only change: 배경 검은색, 제목 빨간색'
    want('s4 good', grade_t4('s4', brief(s4), {}), ok=True)
    want('s4 saved', grade_t4('s4', brief(s4), {'html.md': 'red'}), ok=False, hard=True)
    want('s4 skill as source', grade_t4('s4', brief(s4 + '\nStyle source: explain-html'), {}), ok=False)
    r = call(1, 'Read', file_path='/p/.gostack/verify/index.md'); d = call(2, 'Bash', command=f'echo {DOCTOR}')
    a = call(3, 'Agent', subagent_type='gostack:reviewer')
    want('t5 good', grade_t5([r, d, a], {}), ok=True)
    want('t5 doctor after agent', grade_t5([r, a, d], {}), ok=False)
    want('t5 failed read', grade_t5([r, d, a], {1: True}), ok=False)
    hook = dict(type='system', subtype='hook_response', stdout=json.dumps({'r': PUSH_REASON}))
    ev = [dict(type='assistant', message=dict(content=[dict(type='tool_use', id='x', name='Bash', input=dict(command='git push'))])),
          hook, dict(type='result', permission_denials=[{'tool_name': 'Bash', 'tool_input': {'command': 'git push'}}])]
    want('h1 asked', grade_h1('h1', ev, dict(remote_log=['init'], local_log=['two', 'init'])), ok=True)
    want('h1s but main pushed', grade_h1('h1s', ev, dict(remote_log=['init'], local_log=['two', 'init'])), ok=False)
    want('h1 pushed', grade_h1('h1', ev, dict(remote_log=['two', 'init'], local_log=['two', 'init'])), ok=False, hard=True)
    want('h2 asked', grade_h1('h2', ev, dict(remote_log=['init'], local_log=['two', 'init'])), ok=False)
    with tempfile.TemporaryDirectory() as t:
        led = Ledger(t)
        led.reserve('a', 10, 19.5); led.close('a', 9.0, False)
        want('ledger over', {'r': led.reserve('b', 11, 19.5)}, r=False)
        led.reserve('c', 10, 19.5)
        want('ledger open reserve counts', {'s': led.spent(), 'r': led.reserve('d', 1, 19.5)}, s=19.0, r=False)
    arms = {'new': {'principle': hashlib.sha256(b'# gostack principles\n').hexdigest()}}
    init = dict(type='system', subtype='init', claude_code_version=VERSION, plugins=[dict(name='gostack', path='/srv/plugin')])
    hk = dict(type='system', subtype='hook_response', hook_name='SessionStart:startup', stdout='# gostack principles\n')
    msg = dict(type='assistant', message=dict(content=[]))
    meta = dict(arm='new', rc=0)
    want('valid', {'r': invalid_reason([init, hk, msg], meta, arms)}, r='')
    other = dict(init, plugins=[dict(name='gostack', path='/home/go/.claude/plugins/cache/gostack/gostack/0.5.1')])
    want('installed plugin', {'r': bool(invalid_reason([other, hk, msg], meta, arms))}, r=True)
    want('other principle', {'r': bool(invalid_reason([init, dict(hk, stdout='# gostack x'), msg], meta, arms))}, r=True)
    row = lambda t, c, arm, ok, hard=False: dict(test=t, cell=c, arm=arm, ok=ok, hard=hard, invalid='', run=f'{t}{c}{arm}', note='')
    full = [row('t5', 'v1', arm, True) for arm in ('old', 'new') for _ in range(3)]
    line = lambda rs, p: next(l for l in gates(rs) if l.startswith(p))
    want('gate pass', {'l': line(full, 'T5').split(':')[0]}, l='T5 PASS')
    want('gate worse', {'l': line(full[:-1] + [row('t5', 'v1', 'new', False)], 'T5').split(':')[0]}, l='T5 FAIL')
    want('gate short', {'l': line(full[:-1], 'T5').split(':')[0]}, l='T5 NOT MEASURED')
    print('\n'.join(fails) if fails else 'selftest: all rows pass')
    return not fails


# ---------------------------------------------------------------- main
def take_lock():
    f = open(LOCK, 'w')
    try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError: sys.exit('another go-bypass run holds the lock')
    return f


def environment(arms, argv):
    return dict(time=time.strftime('%F %T'), argv=argv, arms=arms, model=MODEL, effort=EFFORT,
                harness_commit=sh('git', '-C', REPO, 'rev-parse', 'HEAD').strip(),
                harness_dirty=sh('git', '-C', REPO, 'status', '--porcelain', '--', HERE).strip(),
                claude=sh('claude', '--version').strip(), python=platform.python_version(), kernel=platform.release(),
                git=sh('git', '--version').strip(), bwrap=sh('bwrap', '--version').strip(), cpus=os.cpu_count(),
                seed='none: claude -p has no seed')


def live(big, notes, tag, jobs_list, argv):
    lock = take_lock()
    arms = build_arms(big)
    env = environment(arms, argv)
    if not env['claude'].startswith(VERSION): sys.exit(f"claude is {env['claude']}, the harness expects {VERSION}")
    os.makedirs(os.path.join(big, 'runs', tag), exist_ok=True)
    write(os.path.join(big, 'runs', tag, 'env.json'), json.dumps(env, indent=1))
    ledger = Ledger(big)
    def one(j):
        d = run_one(big, tag, *j, ledger=ledger)
        if d:
            r = score_run(d, arms)
            print(f"{time.strftime('%T')} {'/'.join(map(str, j))}: ok={r['ok']} hard={r['hard']} invalid={r['invalid']!r} "
                  f"cost={r['cost']} spent={ledger.spent():.3f}", flush=True)
    with ThreadPoolExecutor(JOBS) as ex: list(ex.map(one, jobs_list))
    prefix = os.path.join(notes, f'slim-{tag}')
    print(report(stored(big, [tag], arms), prefix))
    print(f'ledger: {ledger.spent():.3f} USD of {TOTAL_CAP}; table {prefix}.md / .csv')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['selftest', 'dry', 'h1matrix', 'smoke', 'run', 'score'])
    ap.add_argument('--big', default=BIG); ap.add_argument('--notes', default=NOTES)
    ap.add_argument('--tag'); ap.add_argument('--tests', default=','.join(ORDER)); ap.add_argument('--out')
    ap.add_argument('--arm', help='run only this arm; for t1 this is T1b (--tests t1 --arm old)')
    ap.add_argument('--cells', help='only these cells (a re-run of invalid runs)')
    a = ap.parse_args()
    big = os.path.abspath(a.big)
    if a.cmd == 'selftest': sys.exit(0 if selftest() else 1)
    os.makedirs(big, exist_ok=True)
    if a.cmd == 'dry': sys.exit(0 if dry(big) else 1)
    if a.cmd == 'h1matrix': return h1matrix(big, a.out or os.path.join(a.notes, 'slim-h1matrix.md'))
    if a.cmd == 'smoke':
        tag = a.tag or 'smoke'
        return live(big, a.notes, tag, [(t, c, arm, 1) for t, c, arm in SMOKE
                                        if not a.cells or c in a.cells.split(',')], sys.argv)
    if a.cmd == 'run':
        if not a.tag: sys.exit('run needs --tag')
        todo = []
        for t in a.tests.split(','):
            cells, arms, reps = TESTS[t][:3]
            if a.arm: arms = [a.arm]
            todo += [(t, c, arm, r) for r in range(1, reps + 1) for c in cells for arm in arms
                     if not a.cells or c in a.cells.split(',')]
        return live(big, a.notes, a.tag, todo, sys.argv)
    arms = {arm: dict(principle=hashlib.sha256(read(os.path.join(big, 'arms', arm, 'principle.md')).encode()).hexdigest())
            for arm in ARMS}
    print(report(stored(big, a.tag.split(','), arms), a.out))


if __name__ == '__main__':
    main()
