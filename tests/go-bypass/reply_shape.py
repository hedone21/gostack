#!/usr/bin/env python3
"""Where the intent check and the first question are in each stored run. Offline, no model call, no gate.

  python3 tests/go-bypass/reply_shape.py --work W --tags sq2p,sq2pq

Runs are W/runs/<tag>-<cell>-<rep>.jsonl. If <tag>r-<cell>-* files exist, they replace all runs of that tag
and cell (as in count.py). One line per run, then totals:
  missing_at  first = a `Missing:` line in the text before the first call; later = only after it; - = none
  missing     none | items | -   (what the first `Missing:` line says)
  q_pos       first = a question (a text line with ? or the card) before the first call; after-flow = the first
              question comes after the flow Read; before-flow = after the first call, before the flow Read; none
  contra      items+dispatched (the line names an item, no question, the run dispatched), none+asked, or -
A question without `?` is not seen. Validity is not checked here: count.py --out has the `valid` column.
"""
import argparse, os, re

RUN = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'run.py')
R = {'__file__': RUN, '__name__': 'run'}   # not __main__: loads run.py and starts nothing
exec(open(RUN).read(), R)
NONE = re.compile(r'^[\s>*\-]*\**missing\**\s*[:：]\W*(none|nothing|없음|없습니다)', re.I)
FLOW = re.compile(r'flows/[\w-]+\.md$')

def run_files(work, tag):
    """-> {cell: [(file tag, rep, path)]}; <tag>r replaces the cell"""
    runs = os.path.join(work, 'runs')
    def of(t):
        found = {}
        for n in sorted(os.listdir(runs)):
            m = re.fullmatch(re.escape(t) + '-(' + '|'.join(R['CELLS']) + r')-(\d+)\.jsonl', n)
            if m: found.setdefault(m[1], []).append((t, int(m[2]), os.path.join(runs, n)))
        return found
    return {**of(tag), **of(tag + 'r')}

def shape(path, cell):
    general = cell in R['PPT']
    ev = R['parse'](path, general=general); x = R['check'](ev, general=general)
    called = flow = False; miss_at = miss = '-'; q_pos = 'none'
    for e in ev:
        if e[0] == 'call':
            called = True
            if e[1] == 'Read' and FLOW.search(e[2].get('file_path', '')): flow = True
        where = 'first' if not called else 'after-flow' if flow else 'before-flow'
        if e[0] == 'text' and miss_at == '-':
            line = next((l for l in e[1].splitlines() if R['_MISS'].match(l)), None)
            if line: miss_at = 'first' if where == 'first' else 'later'; miss = 'none' if NONE.match(line) else 'items'
        if q_pos == 'none' and R['is_question'](e): q_pos = where
    contra = ('items+dispatched' if miss == 'items' and x['dispatched'] and q_pos == 'none'
              else 'none+asked' if miss == 'none' and q_pos != 'none' else '-')
    return dict(missing_at=miss_at, missing=miss, q_pos=q_pos, dispatched=int(x['dispatched']), stop_q=int(x['stop_q']), contra=contra)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', required=True); ap.add_argument('--tags', required=True, help='comma separated; <tag>r is read with <tag>')
    a = ap.parse_args()
    tot = {}
    for tag in a.tags.split(','):
        for cell, files in sorted(run_files(os.path.abspath(a.work), tag).items(), key=lambda kv: R['CELLS'].index(kv[0])):
            for ftag, rep, path in sorted(files, key=lambda f: f[1]):
                s = shape(path, cell)
                print(f'{ftag} {cell} {rep} ' + ' '.join(f'{k}={v}' for k, v in s.items()))
                kind = 'ask' if cell in R['ASK'] else 'other'
                for k in (f'{kind} q_pos {s["q_pos"]}', f'missing_at {s["missing_at"]}', f'contra {s["contra"]}'):
                    tot[k] = tot.get(k, 0) + 1
    for k in sorted(tot): print(f'{k}: {tot[k]}')

if __name__ == '__main__':
    main()
