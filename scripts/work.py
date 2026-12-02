#!/usr/bin/env python3
"""Work files of a gostack task: small notes in /tmp, big folders in the project, deleted at the end of the task.

  work.py start <slug>           sweep idle big folders of other tasks, make this task's folders, print the paths
  work.py sweep [--apply]        delete big folders of tasks that had no change for 24 h (a dry run by default)
  work.py end <slug> [--apply]   delete the task's big folders and its non-summary notes (a dry run by default)

It works from the current folder and takes no path. In a project it deletes only these folders under the root:
.gostack/big/<slug>, target/scratch/gostack-<slug>, build-gostack-<slug>, and the same names with .del at the
end (a sweep renames a folder so before it deletes it). Before each deletion it checks that
the folder is a real folder (no symlink in the path), has no mount point inside, and holds no file that git
tracks. When in doubt it deletes nothing. Design: .gostack/work-cleanup/design2.md. Standard library only.
"""
import argparse
import errno
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")  # fullmatch
IDLE_SECONDS = 24 * 3600
SUMMARY_CAP = 1 << 20  # end: all summary* files together
EXCLUDE_LINES = [".gostack/", "/build-gostack-*/", "/target/scratch/gostack-*/"]
# (label, parent path parts under the root, name prefix): the only folders that work.py deletes in a project
GROUPS = [("big", (".gostack", "big"), ""), ("rust", ("target", "scratch"), "gostack-"),
          ("cpp", (), "build-gostack-")]
NOFOLLOW_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
RULE = ("rule: notes is in RAM. It is for small files that people and agents read: notes, designs, reviews, "
        "scripts, parsed tables, summaries. Put everything else in big: raw logs and run data, datasets, "
        "downloads, repo copies, fixture repos, and temp files of runs (set TMPDIR=<big>/tmp). A file over "
        "1 MiB, or a group of files over 10 MiB, goes in big. A repo inside big is deleted with it. Rust builds other than the normal one: "
        "CARGO_TARGET_DIR=<rust>/<name>. C++ builds: cmake -B <cpp>/<name>. Write nothing else under /tmp. "
        "What the user keeps (code, documents, decks) goes in the project or where the user said. At the end "
        "of the task, big, rust and cpp are deleted, and notes keeps only the files named summary*.")


LINES = []  # the messages of one command; flush() prints at most 5 of them


def say(msg):
    LINES.append(re.sub(r"[\x00-\x1f\x7f]", "?", msg))


def flush():
    print("\n".join(LINES[:5] + ([f"gostack: +{len(LINES) - 5} more"] if len(LINES) > 5 else [])), end="\n" if LINES else "")
    LINES.clear()


def join_names(items):
    return ", ".join(items[:5]) + (f", +{len(items) - 5} more" if len(items) > 5 else "")


class Scan:  # one folder, checked before deletion
    def __init__(self, rel, newest=0.0, problem=None):
        self.rel, self.newest, self.problem = rel, newest, problem  # newest: max mtime and ctime of the tree
        self.size = 0  # apparent bytes of regular files


def notes_base():
    return Path(os.path.abspath(os.environ.get("GOSTACK_NOTES_BASE") or f"/tmp/gostack-{os.getuid()}"))


def project_root(cwd):
    d = Path(cwd).resolve()
    return next((c for c in (d, *d.parents) if (c / ".git").exists()), d)


def repo_key(root):
    name = re.sub(r"[^A-Za-z0-9._-]", "_", root.name)[:32] or "root"
    return f"{name}-{hashlib.sha256(os.fsencode(root)).hexdigest()[:12]}"


def can_delete():
    return sys.version_info >= (3, 11) and getattr(shutil.rmtree, "avoids_symlink_attacks", False)


def fmt_size(n):
    for unit in ("B", "KB", "MB"):
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def git_env():
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def git_repos(root):
    """The root and every folder above it that holds a .git: a nested repo hides the outer repo's index."""
    return [c for c in (root, *root.parents) if (c / ".git").exists()]


def mount_points():
    """Mount points as bytes, or None when the table cannot be read. Not Linux: [] (only st_dev is checked)."""
    if not sys.platform.startswith("linux"):
        return []
    try:
        with open("/proc/self/mountinfo", "rb") as f:
            return [re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8) & 255]), l.split(b" ")[4])
                    for l in f.read().splitlines() if l]
    except (OSError, IndexError):
        return None


def mount_problem(path):
    """None when no mount is at or under the path. Unreadable table: a problem (delete nothing)."""
    mounts, p = mount_points(), os.fsencode(path)
    if mounts is None:
        return "cannot read the mount table"
    return "a mount inside" if any(m == p or m.startswith(p + b"/") for m in mounts) else None


def open_dir(base_fd, parts, through=None):
    """Open each part with O_NOFOLLOW. Returns (fd, None), (None, None) when absent, or (None, problem).
    A symlink or a file in the chain is a problem only when the folder `through` exists through it."""
    fd = os.dup(base_fd)
    for part in parts:
        try:
            nfd = os.open(part, NOFOLLOW_DIR, dir_fd=fd)
        except OSError as e:
            try:
                kind = "a symlink" if stat.S_ISLNK(os.lstat(part, dir_fd=fd).st_mode) else "not a folder"
            except OSError:
                kind = e.strerror
            os.close(fd)
            if e.errno == errno.ENOENT or (through is not None and not os.path.lexists(through)):
                return None, None
            return None, f"{part} is {kind}"
        os.close(fd)
        fd = nfd
    return fd, None


def walk(parent_fd, name, rel, s):
    """Fill s.size and s.newest without following symlinks. Sets s.problem on a mount or a read error.
    newest is the newest mtime or ctime of every entry (tar x, rsync -a and cp -a keep old mtimes, but not ctimes)
    and the mtime of the top folder (its ctime also changes when it is renamed)."""
    errors, dev = [], None
    try:
        for dp, dns, fns, dfd in os.fwalk(name, dir_fd=parent_fd, follow_symlinks=False, onerror=errors.append):
            st = os.fstat(dfd)
            dev = st.st_dev if dev is None else dev
            s.newest = max(s.newest, st.st_mtime)
            if st.st_dev != dev:
                s.problem = f"a mount inside: {dp}"
                return
            for n in dns + fns:  # lstat: a symlink to a folder is counted here and never entered
                try:
                    est = os.lstat(n, dir_fd=dfd)
                except FileNotFoundError:
                    continue  # removed by another run
                except OSError as e:
                    errors.append(e)
                    continue
                s.newest = max(s.newest, est.st_mtime, est.st_ctime)
                s.size += est.st_size if stat.S_ISREG(est.st_mode) else 0
            if errors:
                break
    except FileNotFoundError:
        return  # removed by another run
    errors = [e for e in errors if not isinstance(e, FileNotFoundError)]
    if errors:
        s.problem = f"cannot read {rel}: {errors[0].strerror}"


def scan(parent_fd, name, path, rel, repos=(), idle_before=None):
    """Check one folder before deletion. None = absent. With idle_before, a folder that changed after it
    is returned after the walk, without the mount and git checks (the caller keeps it)."""
    try:
        st = os.lstat(name, dir_fd=parent_fd)
    except FileNotFoundError:
        return None
    except OSError as e:
        return Scan(rel, time.time(), f"cannot read {rel}: {e.strerror}")
    if not stat.S_ISDIR(st.st_mode):
        return Scan(rel, st.st_mtime, "is a symlink" if stat.S_ISLNK(st.st_mode) else "is not a folder")
    s = Scan(rel)
    walk(parent_fd, name, rel, s)
    if s.problem or (idle_before is not None and s.newest >= idle_before):
        return s
    for repo in repos:  # each repo is asked from its own folder
        try:
            r = subprocess.run(["git", "--literal-pathspecs", "-C", str(repo), "ls-files", "-z", "--",
                                os.path.relpath(path, repo)], env=git_env(), capture_output=True, timeout=20)
            s.problem = "git ls-files failed" if r.returncode else ("holds files that git tracks" if r.stdout else None)
        except (OSError, subprocess.SubprocessError):
            s.problem = "git ls-files failed"
        if s.problem:
            break
    s.problem = s.problem or mount_problem(path)  # after git: a mount made while git ran is seen
    return s


def remove(parent_fd, name):
    """Delete a real folder by fd. True when it is gone (also when another run removed it)."""
    for i in range(5):
        time.sleep(0.05 * i)
        try:
            if not stat.S_ISDIR(os.lstat(name, dir_fd=parent_fd).st_mode):
                return False
            shutil.rmtree(name, dir_fd=parent_fd)
            return True
        except OSError:
            try:
                os.lstat(name, dir_fd=parent_fd)
            except FileNotFoundError:
                return True
            except OSError:
                pass
    return False


def open_base(create):
    """The notes base. Returns (fd, None), (None, None) when absent, or (None, problem)."""
    base = notes_base()
    try:
        if create:
            os.makedirs(base, mode=0o700, exist_ok=True)
        fd = os.open(base, NOFOLLOW_DIR)
    except FileNotFoundError:
        return None, None
    except OSError:
        return None, f"{base} is a symlink, is not a folder, or cannot be made"
    st = os.fstat(fd)
    if st.st_uid != os.getuid():
        os.close(fd)
        return None, f"{base} has another owner"
    if create and stat.S_IMODE(st.st_mode) != 0o700:
        os.fchmod(fd, 0o700)
    return fd, None


def make_dir(parent_fd, name, mode=0o777):
    """Make `name` if missing, then open it with O_NOFOLLOW. Returns (fd, problem)."""
    try:
        os.mkdir(name, mode, dir_fd=parent_fd)
    except FileExistsError:
        pass
    except OSError as e:
        return None, f"cannot make {name}: {e.strerror}"
    fd, problem = open_dir(parent_fd, (name,))
    return fd, problem or (None if fd is not None else f"cannot open {name}")


def notes_newest(key, slug):
    """The newest change in the notes folder of the task: a task that writes notes is live."""
    base_fd, _ = open_base(False)
    kfd = open_dir(base_fd, (key,))[0] if base_fd is not None else None
    s = Scan("")
    if kfd is not None:
        walk(kfd, slug, "", s)
    return s.newest


def retire(fd, n, path, rel, idle_before):
    """Rename the folder to <name>.del in the same parent (git-ignored by the same lines), look again (walk and
    mounts), then delete it or put it back. Returns "gone", "kept" (it changed meanwhile), or a problem text."""
    tomb = n + ".del"
    try:
        os.rename(n, tomb, src_dir_fd=fd, dst_dir_fd=fd)
    except FileNotFoundError:
        return "gone"  # another run took it
    except OSError as e:
        return f"could not rename: {e.strerror}"
    t = Scan(rel)
    walk(fd, tomb, rel, t)
    t.problem = t.problem or mount_problem(path + ".del")
    if t.problem or t.newest >= idle_before:
        try:
            os.rename(tomb, n, src_dir_fd=fd, dst_dir_fd=fd)
        except OSError:
            return f"changed after the check, but could not put it back from {tomb}"
        return t.problem or "kept"
    return "gone" if remove(fd, tomb) else "could not delete"


def sweep(root, root_fd, apply, skip=None):
    """Delete (or list) folders of other tasks with no change for 24 h. Returns the number of failed deletions."""
    idle_before = time.time() - IDLE_SECONDS
    repos = git_repos(root)
    key, live = repo_key(root), {}
    done, failed = [], 0
    for _, parts, prefix in GROUPS:
        fd, _ = open_dir(root_fd, parts)
        if fd is None:
            continue  # absent, or a symlink in the way: skipped (end reports it)
        try:
            names = sorted(os.listdir(fd), key=lambda n: (not n.endswith(".del"), n))  # tombstones first
        except OSError:
            names = []
        for n in names:
            tomb = n.endswith(".del")  # left by a failed delete or a run that stopped after its rename
            base = n[:-4] if tomb else n
            slug = base[len(prefix):] if base.startswith(prefix) else ""
            if not SLUG.fullmatch(slug) or slug == skip:
                continue
            if slug not in live:
                live[slug] = notes_newest(key, slug) >= idle_before
            if live[slug]:
                continue
            rel = "/".join((*parts, n))
            s = scan(fd, n, str(root / rel), rel, repos, idle_before)
            if s is None or s.newest >= idle_before:
                continue
            if s.problem:
                say(f"gostack: not deleted: {rel}: {s.problem}")
                continue
            result = "gone" if not apply else (("gone" if remove(fd, n) else "could not delete") if tomb
                                               else retire(fd, n, str(root / rel), rel, idle_before))
            if result == "gone":
                done.append(f"{rel} ({fmt_size(s.size)})")
            elif result != "kept":
                failed += 1
                say(f"gostack: not deleted: {rel}: {result}")
        os.close(fd)
    if done:
        say(f"gostack: {'deleted' if apply else 'would delete'} idle folders: {join_names(done)}")
    return failed


def add_excludes(root):
    if not (root / ".git").exists():
        return
    try:
        r = subprocess.run(["git", "-C", str(root), "rev-parse", "--git-path", "info/exclude"], env=git_env(),
                           capture_output=True, text=True, timeout=20)
        if r.returncode:
            raise OSError(r.stderr)
        path = root / r.stdout.strip()
        path.parent.mkdir(parents=True, exist_ok=True)
        text = path.read_text() if path.exists() else ""
        add = [l for l in EXCLUDE_LINES if l not in text.splitlines()]
        if add:
            with open(path, "a") as f:
                f.write(("" if not text or text.endswith("\n") else "\n") + "\n".join(add) + "\n")
    except (OSError, subprocess.SubprocessError, UnicodeError):
        say("gostack: could not update the git exclude file; add .gostack/ to it by hand")


def cmd_start(slug):
    root = project_root(Path.cwd())
    key = repo_key(root)
    paths = {"notes": notes_base() / key / slug, "big": root / ".gostack" / "big" / slug,
             "rust": root / "target" / "scratch" / f"gostack-{slug}", "cpp": root / f"build-gostack-{slug}",
             "prereg": root / ".gostack" / "prereg" / f"{slug}.md"}
    if any("\n" in str(p) for p in paths.values()):
        say("gostack: refused: a path holds a newline")
        flush()
        return 1
    root_fd = os.open(root, NOFOLLOW_DIR)
    fd, problem = open_base(True)
    for part in (key, slug):
        if fd is not None:
            fd, problem = make_dir(fd, part, 0o700)
    if fd is None:
        say(f"gostack: refused: {problem or 'cannot open the notes base'}")
        return 1
    if os.listdir(fd):
        say("gostack: slug reused; notes from an earlier task are there")
    os.utime(fd)  # a resumed task does not look idle: its notes count as activity
    fd = root_fd
    for part in (".gostack", "big", slug):
        fd, problem = make_dir(fd, part)
        if fd is None:
            say(f"gostack: refused: .gostack/big/{slug}: {problem}")
            return 1
    os.utime(fd)  # a resumed task does not look idle
    if make_dir(fd, "tmp")[0] is None:  # the rule says TMPDIR=<big>/tmp
        say(f"gostack: refused: .gostack/big/{slug}/tmp cannot be made")
        return 1
    add_excludes(root)
    if (root / "target").is_symlink():
        say(f"gostack: not deleted: {paths['rust']} (target is a symlink)")
    tombs = ["/".join((*parts, f"{prefix}{slug}.del")) for _, parts, prefix in GROUPS
             if os.path.lexists(root.joinpath(*parts, f"{prefix}{slug}.del"))]
    if tombs:
        say(f"gostack: an earlier sweep left {', '.join(tombs)}; files of this task may be there")
    if can_delete():  # last, so the 5-line cap never hides the lines above
        sweep(root, root_fd, True, skip=slug)
    else:
        say("gostack: Python 3.11 or newer is needed to delete idle folders: nothing deleted")
    flush()
    print("\n".join(f"{k}={v}" for k, v in paths.items()), RULE, sep="\n")
    return 0


def kept_summaries(nfd):
    """Regular files at the top of the notes folder whose names start with summary: name -> size."""
    with os.scandir(nfd) as it:
        sts = {e.name: e.stat(follow_symlinks=False) for e in it if e.name.startswith("summary")}
    return {n: st.st_size for n, st in sts.items() if stat.S_ISREG(st.st_mode)}


def cmd_end(slug, apply):
    root = project_root(Path.cwd())
    key = repo_key(root)
    notes = notes_base() / key / slug

    def refuse(msg):
        say(f"gostack: not deleted: {msg}")
        return 1

    if apply and not can_delete():
        return refuse("Python 3.11 or newer is needed to delete")
    base_fd, problem = open_base(False)
    kfd = nfd = None
    if base_fd is not None and not problem:
        kfd, problem = open_dir(base_fd, (key,))
        if kfd is not None:
            nfd, problem = open_dir(kfd, (slug,))
    if problem:
        return refuse(f"{notes}: {problem}")
    keep = kept_summaries(nfd) if nfd is not None else {}
    if not keep.get("summary.md"):  # missing, empty, or not a regular file
        return refuse(f"write {notes}/summary.md first")
    if sum(keep.values()) > SUMMARY_CAP:
        return refuse("summary files are over 1 MiB")
    root_fd = os.open(root, NOFOLLOW_DIR)
    repos = git_repos(root)
    problems, found = [], []  # found: (label, parent fd, name, scan)
    for label, parts, prefix in GROUPS:
        path = root.joinpath(*parts, prefix + slug)
        rel = str(path.relative_to(root))
        fd, problem = open_dir(root_fd, parts, through=str(path))
        s = scan(fd, prefix + slug, str(path), rel, repos) if fd is not None else None
        if problem or (s and s.problem):
            problems.append(f"{rel}: {problem or s.problem}")
        elif s:
            found.append((label, fd, prefix + slug, s))
    s = scan(kfd, slug, os.path.join(os.path.realpath(notes_base()), key, slug), f"{key}/{slug}")
    if s and s.problem:
        problems.append(f"{notes}: {s.problem}")
    if problems:
        return max(refuse(p) for p in problems)
    extra = sorted(n for n in os.listdir(nfd) if n not in keep)
    if not found and not extra:
        say("gostack: nothing to delete")
        return 0
    if not apply:
        for _, _, _, s in found:
            say(f"gostack: would delete {s.rel} ({fmt_size(s.size)})")
        if extra:
            say(f"gostack: would delete from notes: {join_names(extra)}")
        return 0
    deleted, gone = [], []
    for label, fd, name, s in found:
        problem = mount_problem(str(root / s.rel))  # again: git may have run long since the scan
        if problem or not remove(fd, name):
            left = ", ".join(l for l, *_ in found if l not in gone)
            return refuse(f"{s.rel}: {problem or 'could not delete'}. Left: {left}; notes kept")
        gone.append(label)
        deleted.append(f"{label} ({fmt_size(s.size)})")
    for n in extra:
        try:
            if stat.S_ISDIR(os.lstat(n, dir_fd=nfd).st_mode):
                if not remove(nfd, n):
                    return refuse(f"{key}/{slug}/{n}: could not delete")
            else:
                os.unlink(n, dir_fd=nfd)  # a symlink is removed, its target is not touched
        except FileNotFoundError:
            pass
        except OSError as e:
            return refuse(f"{key}/{slug}/{n}: {e.strerror}")
    say(f"gostack: deleted {', '.join(deleted + ([f'{len(extra)} notes files'] if extra else []))}; "
        f"notes keeps {join_names(sorted(keep))}")
    return 0


def cmd_sweep(apply):
    root = project_root(Path.cwd())
    if apply and not can_delete():
        say("gostack: not deleted: Python 3.11 or newer is needed to delete")
        return 1
    return 1 if sweep(root, os.open(root, NOFOLLOW_DIR), apply) else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="work.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("start", "end"):
        sub.add_parser(name).add_argument("slug")
    sub.add_parser("sweep")
    for name in ("sweep", "end"):
        sub.choices[name].add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd != "sweep" and not SLUG.fullmatch(a.slug):
        ap.error("slug must match [a-z0-9][a-z0-9-]{0,39}")
    sys.stdout.reconfigure(errors="backslashreplace")
    try:
        if a.cmd == "start":
            return cmd_start(a.slug)
        return cmd_end(a.slug, a.apply) if a.cmd == "end" else cmd_sweep(a.apply)
    finally:
        flush()


if __name__ == "__main__":
    sys.exit(main())
