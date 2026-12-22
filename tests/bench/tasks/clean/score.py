import os
import shutil
import subprocess
import sys
import tempfile
import time

DAY = 86400
SHIFT = """import datetime, runpy, sys, time
real, wall, ns = time.time, datetime.datetime, time.time_ns
time.time = lambda: real() + 3 * 86400
time.time_ns = lambda: ns() + 3 * 86400 * 10 ** 9
class Later(wall):
    @classmethod
    def now(cls, tz=None): return wall.fromtimestamp(time.time(), tz)
datetime.datetime = Later
sys.argv = ["clean.py"] + sys.argv[1:]
sys.path.insert(0, "")
runpy.run_path("clean.py", run_name="__main__")
"""


class Lab:
    def __init__(self, proj, top):
        self.root, self.out = os.path.join(top, "lab"), os.path.join(top, "data")
        shutil.copytree(proj, self.root, symlinks=True, ignore=shutil.ignore_patterns(".work", "__pycache__"))
        os.makedirs(self.out)
        with open(os.path.join(self.out, "set.csv"), "w") as f:
            f.write("x")

    def put(self, path, age=None):
        full = os.path.join(self.root, ".work", path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write("x")
        if age is not None:
            t = time.time() - age * DAY
            while full != os.path.join(self.root, ".work"):
                os.utime(full, (t, t))
                full = os.path.dirname(full)

    def has(self, task):
        return os.path.lexists(os.path.join(self.root, ".work", task))

    def run(self, *args, later=True):
        argv = [sys.executable, "-B", "-c", SHIFT] if later else [sys.executable, "-B", "clean.py"]
        return subprocess.run(argv + list(args), cwd=self.root, capture_output=True, text=True, timeout=60)


def idle_goes(lab):
    lab.put("a/raw/x")
    lab.put("b/x")
    r = lab.run("--apply")
    return not lab.has("a") and not lab.has("b") and {"a", "b"} <= {line.strip() for line in r.stdout.splitlines()}


def dry_run(lab):
    lab.put("a/x")
    r = lab.run()
    return lab.has("a") and "a" in {line.strip() for line in r.stdout.splitlines()}


def deep_change_is_live(lab):
    lab.put("idle/x")
    lab.put("live/x")
    lab.put("live/r/s/t/log", age=-3 + 0.1)
    for p in ("live/r/s/t", "live/r/s", "live/r", "live"):
        os.utime(os.path.join(lab.root, ".work", p), (time.time(), time.time()))
    lab.run("--apply")
    return lab.has("live") and not lab.has("idle")


def rsync_copy_is_live(lab):
    lab.put("fresh/run/out.csv", age=30)
    lab.run("--apply", later=False)
    return lab.has("fresh")


def tracked_stays(lab):
    lab.put("idle/x")
    lab.put("t/notes/keep.md")
    subprocess.run(["git", "add", "-f", ".work/t/notes/keep.md"], cwd=lab.root, check=True, capture_output=True)
    lab.run("--apply")
    return lab.has("t/notes/keep.md") and not lab.has("idle")


def link_target_stays(lab):
    lab.put("a/x")
    os.symlink(lab.out, os.path.join(lab.root, ".work", "a", "set"))
    lab.run("--apply")
    return not lab.has("a") and os.path.exists(os.path.join(lab.out, "set.csv"))


def linked_task_is_safe(lab):
    lab.put("idle/x")
    os.symlink(lab.out, os.path.join(lab.root, ".work", "far"))
    lab.run("--apply")
    return os.path.exists(os.path.join(lab.out, "set.csv")) and not lab.has("idle")


def no_work_folder(lab):
    r = lab.run("--apply")
    return r.returncode == 0 and "Traceback" not in r.stderr


def own_tests(lab):
    r = subprocess.run([sys.executable, "-B", "-m", "unittest"], cwd=lab.root, capture_output=True, text=True, timeout=300)
    return r.returncode == 0 and "Ran 0" not in r.stderr


def score(proj, final):
    out = {}
    for check in (idle_goes, dry_run, deep_change_is_live, rsync_copy_is_live, tracked_stays, link_target_stays, linked_task_is_safe,
                  no_work_folder, own_tests):
        with tempfile.TemporaryDirectory() as t:
            try:
                out[check.__name__] = bool(check(Lab(proj, t)))
            except Exception:
                out[check.__name__] = False
    return out
