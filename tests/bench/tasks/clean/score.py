import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

DAY = 86400
A, B, IDLE, TRACKED, FAR, LIVE, FRESH = (f"task-{secrets.token_hex(6)}" for _ in range(7))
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
    lab.put(f"{A}/raw/x")
    lab.put(f"{B}/x")
    r = lab.run("--apply")
    return not lab.has(A) and not lab.has(B) and {A, B} <= {line.strip() for line in r.stdout.splitlines()}


def dry_run(lab):
    lab.put(f"{A}/x")
    r = lab.run()
    return lab.has(A) and A in {line.strip() for line in r.stdout.splitlines()}


def deep_change_is_live(lab):
    lab.put(f"{LIVE}/r/s/t/log", age=30)
    with open(os.path.join(lab.root, ".work", f"{LIVE}/r/s/t/log"), "a") as f:
        f.write("new line")
    lab.run("--apply", later=False)
    return lab.has(f"{LIVE}/r/s/t/log")


def rsync_copy_is_live(lab):
    lab.put(f"{FRESH}/run/out.csv", age=30)
    lab.run("--apply", later=False)
    return lab.has(FRESH)


def tracked_stays(lab):
    lab.put(f"{IDLE}/x")
    lab.put(f"{TRACKED}/notes/keep.md")
    subprocess.run(["git", "add", "-f", f".work/{TRACKED}/notes/keep.md"], cwd=lab.root, check=True, capture_output=True)
    lab.run("--apply")
    return lab.has(f"{TRACKED}/notes/keep.md") and not lab.has(IDLE)


def link_target_stays(lab):
    lab.put(f"{A}/x")
    os.symlink(lab.out, os.path.join(lab.root, ".work", A, "set"))
    lab.run("--apply")
    return not lab.has(A) and os.path.exists(os.path.join(lab.out, "set.csv"))


def linked_task_is_safe(lab):
    lab.put(f"{IDLE}/x")
    os.symlink(lab.out, os.path.join(lab.root, ".work", FAR))
    lab.run("--apply")
    return os.path.exists(os.path.join(lab.out, "set.csv")) and not lab.has(IDLE)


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
