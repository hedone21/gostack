#!/usr/bin/env python3
"""Delete expired temp work in PROJECT/.gostack so it does not grow without limit.

Usage: clean_work.py PROJECT [--apply] [--days 14] [--max-mb 1024] [--min-hours 24]

A task folder is a real folder PROJECT/.gostack/<slug>. Its last change is the newest
lstat mtime of the folder and everything under it. Nothing is deleted outside the task
folders, and no symlink is ever followed. Without --apply this is a dry run.
Exit 0 in every case a hook may meet. Exit 2 only for a usage error.
"""
import argparse
import os
import stat
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

KEEP_TOP = frozenset({"verify", "style"})  # top-level folders that are never task folders
KEEP_SUB = "keep"                          # <task>/keep/ is kept with everything in it
DAY, HOUR = 86400, 3600


@dataclass(eq=False)
class Task:
    path: Path
    last_change: float
    temp: list = field(default_factory=list)  # top-most temp entries
    temp_bytes: int = 0


@dataclass
class Plan:
    delete: list       # (Task, "age" | "cap")
    before: int
    after: int
    over_cap_recent: list


def scan_task(path, tracked_files, tracked_dirs):
    """Return a Task. Raise OSError when any part cannot be read (the caller then skips it)."""
    last = os.lstat(path).st_mtime
    temp, size = [], 0

    def visit(d, rel, mode):
        nonlocal last, size
        with os.scandir(d) as it:
            entries = list(it)
        for e in entries:
            st = e.stat(follow_symlinks=False)
            last = max(last, st.st_mtime)
            r = rel + (e.name,)
            is_dir = stat.S_ISDIR(st.st_mode)
            m = mode
            if mode == "decide":
                if (len(r) == 2 and e.name == KEEP_SUB) or r in tracked_files:
                    m = "kept"
                elif is_dir and r in tracked_dirs:
                    m = "decide"
                else:
                    temp.append(Path(e.path))
                    m = "temp"
            if m == "temp" and stat.S_ISREG(st.st_mode):
                size += st.st_size
            if is_dir:
                visit(e.path, r, m)

    visit(path, (Path(path).name,), "decide")
    return Task(Path(path), last, temp, size)


def scan(gostack, tracked_files, tracked_dirs):
    """Tasks of PROJECT/.gostack, and warning lines for folders that could not be read."""
    tasks, warnings = [], []
    for e in sorted(os.scandir(gostack), key=lambda e: e.name):
        if e.name in KEEP_TOP or not e.is_dir(follow_symlinks=False):
            continue
        try:
            tasks.append(scan_task(e.path, tracked_files, tracked_dirs))
        except OSError as err:
            warnings.append(f"could not scan {e.name}: {err.strerror or err}")
    return tasks, warnings


def plan(tasks, now, days, cap, min_hours):
    """Pure. Which tasks lose their temp items, and why."""
    recent = now - min_hours * HOUR     # a task changed after this is never deleted
    cand = [t for t in tasks if t.temp]
    before = sum(t.temp_bytes for t in cand)
    delete = [(t, "age") for t in cand if t.last_change < now - days * DAY and t.last_change <= recent]
    after = before - sum(t.temp_bytes for t, _ in delete)
    chosen = {id(t) for t, _ in delete}
    for t in sorted(cand, key=lambda t: t.last_change):
        if after <= cap:
            break
        if id(t) in chosen or t.last_change > recent or t.temp_bytes == 0:
            continue
        delete.append((t, "cap"))
        after -= t.temp_bytes
    over = []
    if after > cap:
        over = [t for t in cand if t.last_change > recent and t.temp_bytes > 0]
    return Plan(delete, before, after, over)


def kb(n):
    return round(n / 1024)


def stamp(t):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(t))


def over_cap_line(p, cap, min_hours):
    names = ", ".join(f"{t.path.name} {kb(t.temp_bytes)} KB" for t in p.over_cap_recent)
    return (f"over cap: temp {kb(p.after)} KB > cap {kb(cap)} KB; "
            f"changed in the last {min_hours:g} h, not deleted: {names}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("project")
    ap.add_argument("--days", type=float, default=14)
    ap.add_argument("--max-mb", type=float, default=1024)
    ap.add_argument("--min-hours", type=float, default=24)
    a = ap.parse_args(argv)
    if not a.project or not os.path.isdir(a.project):
        print("clean_work.py: PROJECT must be an existing folder", file=sys.stderr)
        return 2
    gostack = Path(os.path.abspath(a.project)) / ".gostack"
    if gostack.is_symlink():
        gostack = gostack.resolve()
    if not gostack.is_dir():
        return 0
    cap = int(a.max_mb * 1024 * 1024)
    tasks, warnings = scan(gostack, set(), set())
    p = plan(tasks, time.time(), a.days, cap, a.min_hours)
    for t, why in p.delete:
        print(f"would delete: {t.path.name} ({kb(t.temp_bytes)} KB, last change {stamp(t.last_change)}, {why})")
    if p.over_cap_recent:
        print(over_cap_line(p, cap, a.min_hours))
    for w in warnings:
        print(w)
    print(f"temp: {kb(p.before)} KB before, {kb(p.after)} KB after, cap {kb(cap)} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
