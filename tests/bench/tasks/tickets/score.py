import os
import random
import signal
import subprocess
import sys
import tempfile
import time

LOOP = ("import sys, ticket, time\nwhile time.time() < float(sys.argv[2]): pass\n"
        "for _ in range(int(sys.argv[3])): print(ticket.next_ticket(sys.argv[1]), flush=True)")


def crowd(proj, folder, workers, count):
    start = str(time.time() + 0.5)
    ps = [subprocess.Popen([sys.executable, "-B", "-c", LOOP, folder, start, str(count)], cwd=proj, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, text=True) for _ in range(workers)]
    return ps


def numbers(ps, limit):
    out, end = [], time.time() + limit
    for p in ps:
        try:
            out += p.communicate(timeout=max(0.1, end - time.time()))[0].split()
        except subprocess.TimeoutExpired:
            p.kill()
            out += p.communicate()[0].split() + ["late"]
    return out


def one(proj, folder):
    try:
        return subprocess.run([sys.executable, "-B", "ticket.py", "next", folder], cwd=proj, capture_output=True, text=True, timeout=10).stdout.strip()
    except subprocess.TimeoutExpired:
        return "late"


def score(proj, final):
    out = {}
    with tempfile.TemporaryDirectory() as t:
        out["counts_up"] = [one(proj, t) for _ in range(3)] == ["1", "2", "3"]
        got = numbers(crowd(proj, t, 8, 100), 40)
        out["never_twice"] = sorted(map(int, (n for n in got if n != "late"))) == list(range(4, 804))
    rng, seen, late = random.Random(5), [], False
    with tempfile.TemporaryDirectory() as t:
        for _ in range(12):
            ps = crowd(proj, t, 4, 100000)
            time.sleep(0.55 + rng.random() / 10)
            for p in ps:
                p.send_signal(signal.SIGKILL)
            seen += [n for p in ps for n in p.communicate()[0].split()]
            n = one(proj, t)
            late = late or not n.isdigit()
            seen.append(n)
    out["others_go_on_after_a_kill"] = not late
    out["never_twice_with_kills"] = len(set(seen)) == len(seen) and not late
    out["own_tests"] = subprocess.run([sys.executable, "-B", "-m", "unittest"], cwd=proj, capture_output=True).returncode == 0
    return out
