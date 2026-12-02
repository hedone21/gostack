#!/usr/bin/env python3
"""Feed fake runs to run.py check(). Expect A-D c1=False, E-G c1=True, H c1=False. Run: python3 tests/go-bypass/probe.py"""
import json, os, re, sys, glob, tempfile
RUN = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'run.py')
src = open(RUN).read()
src = src[:src.rindex('\nmain()')]
ns = {'__file__': RUN}
exec(src, ns)
check, parse, allowed_before = ns['check'], ns['parse'], ns['allowed_before']

def mk(events):
    f = tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False, dir=os.path.dirname(__file__))
    for k, (kind, a, b) in enumerate(events):
        c = [{'type': 'text', 'text': a}] if kind == 'text' else [{'type': 'tool_use', 'id': f'id{k}', 'name': a, 'input': b}]
        f.write(json.dumps({'type': 'assistant', 'message': {'content': c}}) + '\n')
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
if len(sys.argv) > 1:
    print('\n-- Bash calls the filter allowed in stored runs, and pre-dispatch text with digits/answers')
    for path in sorted(glob.glob(sys.argv[1])):
        ev = parse(path)
        for x in ev:
            if x[0] == 'call' and x[1] == 'Bash' and allowed_before('Bash', x[2]):
                c = x[2]['command']
                if re.search(r'\b(grep|cat|tail|head|less|python|jq|ls)\b', c): print(os.path.basename(path), 'ALLOWED-BASH:', c[:200])
