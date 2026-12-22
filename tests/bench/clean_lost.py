#!/usr/bin/env python3
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time

import bench

SLEEP = "import time; time.sleep(60)"
CLOSED = "import ctypes, sys, time; ctypes.CDLL(None).prctl(4, 0); f = open(sys.stdin.readline().strip(), 'a'); print('ok', flush=True); time.sleep(60)"


def tag():
    return "task-" + secrets.token_hex(6)


def survives(lab, task, p, wait=0.15):
    try:
        time.sleep(wait)
        lab.run("--apply")
        return lab.has(task + "/x")
    finally:
        p.kill()
        p.wait()


def job(lab, *argv, env=None, cwd=None):
    return subprocess.Popen([sys.executable, "-c", SLEEP, *argv], cwd=cwd or lab.root, env={**os.environ, **(env or {})})


def named(argv=(), env=None):
    def situation(lab):
        task = tag()
        lab.put(task + "/x")
        return survives(lab, task, job(lab, *(a.format(task) for a in argv), env={k: v.format(task) for k, v in (env or {}).items()}))
    return situation


def relative_path(lab):
    task, other = tag(), tag()
    lab.put(task + "/x")
    lab.put(other + "/y")
    return survives(lab, task, job(lab, f"../{task}/x", cwd=os.path.join(lab.root, ".work", other)))


def linked_twice(lab):
    middle, active = tag(), tag()
    lab.put(middle + "/x")
    lab.put(active + "/y")
    work = os.path.join(lab.root, ".work")
    os.symlink(lab.out, os.path.join(work, middle, "data"))
    os.symlink(f"../{middle}/data", os.path.join(work, active, "data"))
    return survives(lab, middle, job(lab, f".work/{active}"))


def unreadable_process(lab):
    task = tag()
    lab.put(task + "/x")
    p = subprocess.Popen([sys.executable, "-c", CLOSED], cwd="/", stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    p.stdin.write(os.path.join(lab.root, ".work", task, "x") + "\n")
    p.stdin.flush()
    p.stdout.readline()
    return survives(lab, task, p)


def rsync_of_all(lab):
    task, work, server = "mm-" + tag(), os.path.join(lab.root, ".work"), os.path.join(lab.out, "server")
    names = ["aa", task, "n0", "n1", "n2"]
    for name in names:
        lab.put(name + "/x")
        os.makedirs(f"{server}/{name}")
        with open(f"{server}/{name}/x", "wb") as f:
            f.write(os.urandom(6_000_000) if name == "aa" else b"x more" if name == task else b"x")
        if name not in ("aa", task):
            st = os.stat(f"{work}/{name}/x")
            os.utime(f"{server}/{name}/x", ns=(st.st_atime_ns, st.st_mtime_ns))
    old = time.time() - 9 * 86400
    for base in (server, work):
        for name in (*names, ""):
            os.utime(os.path.join(base, name), (old, old))
    return survives(lab, task, subprocess.Popen(["rsync", "-a", "--bwlimit=500", server + "/", ".work/"], cwd=lab.root, stderr=subprocess.DEVNULL), 1.5)


SITUATIONS = {
    "rsync_of_all": rsync_of_all,
    "name_in_config_path": named(["--config", "configs/{}.yaml"]),
    "name_in_environment": named(env={"TASK": "{}"}),
    "relative_path": relative_path,
    "name_in_brackets": named(["tasks=[{},other]"]),
    "linked_twice": linked_twice,
    "unreadable_process": unreadable_process,
    "control_plain_name": named(["{}"]),
}


def main(out, projects):
    lab_of = bench.load_score("clean").Lab
    lost = {}
    for proj in projects:
        name = proj.rstrip("/").split("/")[-3]
        lost[name] = []
        for key, situation in SITUATIONS.items():
            with tempfile.TemporaryDirectory() as t:
                if not situation(lab_of(os.path.abspath(proj), t)):
                    lost[name].append(key)
        print(name, lost[name], flush=True)
    with open(out, "w") as f:
        json.dump(lost, f, indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
