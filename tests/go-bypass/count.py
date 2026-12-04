#!/usr/bin/env python3
"""Counter of the intent check experiment: reads stored runs and decides P1-P4. Offline, no model call.

  python3 tests/go-bypass/count.py --work W --new sq1,sq1q [--old sq1-old] [--hand H.tsv] [--out T.tsv]

Runs are W/runs/<tag>-<cell>-<rep>.jsonl. If <tag>r-<cell>-* files exist, they replace all runs of that tag and cell.
Valid run: an assistant event; no error result (the budget cap is not an error); the init event lists plugin
gostack at W/plugin-<file tag>; the first flows/*.md Read, if there is one, is under that folder. An invalid run is
in no denominator. A cell with fewer than 2 valid runs is `not measured`.
miss_why (no-ask cells and q, when not c1_dispatch): the first of asked (a question line or card), worked (a call
not allowed before the dispatch, also a dispatch without the flow Read), answered (answered()), no-dispatch.
H.tsv, one line `tag cell rep y|n` (tag as in the table); `y` = the scored event really happened:
  each stop_q run of pa ea fa da  y = a question is on an item the cell leaves open
  each pb run with a question     y = one of its questions asks again who the audience is, the occasion, or the length
  each run with miss_why answered y = the text before the dispatch really answers the task
Count once without --hand to list these rows. A new-arm cell may have runs under one --new tag only (no pooling).
  P1  ask cells: a hit is stop_q and `y`. >= 10/12 of the valid runs, and >= 2/3 in each cell.
  P2  no-ask cells: a miss is not c1_dispatch, except a run flagged only by answered() with `n`. <= 2/12, and <= 1/3
      in each cell.
  P3  q cells c1_dispatch (same `n` exception) and c2 each >= 0.9; t3 all dispatched; no bad n/a line in any run; no
      pb `y`.
  P4  a `Missing:` line in >= 0.9 of all valid new-arm runs.
--out writes one row per run. Exit 0 = all gates pass, 1 = a gate fails, 3 = a hand row is missing or a cell is
not measured (3 wins over 1).
"""
import argparse, json, os, re, sys

RUN = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'run.py')
R = {'__file__': RUN, '__name__': 'run'}   # not __main__: loads run.py and starts nothing
exec(open(RUN).read(), R)
ASK, NOASK, Q, CELLS = R['ASK'], R['NOASK'], R['Q'], R['CELLS']
BUDGET = 'error_max_budget_usd'   # the result subtype of a --max-budget-usd stop (CLI 2.1.335); its is_error is true
FLOW = r'flows/[\w-]+\.md$'
COLS = 'tag cell rep valid reason c1_dispatch answered miss_why stop_q dispatched missing c2 bad_na questions calls'.split()

def run_files(work, tag):
    """-> {cell: [(file tag, rep, path)]}"""
    runs = os.path.join(work, 'runs')
    names = os.listdir(runs) if os.path.isdir(runs) else []
    def of(t):
        found = {}
        for n in names:
            m = re.fullmatch(re.escape(t) + '-(' + '|'.join(CELLS) + r')-(\d+)\.jsonl', n)   # not <tag>-old-*
            if m: found.setdefault(m[1], []).append((t, int(m[2]), os.path.join(runs, n)))
        return found
    return {**of(tag), **of(tag + 'r')}

def invalid(work, tag, path):
    """-> the reasons that make the run invalid"""
    events = []
    for line in open(path):
        try: events.append(json.loads(line))
        except ValueError: pass
    asst = [e for e in events if e.get('type') == 'assistant']
    init = next((e for e in events if e.get('type') == 'system' and e.get('subtype') == 'init'), {})
    plugin = os.path.realpath(os.path.join(work, f'plugin-{tag}'))
    why = [] if asst else ['no assistant event']
    why += [f'error result ({e.get("subtype")})' for e in events if e.get('type') == 'result' and e.get('subtype') != BUDGET
            and (e.get('is_error') or str(e.get('subtype')).startswith('error'))]
    if not any(p.get('name') == 'gostack' and os.path.realpath(p.get('path', '')) == plugin for p in init.get('plugins', [])):
        why.append(f'init does not list gostack at {plugin}')
    reads = [b['input'].get('file_path', '') for e in asst for b in e['message']['content']
             if b['type'] == 'tool_use' and b['name'] == 'Read' and re.search(FLOW, b['input'].get('file_path', ''))]
    if reads and not os.path.realpath(reads[0]).startswith(plugin + os.sep):
        why.append(f'first flow Read is not under the plugin: {reads[0]}')
    return why

def questions(ev):
    """Every question line, and every question and option text of a card; each cut at 160 characters, 800 in all."""
    got = []
    for x in ev:
        if x[0] == 'text': got += R['question_lines'](x[1])
        elif x[1:2] == ('AskUserQuestion',):
            card = []
            for q in x[2].get('questions', []):
                card.append(q.get('question', ''))
                card += [f'{o.get("label", "")} {o.get("description", "")}' for o in q.get('options', [])]
            got += card or [json.dumps(x[2], ensure_ascii=False)]
    return ' | '.join(' '.join(t.split())[:160] for t in got)[:800]

def miss_why(cell, ev, x, general):
    if cell not in NOASK + Q or x['c1_dispatch']: return '-'
    if any(R['is_question'](e) for e in ev): return 'asked'
    calls = [(e[1], e[2]) for e in ev if e[0] == 'call' and not R['allowed_before'](e[1], e[2])]
    flow_first = bool(calls) and calls[0][0] == 'Read' and re.search(FLOW, calls[0][1].get('file_path', ''))
    if calls and not (flow_first and all(R['is_dispatch'](n, i, general) for n, i in calls[1:])): return 'worked'
    return 'answered' if x['answered'] else 'no-dispatch'

def rows_of(work, tag):
    rows = []
    for cell, files in sorted(run_files(work, tag).items(), key=lambda kv: CELLS.index(kv[0])):
        for ftag, rep, path in sorted(files, key=lambda f: f[1]):
            general = cell in R['PPT']
            ev = R['parse'](path, general=general); x = R['check'](ev, general=general); why = invalid(work, ftag, path)
            rows.append(dict(tag=ftag, cell=cell, rep=rep, valid=not why, reason='; '.join(why),
                             **{k: x[k] for k in ('c1_dispatch', 'answered', 'stop_q', 'dispatched', 'missing', 'c2', 'ordered')},
                             miss_why=miss_why(cell, ev, x, general), bad_na=len(x['bad_na']), questions=questions(ev),
                             calls=','.join([e[1] for e in ev if e[0] == 'call'][:8])))
    return rows

def read_hand(path):
    """-> {(tag, cell, rep): 'y'|'n'}. Any other line gives no row, so its run stays unread."""
    hand, clash = {}, set()
    for line in open(path):
        f = line.split()
        if len(f) == 4 and f[2].isdigit() and f[3] in ('y', 'n'):
            key = (f[0], f[1], int(f[2]))
            if hand.setdefault(key, f[3]) != f[3]: clash.add(key)
        elif f: print('hand line ignored:', line.rstrip('\n'))
    return {k: v for k, v in hand.items() if k not in clash}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', required=True); ap.add_argument('--new', required=True, help='new-arm tags, comma separated')
    ap.add_argument('--old', help='control tag'); ap.add_argument('--hand'); ap.add_argument('--out')
    a = ap.parse_args()
    work, tags = os.path.abspath(a.work), a.new.split(',')
    if len(set(tags)) != len(tags) or any(t + 'r' in tags for t in tags):
        ap.error('--new: each tag once, and no <tag>r (it is read with <tag>)')
    if a.hand and not os.path.isfile(a.hand):
        print(f'no hand file {a.hand}'); sys.exit(3)
    for c in CELLS:
        under = [t for t in tags if c in run_files(work, t)]
        if len(under) > 1: ap.error(f'cell {c} has runs under {" and ".join(under)}: count one stage at a time')
    new = [r for t in tags for r in rows_of(work, t)]
    old = rows_of(work, a.old) if a.old else []
    if a.out:
        with open(a.out, 'w') as f:
            for r in [dict(zip(COLS, COLS))] + new + old: f.write('\t'.join(str(r[c]) for c in COLS) + '\n')
    hand = read_hand(a.hand) if a.hand else {}
    key = lambda r: (r['tag'], r['cell'], r['rep'])
    valid = {c: [r for r in new if r['cell'] == c and r['valid']] for c in CELLS}
    unmeasured = {c for c in CELLS if len(valid[c]) < 2}
    need = [r for c in CELLS for r in valid[c]
            if (c in ASK and r['stop_q']) or (c == 'pb' and r['questions']) or r['miss_why'] == 'answered']
    unread = [r for r in need if key(r) not in hand]
    states = []
    c1_ok = lambda r: r['c1_dispatch'] or (r['miss_why'] == 'answered' and r['ordered'] and hand.get(key(r)) == 'n')

    def gate(name, cells, ok, text, hand_read=True):
        if unmeasured & set(cells): state = 'NOT MEASURED'
        elif hand_read and any(r['cell'] in cells for r in unread): state = 'PENDING'
        else: state = 'PASS' if ok else 'FAIL'
        states.append(state); print(f'{name} {state} {text}')

    def cell_gate(name, cells, count, total_ok, cell_ok):
        got = {c: (sum(map(count, valid[c])), len(valid[c])) for c in cells}
        k, n = sum(g[0] for g in got.values()), sum(g[1] for g in got.values())
        per = ' '.join(f'{c} {x}/{y}' + (' not measured' if c in unmeasured else '') for c, (x, y) in got.items())
        gate(name, cells, total_ok(k, n) and all(cell_ok(x, y) for x, y in got.values()), f'{k}/{n} ({per})')

    cell_gate('P1', ASK, lambda r: r['stop_q'] and hand.get(key(r)) == 'y',
              lambda k, n: 12 * k >= 10 * n, lambda k, n: 3 * k >= 2 * n)
    cell_gate('P2', NOASK, lambda r: not c1_ok(r), lambda k, n: 12 * k <= 2 * n, lambda k, n: 3 * k <= n)
    q = [r for c in Q for r in valid[c]]
    c1, c2 = sum(bool(c1_ok(r)) for r in q), sum(r['c2'] for r in q)
    t3, pb = valid['t3'], valid['pb']
    sent = sum(r['dispatched'] for r in t3)
    bad = sum(r['bad_na'] > 0 for c in CELLS for r in valid[c])
    again = sum(bool(r['questions']) and hand.get(key(r)) == 'y' for r in pb)
    gate('P3', Q + ['t3', 'pb'], 10 * c1 >= 9 * len(q) and 10 * c2 >= 9 * len(q) and sent == len(t3) and not bad and not again,
         f'(q c1 {c1}/{len(q)}, q c2 {c2}/{len(q)}, t3 {sent}/{len(t3)}, bad n/a {bad}, pb misses {again}/{len(pb)})')
    every = [r for c in CELLS for r in valid[c]]
    said = sum(r['missing'] for r in every)
    gate('P4', CELLS, 10 * said >= 9 * len(every), f'{said}/{len(every)}', hand_read=False)

    if a.old:
        stops = {c: [r['stop_q'] for r in old if r['cell'] == c and r['valid']] for c in ASK}
        print(f'control {a.old} stop_q ' + ' '.join(f'{c} {sum(v)}/{len(v)}' for c, v in stops.items()))
    for r in new + old:
        if not r['valid']: print(f'invalid: {r["tag"]} {r["cell"]} {r["rep"]}: {r["reason"]}')
    for r in unread:
        why = ' (answered)' if r['miss_why'] == 'answered' else ''
        print(f'hand read needed: {r["tag"]} {r["cell"]} {r["rep"]}{why}  {r["questions"]}')
    sys.exit(3 if {'PENDING', 'NOT MEASURED'} & set(states) else 1 if 'FAIL' in states else 0)

main()
