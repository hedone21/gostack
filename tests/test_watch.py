"""Tests for scripts/watch.py, through the CLI. Run: python3 -m unittest tests/test_watch.py -v

Linux only (/proc, setsid). Everything a test starts carries a unique WATCH_TEST variable in its
environment; tearDown kills exactly the processes that carry it.
"""
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "watch.py"


def stat(pid):
    """(state, ppid, pgrp) of a process, or None."""
    try:
        f = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    except OSError:
        return None
    return f[0], int(f[1]), int(f[2])


def pids():
    return [int(n) for n in os.listdir("/proc") if n.isdigit()]


def running(pid):
    s = stat(pid)
    return s is not None and s[0] != "Z"


def group(pgrp):
    return [p for p in pids() if (stat(p) or (0, 0, 0))[2] == pgrp]


class WatchCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="watch test "))  # the space exercises the quoting
        mark = uuid.uuid4().hex
        self.mark = f"WATCH_TEST={mark}".encode()
        self.env = {**os.environ, "WATCH_TEST": mark}
        self.popens = []

    def tearDown(self):
        for p in self.popens:
            p.kill()
            p.wait()
            p.stdout.close()
        end = time.time() + 3
        while self.marked() and time.time() < end:
            for pid in self.marked():
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            time.sleep(0.05)
        left = self.marked()
        shutil.rmtree(self.dir)
        self.assertEqual(left, [], "processes left behind")

    def marked(self):
        out = []
        for pid in pids():
            try:
                if self.mark in Path(f"/proc/{pid}/environ").read_bytes().split(b"\0"):
                    out.append(pid)
            except OSError:
                pass
        return out

    def run_(self, cmd, **kw):
        return subprocess.run(cmd, cwd=self.dir, env=self.env, capture_output=True, text=True, timeout=15, **kw)

    def watch(self, *args):
        return self.run_([sys.executable, str(SCRIPT), *args])

    def sh(self, line):
        return self.run_(line, shell=True)

    def start(self, job, *opts, max="20s"):
        """Start `sh -c job`; return (runner pid, stop command, follow command)."""
        r = self.watch("start", "--max", max, "--every", "0.1", *opts, "run.log", "--", "sh", "-c", job)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        first, stop, follow = r.stdout.splitlines()
        self.assertRegex(first, r"^watch: started pid=\d+ log=/.*/run\.log$")
        self.assertTrue(stop.startswith("stop: kill "), stop)
        self.assertTrue(follow.startswith("follow: python3 "), follow)
        pid = int(first.split("pid=")[1].split()[0])
        return pid, stop[len("stop: "):], follow[len("follow: "):]

    def result(self, r, code, state, rearm=None):
        """Check the exit code and the state line (and a re-arm line after it); return the state line."""
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        lines = r.stdout.splitlines()
        self.assertTrue(lines[0].startswith("watch: following; re-arm: "), lines[0])
        if code >= 3 if rearm is None else rearm:
            self.assertTrue(lines[-1].startswith("re-arm: "), r.stdout)
            lines.pop()
        self.assertTrue(lines[-1].startswith(f"watch: {state}"), r.stdout)
        return lines[-1]

    def rearm(self, r):
        return r.stdout.splitlines()[-1][len("re-arm: "):]

    def wait_for(self, cond, seconds=3):
        end = time.time() + seconds
        while not cond():
            self.assertLess(time.time(), end, "condition not reached")
            time.sleep(0.02)

    def read(self, name):
        p = self.dir / name
        return p.read_text() if p.exists() else ""

    def detach(self, *cmd):
        """setsid -f: the process is reparented, so it never stays a zombie child of this test."""
        subprocess.run(["setsid", "-f", *cmd], cwd=self.dir, env=self.env, check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def launch(self, name, tail):
        """A launcher-style job: records its pid, works for 0.5 s, then runs `tail`. Return the pid."""
        with open(self.dir / "jobs.jsonl", "a") as f:  # the start record
            f.write(f'{{"id": "{name}", "event": "start"}}\n')
        (self.dir / f"{name}.sh").write_text(
            f"echo $$ > {name}.tmp; mv {name}.tmp {name}.pid; echo working > {name}.log; sleep 0.5\n{tail}\n")
        self.detach("sh", f"{name}.sh")
        self.wait_for(lambda: self.read(f"{name}.pid").strip())
        return int(self.read(f"{name}.pid"))

    def launcher_follow(self, name, pid, grace, ok=None):
        jobs = shlex.quote(str(self.dir / "jobs.jsonl"))
        log = shlex.quote(str(self.dir / f"{name}.log"))
        grep = f'grep -q "\\"id\\": \\"{name}\\", \\"event\\": \\"end\\".*\\"status\\": \\"done\\"" {jobs}'
        args = ["follow", "--alive", f"kill -0 {pid}", "--ok", ok or grep, "--progress", f"wc -c < {log}",
                "--stall", "5s", "--max", "10s", "--every", "0.1", "--grace", grace]
        self.assertIn(name, shlex.join(args))
        return self.watch(*args)


def record(name, status):
    line = f'{{"id": "{name}", "event": "end", "status": "{status}"}}'
    return f"echo {shlex.quote(line)} >> jobs.jsonl"


class TestStartFollow(WatchCase):
    def test_u1_success(self):
        _, _, follow = self.start("echo a; sleep 0.5; echo b")
        line = self.result(self.sh(follow), 0, "OK")
        self.assertIn("ok: exit=0", line)
        self.assertEqual(self.read("run.log"), "a\nb\n")

    def test_u2_failure(self):
        _, _, follow = self.start("echo a; exit 3")
        line = self.result(self.sh(follow + " --grace 0.2"), 1, "FAIL")
        self.assertIn("ok: exit=3", line)

    def test_u3_hang_is_a_stall_and_the_job_is_not_touched(self):
        pid, _, follow = self.start("echo a; sleep 30", "--stall", "1s")
        line = self.result(self.sh(follow), 3, "STALL")
        self.assertIn("no progress for 1s", line)
        self.assertTrue(running(pid))

    def test_u4_deadline_on_a_healthy_job_and_rearm_chain(self):
        pid, _, follow = self.start("for i in $(seq 15); do echo $i; sleep 0.2; done", "--stall", "1s", max="1s")
        r = self.sh(follow)
        self.result(r, 5, "RUNNING")
        self.assertTrue(running(pid))
        count = 0
        while r.returncode == 5 and count < 6:
            r = self.sh(self.rearm(r))
            count += 1
        self.result(r, 0, "OK")
        self.assertTrue(2 <= count <= 4, count)

    def test_u5_killed_watcher_leaves_the_job_and_its_rearm_line(self):
        _, _, follow = self.start("sleep 1.5")
        argv = shlex.split(follow)
        p = subprocess.Popen([sys.executable, *argv[1:]], cwd=self.dir, env=self.env,
                             stdout=subprocess.PIPE, text=True)
        self.popens.append(p)
        first = p.stdout.readline().rstrip("\n")
        time.sleep(0.5)
        p.kill()
        p.wait()
        self.assertTrue(first.startswith("watch: following; re-arm: "), first)
        self.wait_for(lambda: self.read("run.log.exit").strip() == "0")
        self.result(self.sh(first.split("re-arm: ", 1)[1]), 0, "OK")

    def test_u8_progress_keeps_a_slow_job_alive(self):
        _, _, follow = self.start("for i in 1 2 3 4 5 6 7; do echo $i; sleep 0.3; done", "--stall", "1s")
        r = self.sh(follow)
        self.result(r, 0, "OK")
        self.assertNotIn("STALL", r.stdout)

    def test_u9_silent_job_is_limited_by_the_deadline_only(self):
        pid, _, follow = self.start("sleep 30", max="1s")
        line = self.result(self.sh(follow), 5, "RUNNING")
        self.assertIn("after 1s", line)
        self.assertTrue(running(pid))

    def test_a_buffered_python_job_is_not_a_stall(self):
        self.env.pop("PYTHONUNBUFFERED", None)
        code = "import time\nfor i in range(8): print(i); time.sleep(0.4)"
        _, _, follow = self.start(shlex.join([sys.executable, "-c", code]), "--stall", "1.5s")
        self.result(self.sh(follow), 0, "OK")

    def test_runner_needs_no_python_3_11(self):
        # Python before 3.11 has no Popen(process_group=): reject it, then run the runner.
        shim = ("import runpy, subprocess, sys\n"
                "class Old(subprocess.Popen):\n"
                "    def __init__(self, *a, **k):\n"
                "        assert 'process_group' not in k, 'needs Python 3.11'\n"
                "        super().__init__(*a, **k)\n"
                "subprocess.Popen = Old\n"
                "sys.argv = sys.argv[1:]\n"
                "runpy.run_path(sys.argv[0], run_name='__main__')\n")
        r = self.run_([sys.executable, "-c", shim, str(SCRIPT), "_run", "run.log", "--", "true"])
        self.assertEqual((r.returncode, self.read("run.log.exit")), (0, "0\n"), r.stderr)

    def test_a_start_job_that_fails_before_a_short_deadline_is_final(self):
        # The exit file is final, so the default 30 s grace must not cut into a 1 s --max.
        _, _, follow = self.start("echo a; sleep 0.5; exit 3", max="1s")
        self.assertIn("ok: exit=3", self.result(self.sh(follow), 1, "FAIL", rearm=False))

    def test_u11_start_does_not_block(self):
        began = time.time()
        pid, _, _ = self.start("sleep 30")
        self.assertLess(time.time() - began, 1)
        self.assertTrue(running(pid))

    def test_u14_stop_line_stops_the_whole_job(self):
        pid, stop, follow = self.start("sleep 300 & wait")
        cmd = lambda: [p for p in pids() if (stat(p) or (0, 0))[1] == pid]
        self.wait_for(lambda: cmd() and len(group(cmd()[0])) >= 2)
        pgrp = cmd()[0]
        self.assertEqual(stat(pgrp)[2], pgrp)
        self.assertEqual(self.sh(stop).returncode, 0)
        self.wait_for(lambda: not group(pgrp), 2)
        self.wait_for(lambda: self.read("run.log.exit").strip() == "143", 2)
        line = self.result(self.sh(follow + " --grace 0.2"), 1, "FAIL")
        self.assertIn("exit=143", line)


class TestFollow(WatchCase):
    def test_u6_launcher_job_done(self):
        pid = self.launch("zz_eval", record("zz_eval", "done"))
        self.result(self.launcher_follow("zz_eval", pid, "0.3s"), 0, "OK")

    def test_u6_launcher_job_failed(self):
        pid = self.launch("zz_eval", record("zz_eval", "failed"))
        self.result(self.launcher_follow("zz_eval", pid, "0.3s"), 1, "FAIL")

    def test_u7_probe_errors_are_lost_after_five_ticks(self):
        r = self.watch("follow", "--alive", "echo x >> ticks; exit 255", "--ok", "true",
                       "--max", "10s", "--every", "0.1")
        self.result(r, 4, "LOST")
        self.assertEqual(self.read("ticks"), "x\n" * 5)

    def test_u12_late_end_record_is_not_a_failure(self):
        self.detach("sh", "-c", "sleep 1.5; " + record("zz_late", "done"))
        pid = self.launch("zz_late", "")
        ok = "echo x >> ticks; grep -q done jobs.jsonl"
        self.result(self.launcher_follow("zz_late", pid, "3s", ok), 0, "OK")
        self.assertGreater(self.read("ticks").count("x"), 1, "the ok probe never answered 1")

    def test_u13_no_end_record_fails_after_the_grace(self):
        pid = self.launch("zz_none", "")
        self.wait_for(lambda: not running(pid))
        began = time.time()
        self.result(self.launcher_follow("zz_none", pid, "0.5s"), 1, "FAIL")
        self.assertGreaterEqual(time.time() - began, 0.5)

    def test_deadline_inside_the_grace_fails_an_ended_job(self):
        for grace in ("30s", "1s"):
            with self.subTest(grace=grace):
                r = self.watch("follow", "--alive", "false", "--ok", "echo exit=3; false", "--max", "0.5s",
                               "--every", "0.1", "--grace", grace)
                self.assertIn("ok: exit=3", self.result(r, 1, "FAIL", rearm=True))

    def test_grace_equal_to_the_deadline_fails_an_ended_job(self):
        # Which of the two ends the grace is a matter of milliseconds, so the re-arm line is not checked.
        r = self.watch("follow", "--alive", "false", "--ok", "false", "--max", "0.5s", "--every", "0.1",
                       "--grace", "0.5s")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("\nwatch: FAIL ", r.stdout)

    def test_rearm_after_a_cut_grace_finds_a_late_end_record(self):
        r = self.watch("follow", "--alive", "false", "--ok", "test -e done", "--max", "0.5s", "--every", "0.1")
        self.result(r, 1, "FAIL", rearm=True)
        (self.dir / "done").touch()
        self.result(self.sh(self.rearm(r)), 0, "OK")

    def test_rearm_after_a_cut_grace_ends_final(self):
        # --max below the default 30 s grace: the re-arm of a cut FAIL must not cut again.
        cases = {
            "ended before the watch": ("false", "echo exit=3; false"),
            "slow ok probe": ("false", "sleep 0.05; echo exit=3; false"),
            "ended during the watch": ("test ! -e ended", "echo exit=3; false"),
        }
        for name, (alive, ok) in cases.items():
            with self.subTest(name):
                if alive != "false":
                    self.detach("sh", "-c", "sleep 0.3; touch ended")
                r = self.watch("follow", "--alive", alive, "--ok", ok, "--max", "0.5s", "--every", "0.1")
                self.result(r, 1, "FAIL", rearm=True)
                r = self.sh(self.rearm(r))
                self.assertIn("ok: exit=3", self.result(r, 1, "FAIL", rearm=False))

    def test_rearm_after_a_cut_grace_waits_for_a_late_end_record(self):
        r = self.watch("follow", "--alive", "false", "--ok", "test -e done", "--max", "0.5s", "--every", "0.1")
        self.result(r, 1, "FAIL", rearm=True)
        self.detach("sh", "-c", "sleep 0.3; touch done")
        self.result(self.sh(self.rearm(r)), 0, "OK")

    def test_deadline_fails_an_ended_job_whose_last_ok_answer_was_failed(self):
        ok = "test -e once && exit 2; touch once; exit 1"  # answers 1, then only probe errors
        r = self.watch("follow", "--alive", "false", "--ok", ok, "--max", "0.5s", "--every", "0.2")
        self.result(r, 1, "FAIL", rearm=True)

    def test_deadline_never_calls_an_ended_job_running(self):
        r = self.watch("follow", "--alive", "false", "--ok", "exit 2", "--max", "0.3s", "--every", "0.2")
        self.assertIn("job ended", self.result(r, 4, "LOST"))

    def test_deadline_beats_a_long_period(self):
        r = self.watch("follow", "--alive", "true", "--ok", "true", "--max", "0.5s", "--every", "30")
        self.result(r, 5, "RUNNING")

    def test_deadline_beats_a_hanging_probe_whose_child_holds_the_output(self):
        began = time.time()
        r = self.watch("follow", "--alive", "sleep 30; true", "--ok", "true", "--max", "0.5s", "--every", "0.1")
        self.result(r, 5, "RUNNING")
        self.assertLess(time.time() - began, 4)


class TestUsage(WatchCase):
    def test_u10_usage_errors_start_nothing(self):
        (self.dir / "old.log").write_text("old\n")
        (self.dir / "stale.log.exit").write_text("0\n")
        job = ["--", "touch", "ran"]
        cases = {
            "follow without --max": ["follow", "--alive", "touch ran", "--ok", "true"],
            "--stall without --progress": ["follow", "--alive", "touch ran", "--ok", "true", "--max", "1s",
                                           "--stall", "1s"],
            "follow without --alive": ["follow", "--ok", "touch ran", "--max", "1s"],
            "bad duration": ["follow", "--alive", "touch ran", "--ok", "true", "--max", "soon"],
            "start without --max": ["start", "new.log", *job],
            "start on an existing log": ["start", "--max", "1s", "old.log", *job],
            "start on a stale exit file": ["start", "--max", "1s", "stale.log", *job],
            "start in a missing folder": ["start", "--max", "1s", "no/new.log", *job],
            "start without a command": ["start", "--max", "1s", "new.log"],
        }
        for name, args in cases.items():
            with self.subTest(name):
                r = self.watch(*args)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertTrue(r.stdout.startswith("watch: usage: "), r.stdout + r.stderr)
                self.assertEqual(self.marked(), [])
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["old.log", "stale.log.exit"])
        self.assertEqual(self.read("old.log"), "old\n")


if __name__ == "__main__":
    unittest.main()
