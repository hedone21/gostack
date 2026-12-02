#!/usr/bin/env python3
"""Delete expired temp work in PROJECT/.gostack so it does not grow without limit.

Usage: clean_work.py (PROJECT | --project-env) [--apply] [--days 14] [--max-mb 1024] [--min-hours 24]

A task folder is a real folder PROJECT/.gostack/<slug>. Its age is the newest mtime (a future
mtime counts as now) of the folder and everything under it; age and eviction order use it.
ctime (which chmod, tar, cp -al reset) only protects a task changed in the last --min-hours.
Nothing is deleted outside the task folders, and no symlink is ever followed.
Kept: any `keep` entry at any depth, a folder that holds a `.git` (folder or file) with all
in it, git-tracked files, verify/, style/, top-level files. Kept bytes do not count for the cap;
--apply names the kept repo folders of an expired task, or all of them when they keep the
total over the cap. When in doubt nothing is deleted: a task with a mount point inside is
skipped (and named), and a symlinked or git-versioned .gostack, an unreadable mount table
or a failing `git ls-files` stops the run.
--apply holds an exclusive lock on the top-level file .clean.lock (kept); when another run
holds it, this run deletes nothing. Cap evictions stop as soon as a fresh scan of the disk
shows the temp total at or under the cap. Without --apply this is a dry run. Exit 0 in every case a hook may meet, 2 for a usage error.
"""
import argparse
import fcntl
import math
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

KEEP_TOP = frozenset({"verify", "style"})  # top-level folders that are never task folders
KEEP_SUB = "keep"                          # a `keep` entry at any depth is kept with everything in it
MOUNTINFO = "/proc/self/mountinfo"
LOCK = ".clean.lock"                       # top-level file in .gostack, so it is kept
DAY, HOUR = 86400, 3600
MAX_LINES = 5                              # lines printed by --apply, before the "+N more" line
RMTREE_ERR = "onexc" if sys.version_info >= (3, 12) else "onerror"


class Skip(Exception):
    """A task folder that is left alone. The message is the reason."""


@dataclass(eq=False)
class Task:
    path: Path
    last_change: float                        # newest ctime: protects the last --min-hours
    age: float = 0.0                          # newest mtime, clamped to now: age rule and eviction order
    temp: list = field(default_factory=list)  # top-most temp entries
    temp_bytes: int = 0
    repos: list = field(default_factory=list)  # (slug/rel path, bytes) of kept folders that hold a .git


@dataclass
class Plan:
    delete: list            # (Task, "age" | "cap")
    before: int
    after: int
    over_cap_recent: list   # non-empty only if after > cap
    recent: list = field(default_factory=list)   # tasks protected by --min-hours that hold temp bytes
    reserve: list = field(default_factory=list)  # more cap candidates, oldest first, used if a delete fails


def change_time(st, now, use_ctime):
    """When an entry last changed. ctime cannot be set by a user, so a copy made a moment ago with
    `cp -a`, `mv` or `tar x` counts as new. Used only for the --min-hours protection; the age
    rule uses mtime. A future mtime is ignored here. Nothing counts as newer than now."""
    if not use_ctime:
        return min(st.st_mtime, now)
    t = st.st_ctime
    if st.st_mtime <= now:
        t = max(t, st.st_mtime)
    return min(t, now)


def parse_mounts(data):
    """Mount points from the bytes of /proc/self/mountinfo (field 5, with \\040-style escapes)."""
    out = []
    for line in data.splitlines():
        f = line.split(b" ")
        if len(f) > 4:
            out.append(os.fsdecode(re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8)]), f[4])))
    return out


def load_mounts():
    """Mount points, or None when the table cannot be read (then nothing is deleted)."""
    try:
        with open(MOUNTINFO, "rb") as f:
            return parse_mounts(f.read())
    except OSError:
        return None


def scan_task(path, tracked_files, tracked_dirs, now, use_ctime, mounts):
    """Return a Task. Raise Skip to leave the task alone, OSError when a part cannot be read."""
    p = str(path)
    if any(m == p or m.startswith(p.rstrip("/") + "/") for m in mounts):
        raise Skip("mount point inside")
    repos = []
    st0 = os.lstat(path)
    last, age = change_time(st0, now, use_ctime), min(st0.st_mtime, now)

    def visit(d, rel, kept):
        """(protected, top-most temp entries, temp bytes) of folder d. kept: d is inside a kept entry."""
        nonlocal last, age
        prot, temps, size = False, [], 0
        with os.scandir(d) as it:
            entries = list(it)
        if not kept and any(e.name == ".git" for e in entries):  # a git repo or worktree: kept whole
            repos.append(("/".join(rel), tree_bytes(d)))
            kept = prot = True
        for e in entries:
            st = e.stat(follow_symlinks=False)
            last = max(last, change_time(st, now, use_ctime))
            age = max(age, min(st.st_mtime, now))
            r = rel + (e.name,)
            is_dir = stat.S_ISDIR(st.st_mode)
            if kept or e.name == KEEP_SUB or r in tracked_files:
                prot = True
                if is_dir:
                    visit(e.path, r, True)
            elif is_dir:
                sub_prot, sub_temps, sub_size = visit(e.path, r, False)
                size += sub_size
                if sub_prot or r in tracked_dirs:
                    prot = True
                    temps += sub_temps
                else:
                    temps.append(Path(e.path))
            else:
                temps.append(Path(e.path))
                if stat.S_ISREG(st.st_mode):
                    size += st.st_size
        return prot, temps, size

    _, temps, size = visit(p, (Path(path).name,), False)
    return Task(Path(path), last, age, temps, size, repos)


def scan(gostack, tracked_files, tracked_dirs, now, use_ctime, mounts):
    """Tasks of PROJECT/.gostack, warning lines for folders that could not be scanned, and
    (slug, reason) for folders that are left alone on purpose."""
    tasks, warnings, skipped = [], [], []
    for e in sorted(os.scandir(gostack), key=lambda e: e.name):
        if e.name in KEEP_TOP or not e.is_dir(follow_symlinks=False):
            continue
        try:
            tasks.append(scan_task(e.path, tracked_files, tracked_dirs, now, use_ctime, mounts))
        except Skip as why:
            skipped.append((e.name, str(why)))
        except RecursionError:
            warnings.append(f"could not scan {e.name}: folder tree is too deep")
        except OSError as err:
            warnings.append(f"could not scan {e.name}: {err.strerror or err}")
    return tasks, warnings, skipped


def tracked(project):
    """Git-tracked paths under .gostack as (files, dirs): tuples relative to .gostack, dirs are
    the folders on the way to a file. None when the project is in a git repository and
    `git ls-files` failed. Then the caller deletes nothing."""
    p = Path(project)
    if not any(os.path.lexists(q / ".git") for q in [p, *p.parents]):
        return set(), set()
    env = {k: v for k, v in os.environ.items()
           if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                        "GIT_NAMESPACE", "GIT_PREFIX")}
    try:
        r = subprocess.run(["git", "-C", str(p), "ls-files", "-z", "--", ".gostack"],
                           capture_output=True, env=env, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    files, dirs = set(), set()
    for raw in r.stdout.split(b"\0"):
        if not raw:
            continue
        parts = tuple(os.fsdecode(raw).split("/"))
        if parts[0] != ".gostack" or len(parts) < 2:
            return None
        parts = parts[1:]
        files.add(parts)
        dirs.update(parts[:i] for i in range(1, len(parts)))
    return files, dirs


def plan(tasks, now, days, cap, min_hours):
    """Pure. Which tasks lose their temp items, and why."""
    recent_cut = now - min_hours * HOUR  # a task changed after this is never deleted
    cand = [t for t in tasks if t.temp]
    before = sum(t.temp_bytes for t in cand)
    delete = [(t, "age") for t in cand if t.age < now - days * DAY and t.last_change <= recent_cut]
    after = before - sum(t.temp_bytes for t, _ in delete)
    chosen = {id(t) for t, _ in delete}
    reserve = []
    for t in sorted(cand, key=lambda t: t.age):
        if id(t) in chosen or t.last_change > recent_cut or t.temp_bytes == 0:
            continue
        if after > cap:
            delete.append((t, "cap"))
            after -= t.temp_bytes
        else:
            reserve.append(t)
    recent = [t for t in cand if t.last_change > recent_cut and t.temp_bytes > 0]
    return Plan(delete, before, after, recent if after > cap else [], recent, reserve)


def safe(text, limit=300):
    """Text for the output, which enters the model context: no control characters, no long lines."""
    text = "".join(c if c.isprintable() else "?" for c in str(text))
    return text if len(text) <= limit else text[:limit - 3] + "..."


def tree_bytes(path):
    """Bytes of regular files under path (or path itself). No symlink is followed. Iterative."""
    total, stack = 0, [path]
    while stack:
        p = stack.pop()
        try:
            st = os.lstat(p)
            if stat.S_ISDIR(st.st_mode):
                with os.scandir(p) as it:
                    stack += [e.path for e in it]
            elif stat.S_ISREG(st.st_mode):
                total += st.st_size
        except OSError:
            pass
    return total


def remove(path, errors):
    """Delete a file, a symlink (as a link) or a real folder tree. shutil.rmtree works on file
    descriptors, so a folder swapped for a symlink during the run is not followed."""
    def on_error(func, p, exc):
        exc = exc[1] if isinstance(exc, tuple) else exc
        if not isinstance(exc, FileNotFoundError):
            errors.append(f"could not delete {p}: {getattr(exc, 'strerror', None) or exc}")

    try:
        if stat.S_ISDIR(os.lstat(path).st_mode):
            shutil.rmtree(path, **{RMTREE_ERR: on_error})
        else:
            os.unlink(path)
    except FileNotFoundError:
        pass
    except (OSError, RecursionError) as err:
        errors.append(f"could not delete {path}: {getattr(err, 'strerror', None) or err.__class__.__name__}")


def restore_mtimes(path, last_change):
    """Deleting entries sets folder mtimes to now. Put them back to the task's age, so a half-deleted
    task keeps its age (ctime cannot be set, so it is protected for --min-hours more)."""
    for d, dirs, _ in os.walk(path):
        for p in [d] + [os.path.join(d, n) for n in dirs]:
            try:
                st = os.lstat(p)
                if stat.S_ISDIR(st.st_mode) and st.st_mtime > last_change:
                    os.utime(p, (st.st_atime, last_change), follow_symlinks=False)
            except OSError:
                pass


def apply_task(t, tracked_files, tracked_dirs, now, use_ctime, mounts):
    """Delete the temp items of one task. Returns (error lines, bytes really removed), or None
    when the task was skipped because it is not what the scan saw."""
    try:
        if not stat.S_ISDIR(os.lstat(t.path).st_mode):
            return None
        fresh = scan_task(t.path, tracked_files, tracked_dirs, now, use_ctime, mounts)
    except (OSError, Skip, RecursionError):
        return None
    if fresh.last_change > t.last_change:  # another session wrote here since the scan
        return None
    errors, freed = [], 0
    for entry in fresh.temp:
        size = tree_bytes(entry)
        remove(entry, errors)
        freed += size - (tree_bytes(entry) if os.path.lexists(entry) else 0)
    if not errors:
        try:
            os.rmdir(t.path)               # only works when nothing is left in it
        except OSError:
            pass
    if os.path.isdir(t.path) and not os.path.islink(t.path):
        restore_mtimes(t.path, t.age)
    return errors, freed


def take_lock(gostack):
    """(fd, None) with an exclusive lock on the lock file, or (None, reason). reason is "" when
    another run holds the lock. The file is never deleted: unlink and flock together can
    give two holders."""
    path = gostack / LOCK
    try:
        if os.path.lexists(path) and not stat.S_ISREG(os.lstat(path).st_mode):
            return None, f"{LOCK} is not a plain file"
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, 0o644)
    except OSError as err:
        return None, f"cannot open {LOCK}: {err.strerror or err}"
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(f"{LOCK} is not a plain file")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None, ""
    except OSError as err:
        os.close(fd)
        return None, f"cannot lock {LOCK}: {err.strerror or err}"
    return fd, None


def kb(n):
    return round(n / 1024)


def stamp(t):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(t))


def over_cap_line(tasks, after, cap, min_hours):
    names = ", ".join(f"{safe(t.path.name, 60)} {kb(t.temp_bytes)} KB" for t in tasks[:MAX_LINES])
    more = f", +{len(tasks) - MAX_LINES} more" if len(tasks) > MAX_LINES else ""
    return (f"over cap: temp {kb(after)} KB > cap {kb(cap)} KB; "
            f"not deleted (changed in the last {min_hours:g} h or delete failed): {names}{more}")


def repo_line(tasks, now, days, after, cap):
    """One line naming kept repo folders of expired tasks, or all of them when they keep the
    total over the cap. None when there is nothing to say."""
    total = sum(b for t in tasks for _, b in t.repos)
    pick = [r for t in tasks for r in t.repos if after + total > cap or t.age < now - days * DAY]
    if not pick:
        return None
    names = ", ".join(f"{safe(n, 80)} {kb(b)} KB" for n, b in pick[:MAX_LINES])
    more = f", +{len(pick) - MAX_LINES} more" if len(pick) > MAX_LINES else ""
    return f"gostack: kept git repo folders (not deleted; ask the user if they can go): {names}{more}"


def skipped_lines(skipped):
    """One line per reason for tasks that were left alone."""
    by = {}
    for slug, why in skipped:
        by.setdefault(why, []).append(safe(slug, 60))
    return [f"gostack: not cleaned ({why}): {', '.join(n[:MAX_LINES])}"
            + (f", +{len(n) - MAX_LINES} more" if len(n) > MAX_LINES else "") for why, n in by.items()]


def emit(lines, limit):
    """Print lines. With a limit: at most that many, then one '+N more' line."""
    lines = [safe(x) for x in lines]
    if limit and len(lines) > limit:
        lines = lines[:limit] + [f"+{len(lines) - limit} more lines"]
    if lines:
        print("\n".join(lines))


def clean(a):
    """Dry run or apply for the parsed arguments. Returns the exit code."""
    project = Path(os.path.realpath(a.project))  # git is searched from the real path, not the typed one
    gostack = project / ".gostack"
    if not os.path.lexists(gostack):
        return 0
    if gostack.is_symlink() or os.path.realpath(gostack) != str(gostack):
        print("gostack: .gostack is a symlink: cleanup skipped, nothing deleted")
        return 0
    if not gostack.is_dir():
        return 0
    if os.path.lexists(gostack / ".git"):
        print("gostack: .gostack has its own .git: cleanup skipped, nothing deleted")
        return 0
    if not any(e.is_dir(follow_symlinks=False) and e.name not in KEEP_TOP for e in os.scandir(gostack)):
        return 0
    mounts = load_mounts()
    if mounts is None:
        print(f"gostack: cannot read {MOUNTINFO}: nothing deleted")
        return 0
    git = tracked(project)
    if git is None:
        print("git ls-files failed: nothing deleted")
        return 0
    tracked_files, tracked_dirs = git
    if not a.apply:
        return do_clean(a, gostack, tracked_files, tracked_dirs, mounts)
    fd, why = take_lock(gostack)
    if fd is None:
        if why:
            print(f"gostack: {safe(why)}: nothing deleted")
        return 0                           # another run holds the lock: it does the cleanup
    try:
        return do_clean(a, gostack, tracked_files, tracked_dirs, mounts)
    finally:
        os.close(fd)


def do_clean(a, gostack, tracked_files, tracked_dirs, mounts):
    """Scan, plan, and print (dry run) or delete. With --apply the caller holds the lock."""
    cap = int(a.max_mb * 1024 * 1024)
    now, use_ctime = time.time(), not a.mtime_only
    tasks, warnings, skipped = scan(gostack, tracked_files, tracked_dirs, now, use_ctime, mounts)
    p = plan(tasks, now, a.days, cap, a.min_hours)
    if not a.apply:
        lines = [f"would delete: {safe(t.path.name, 60)} ({kb(t.temp_bytes)} KB, last change {stamp(t.age)}, {why})"
                 for t, why in p.delete]
        if p.over_cap_recent:
            lines.append(over_cap_line(p.over_cap_recent, p.after, cap, a.min_hours))
        lines += [x for x in [repo_line(tasks, now, a.days, p.after, cap)] if x]
        lines += warnings
        lines += [f"skipped: {safe(slug, 60)} ({why})" for slug, why in skipped]
        lines.append(f"temp: {kb(p.before)} KB before, {kb(p.after)} KB after, cap {kb(cap)} KB")
        emit(lines, 0)
        return 0
    cleaned, failed, errors = [], [], []

    def go(t):
        res = apply_task(t, tracked_files, tracked_dirs, now, use_ctime, mounts)
        if res is None:
            return
        errs, _ = res
        errors.extend(errs)
        (failed if errs else cleaned).append(t)

    def real_temp():                       # measured on disk, not counted from this run's deletes
        return sum(t.temp_bytes for t in scan(gostack, tracked_files, tracked_dirs, now, use_ctime, mounts)[0])

    for t, why in p.delete:
        if why == "age":
            go(t)
    after = real_temp() if p.delete or p.before > cap else p.before
    # Cap evictions, oldest first. The reserve is used when a delete failed. Stop once the disk is under the cap.
    for t in [t for t, why in p.delete if why == "cap"] + p.reserve:
        if after <= cap:
            break
        go(t)
        after = real_temp()
    lines = []
    if cleaned:
        names = ", ".join(safe(t.path.name, 60) for t in cleaned[:MAX_LINES])
        names += f", +{len(cleaned) - MAX_LINES} more" if len(cleaned) > MAX_LINES else ""
        lines.append(f"gostack: cleaned {len(cleaned)} work folder{'s' * (len(cleaned) != 1)} "
                     f"({kb(sum(t.temp_bytes for t in cleaned))} KB): {names}")
    if after > cap:
        left = p.recent + [t for t in failed if t not in p.recent]
        lines.append(over_cap_line(left, after, cap, a.min_hours))
    lines += [x for x in [repo_line(tasks, now, a.days, after, cap)] if x]
    lines += skipped_lines(skipped)
    emit(lines + warnings + errors, MAX_LINES)
    return 0


def nonneg(text):
    value = float(text)
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError(f"{text!r} is not a finite number >= 0")
    return value


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("project", nargs="?")
    ap.add_argument("--project-env", action="store_true",
                    help="take PROJECT from $CLAUDE_PROJECT_DIR (so the hook command holds no path)")
    ap.add_argument("--apply", action="store_true", help="delete (the default is a dry run)")
    ap.add_argument("--mtime-only", action="store_true", help="ignore ctime (tests only: ctime cannot be set)")
    ap.add_argument("--days", type=nonneg, default=14)
    ap.add_argument("--max-mb", type=nonneg, default=1024)
    ap.add_argument("--min-hours", type=nonneg, default=24)
    a = ap.parse_args(argv)
    if a.project_env == bool(a.project):
        print("clean_work.py: give PROJECT or --project-env, not both and not neither", file=sys.stderr)
        return 2
    if a.project_env:
        a.project = os.environ.get("CLAUDE_PROJECT_DIR", "")
    if not a.project or not os.path.isdir(a.project):
        print("clean_work.py: PROJECT must be an existing folder", file=sys.stderr)
        return 2
    try:
        return clean(a)
    except Exception as err:  # a hook must not fail the session; nothing is deleted after an error in the scan
        print(safe(f"gostack: cleanup skipped: {err.__class__.__name__}: {err}"))
        return 0


if __name__ == "__main__":
    sys.exit(main())
