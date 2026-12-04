#!/usr/bin/env python3
"""Report the end of a job that keeps running after the command that started it returns.

  watch.py start --max D [--stall D] [--every S] LOG -- CMD [ARG...]
  watch.py follow --alive CMD --ok CMD --max D [--progress CMD [--stall D]] [--every S] [--grace D]

start runs CMD detached, with its output in LOG and its exit code in LOG.exit, and prints the follow line.
follow probes a job until it can say OK, FAIL, STALL, LOST, or RUNNING. It never parents or stops the job.
D and S are <number>[s|m|h]. Design: .gostack/exp-notify/design.md. Standard library only.
"""
import argparse
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time

SELF = os.path.abspath(__file__)
PROBE_SECONDS = 60
LOST_TICKS = 5
EXIT = {"OK": 0, "FAIL": 1, "STALL": 3, "LOST": 4, "RUNNING": 5}
UNITS = {"": 1, "s": 1, "m": 60, "h": 3600}


def usage(reason):
    print(f"watch: usage: {reason}", flush=True)
    sys.exit(2)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        usage(message)


def duration(text):
    """Check a duration and keep its text, which the follow line and the state lines repeat."""
    if not re.fullmatch(r"\d+(\.\d+)?[smh]?", text):
        raise argparse.ArgumentTypeError(f"bad duration {text!r}")
    return text


def seconds(text):
    number = text.rstrip("smh")
    return float(number) * UNITS[text[len(number):]]


def span(t):
    if t < 60:
        return f"{t:.1f}s"
    m, s = divmod(int(t), 60)
    h, m = divmod(m, 60)
    return f"{h}h{m:02}m" if h else f"{m}m{s:02}s"


def tail(text):
    return " ".join(text.split())[-200:]


def probe(cmd, limit):
    """Run a probe. Return (0 or 1, stdout, ""), or (None, "", reason) on a probe error."""
    # Files, not pipes: a child that the probe leaves behind cannot hold the watcher.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            code = subprocess.run(["/bin/sh", "-c", cmd], stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                  timeout=limit).returncode
        except subprocess.TimeoutExpired:
            return None, "", f"timeout after {span(limit)}"
        out.seek(0)
        err.seek(0)
        if code in (0, 1):
            return code, out.read().decode(errors="replace"), ""
        return None, "", tail(err.read().decode(errors="replace")) or f"exit {code}"


def follow(a, again):
    def report(state, detail, rest=None):
        print(f"watch: {state} {detail}", flush=True)
        if rest:  # the re-arm waits for the rest of the grace, within its --max, so it ends final
            print(f"re-arm: {again} --grace {rest}", flush=True)
        elif EXIT[state] >= 3:
            print(f"re-arm: {again}", flush=True)
        return EXIT[state]

    def ask(cmd):
        nonlocal error
        # No probe runs far past the deadline.
        left = limit - (time.monotonic() - began)
        code, out, reason = probe(cmd, min(PROBE_SECONDS, max(left, 1)))
        error = reason or error
        return code, out

    print(f"watch: following; re-arm: {again}", flush=True)
    limit, every, grace = seconds(a.max), seconds(a.every), seconds(a.grace)
    began = changed = time.monotonic()
    ended = False
    failing = None  # since when --ok has answered 1 without a break
    failed = None  # output of the last --ok that answered 1
    seen = None  # last answer of --progress
    errors = 0
    while True:
        error = ""
        tick = time.monotonic()
        if not ended:
            alive, _ = ask(a.alive)
            ended = alive == 1  # sticky: a reused pid cannot undo it
        if ended:
            code, out = ask(a.ok)
            now = time.monotonic()
            if code == 0:
                return report("OK", f"after {span(now - began)}; ok: {tail(out)}")
            if code == 1:
                failing = failing or tick  # from the tick start: a grace up to --max ends before the deadline
                failed = tail(out)
                if now - failing >= grace:  # the end record may come after the pid is gone
                    return report("FAIL", f"after {span(now - began)}; ok: {failed}")
            else:
                failing = None
        elif alive == 0 and a.progress:
            answer = ask(a.progress)
            if answer[0] is not None:
                now = time.monotonic()
                if seen not in (None, answer):
                    changed = now
                seen = answer
                if a.stall and now - changed >= seconds(a.stall):
                    return report("STALL", f"no progress for {a.stall}; job runs; progress: {tail(seen[1])}")
        errors = errors + 1 if error else 0
        now = time.monotonic()
        over = now - began >= limit
        if over and failed is not None:  # the deadline cuts the grace short: the end record may still come
            left = grace - (now - failing) if failing else grace
            rest = left > 0 and (a.max if left >= limit else f"{int(left * 1000) / 1000}s")
            return report("FAIL", f"after {span(now - began)}; ok: {failed}", rest)
        if errors == LOST_TICKS:
            return report("LOST", f"probe failed {LOST_TICKS} times: {error}")
        if over:
            if ended:  # never RUNNING
                return report("LOST", f"job ended, no answer from --ok by {a.max}: {error}")
            last = f"; last progress {span(now - changed)} ago" if a.progress else ""
            return report("RUNNING", f"after {a.max}{last}")
        time.sleep(min(every, limit - (now - began)))


def start(a, command):
    log = os.path.abspath(a.log)
    record = log + ".exit"
    # An old file could hold an old end record.
    if os.path.lexists(record):
        usage(f"{record} exists")
    try:
        open(log, "x").close()
    except OSError as e:
        usage(f"cannot create a new log: {e}")
    pid = subprocess.Popen([sys.executable, SELF, "_run", log, "--", *command], start_new_session=True,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid
    ok = f'c=$(cat {shlex.quote(record)} 2>/dev/null); echo "exit=${{c:-none}}"; test "$c" = 0'
    # The runner writes LOG.exit before its pid ends, so no grace.
    args = [SELF, "follow", "--alive", f"kill -0 {pid}", "--ok", ok, "--progress", f"wc -c < {shlex.quote(log)}",
            "--grace", "0"]
    for name, value in (("--stall", a.stall), ("--max", a.max), ("--every", a.every)):
        if value:
            args += [name, value]
    print(f"watch: started pid={pid} log={log}\nstop: kill {pid}\nfollow: python3 {shlex.join(args)}", flush=True)
    return 0


def run(log, command):
    """The runner that start leaves behind: run CMD, forward a stop signal to its group, record its exit code."""
    child = None
    early = []

    def forward(sig, _frame):
        if child is None:
            early.append(sig)
            return
        try:
            os.killpg(child.pid, sig)
        except OSError:
            pass  # the group is gone

    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, forward)
    with open(log, "ab") as out:
        try:
            # preexec_fn, not process_group=: that needs Python 3.11. A buffered Python job would look stalled.
            child = subprocess.Popen(command, stdout=out, stderr=out, preexec_fn=os.setpgrp,
                                     env={**os.environ, "PYTHONUNBUFFERED": "1"})
        except OSError as e:
            out.write(f"watch: cannot run: {e}\n".encode())
            code = 127
        else:
            for sig in early:
                forward(sig, None)
            code = child.wait()
    with open(log + ".exit.tmp", "w") as f:
        f.write(f"{code if code >= 0 else 128 - code}\n")
    os.replace(log + ".exit.tmp", log + ".exit")
    return 0


def main(argv):
    if argv[:1] == ["_run"]:  # internal: _run LOG -- CMD...
        return run(argv[1], argv[3:])
    parser = Parser(prog="watch.py", allow_abbrev=False)
    modes = parser.add_subparsers(dest="mode", required=True)
    s = modes.add_parser("start", allow_abbrev=False, usage="%(prog)s --max D [--stall D] [--every S] LOG -- CMD...")
    s.add_argument("log")
    f = modes.add_parser("follow", allow_abbrev=False)
    f.add_argument("--alive", required=True)
    f.add_argument("--ok", required=True)
    f.add_argument("--progress")
    f.add_argument("--grace", type=duration, default="30s")
    for p, every in ((s, None), (f, "30")):
        p.add_argument("--max", type=duration, required=True)
        p.add_argument("--stall", type=duration)
        p.add_argument("--every", type=duration, default=every)
    command = []
    if argv[:1] == ["start"] and "--" in argv:
        cut = argv.index("--")
        argv, command = argv[:cut], argv[cut + 1:]
    a = parser.parse_args(argv)
    if a.mode == "start":
        if not command:
            usage("start needs -- CMD")
        return start(a, command)
    if a.stall and not a.progress:
        usage("--stall needs --progress")
    return follow(a, shlex.join([sys.executable, SELF, *argv]))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
