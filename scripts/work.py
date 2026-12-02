#!/usr/bin/env python3
"""Work files of a gostack task: small notes in /tmp, big folders in the project, deleted at the end of the task.

  work.py start <slug>           sweep idle big folders of other tasks, make this task's folders, print the paths
  work.py sweep [--apply]        delete big folders of tasks that had no change for 24 h (a dry run by default)
  work.py end <slug> [--apply]   delete the task's big folders and its non-summary notes (a dry run by default)

It works from the current folder and takes no path. It deletes only these folders under the project root:
.gostack/big/<slug>, target/scratch/gostack-<slug>, build-gostack-<slug>. Before each deletion it checks that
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
from dataclasses import dataclass
from pathlib import Path

SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")  # fullmatch
IDLE_SECONDS = 24 * 3600
SUMMARY_CAP = 1 << 20  # end: all summary* files together
EXCLUDE_LINES = [".gostack/", "/build-gostack-*/", "/target/scratch/gostack-*/"]
# (parent path parts under the root, name prefix): the only folders that work.py deletes in a project
GROUPS = [((".gostack", "big"), ""), (("target", "scratch"), "gostack-"), ((), "build-gostack-")]
LABELS = ["big", "rust", "cpp"]
NOFOLLOW_DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
RULE = ("rule: notes is in RAM. It is for small files that people and agents read: notes, designs, reviews, "
        "scripts, parsed tables, summaries. Put everything else in big: raw logs and run data, datasets, "
        "downloads, repo copies, fixture repos, and temp files of runs (set TMPDIR=<big>/tmp). A file over "
        "1 MiB, or a group of files over 10 MiB, goes in big. Rust builds other than the normal one: "
        "CARGO_TARGET_DIR=<rust>/<name>. C++ builds: cmake -B <cpp>/<name>. Write nothing else under /tmp. "
        "What the user keeps (code, documents, decks) goes in the project or where the user said. At the end "
        "of the task, big, rust and cpp are deleted, and notes keeps only the files named summary*.")


@dataclass
class Scan:  # one folder, checked before deletion
    rel: str  # for output: path relative to the root (or to the notes base)
    size: int = 0  # apparent bytes (lstat st_size), regular files only
    newest: float = 0.0  # max mtime over the folder and every entry in it (lstat), folders included
    problem: "str | None" = None  # None = safe to delete


def notes_base():
    return Path(os.path.abspath(os.environ.get("GOSTACK_NOTES_BASE") or f"/tmp/gostack-{os.getuid()}"))


def project_root(cwd):
    d = Path(cwd).resolve()
    return next((c for c in (d, *d.parents) if (c / ".git").exists()), d)


def repo_key(root):
    name = re.sub(r"[^A-Za-z0-9._-]", "_", root.name)[:32] or "root"
    return f"{name}-{hashlib.sha256(os.fsencode(root)).hexdigest()[:12]}"


def big_roots(root, slug):
    return [(parts, prefix + slug, root.joinpath(*parts, prefix + slug)) for parts, prefix in GROUPS]


def can_delete():
    return sys.version_info >= (3, 11) and getattr(shutil.rmtree, "avoids_symlink_attacks", False)


def fmt_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def git_env():
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def mount_points():
    """Mount points as bytes, or None when the table cannot be read. Not Linux: empty (only st_dev is checked)."""
    if not sys.platform.startswith("linux"):
        return []
    try:
        with open("/proc/self/mountinfo", "rb") as f:
            lines = f.read().splitlines()
        return [re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8) & 255]), l.split(b" ")[4])
                for l in lines if l]
    except (OSError, IndexError):
        return None


def open_dir(base_fd, parts, through=None):
    """Open each part with O_NOFOLLOW. Returns (fd, None), (None, None) when absent, or (None, problem).
    A symlink in the chain is a problem only when the folder `through` exists through it."""
    fd = os.dup(base_fd)
    for part in parts:
        try:
            nfd = os.open(part, NOFOLLOW_DIR, dir_fd=fd)
        except OSError as e:
            try:
                st = os.lstat(part, dir_fd=fd)
            except OSError:
                st = None
            os.close(fd)
            if e.errno == errno.ENOENT:
                return None, None
            if st is not None and stat.S_ISLNK(st.st_mode):
                if through is not None and not os.path.lexists(through):
                    return None, None
                return None, f"{part} is a symlink"
            if st is not None and not stat.S_ISDIR(st.st_mode):
                return None, f"{part} is not a folder"
            return None, f"cannot open {part}: {e.strerror}"
        os.close(fd)
        fd = nfd
    return fd, None


def walk(parent_fd, name, rel, s):
    """Fill s.size and s.newest, without following symlinks. Sets s.problem on a mount or a read error."""
    try:
        top = os.open(name, NOFOLLOW_DIR, dir_fd=parent_fd)
    except FileNotFoundError:
        return
    except OSError as e:
        s.problem = f"cannot read {rel}: {e.strerror}"
        return
    stack = []  # (fd, scandir iterator, rel)
    try:
        st = os.fstat(top)
        dev, s.newest = st.st_dev, st.st_mtime
        stack.append((top, os.scandir(top), rel))
        while stack and s.problem is None:
            fd, it, r = stack[-1]
            try:
                e = next(it)
            except StopIteration:
                it.close()
                os.close(fd)
                stack.pop()
                continue
            except OSError as err:
                s.problem = f"cannot read {r}: {err.strerror}"
                break
            try:
                est = e.stat(follow_symlinks=False)
                s.newest = max(s.newest, est.st_mtime)
                if stat.S_ISREG(est.st_mode):
                    s.size += est.st_size
                elif stat.S_ISDIR(est.st_mode):
                    if est.st_dev != dev:
                        s.problem = f"a mount inside: {r}/{e.name}"
                        break
                    cfd = os.open(e.name, NOFOLLOW_DIR, dir_fd=fd)
                    if os.fstat(cfd).st_dev != dev:
                        os.close(cfd)
                        s.problem = f"a mount inside: {r}/{e.name}"
                        break
                    stack.append((cfd, os.scandir(cfd), f"{r}/{e.name}"))
            except FileNotFoundError:
                continue  # removed by another run
            except OSError as err:
                s.problem = f"cannot read {r}/{e.name}: {err.strerror}"
    finally:
        for fd, it, _ in stack:
            it.close()
            os.close(fd)


def scan(parent_fd, name, path, rel, git_root=None, idle_before=None):
    """Check one folder before deletion. None = absent. With idle_before, a folder that changed after it
    is returned after the walk, without the mount and git checks (the caller keeps it)."""
    try:
        st = os.lstat(name, dir_fd=parent_fd)
    except FileNotFoundError:
        return None
    except OSError as e:
        return Scan(rel, 0, time.time(), f"cannot read {rel}: {e.strerror}")
    if stat.S_ISLNK(st.st_mode):
        return Scan(rel, 0, st.st_mtime, "is a symlink")
    if not stat.S_ISDIR(st.st_mode):
        return Scan(rel, 0, st.st_mtime, "is not a folder")
    s = Scan(rel)
    walk(parent_fd, name, rel, s)
    if s.problem or (idle_before is not None and s.newest >= idle_before):
        return s
    mounts = mount_points()
    p = os.fsencode(path)
    if mounts is None:
        s.problem = "cannot read the mount table"
    elif any(m == p or m.startswith(p + b"/") for m in mounts):
        s.problem = "a mount inside"
    elif git_root is not None:
        try:
            r = subprocess.run(["git", "--literal-pathspecs", "-C", str(git_root), "ls-files", "-z", "--", rel],
                               env=git_env(), capture_output=True, timeout=20)
            s.problem = "git ls-files failed" if r.returncode else ("holds files that git tracks" if r.stdout else None)
        except (OSError, subprocess.SubprocessError):
            s.problem = "git ls-files failed"
    return s


def remove(parent_fd, name):
    """Delete a real folder by fd. True when it is gone (also when another run removed it)."""
    for i in range(5):
        if i:
            time.sleep(0.05 * i)
        try:
            st = os.lstat(name, dir_fd=parent_fd)
        except FileNotFoundError:
            return True
        except OSError:
            return False
        if not stat.S_ISDIR(st.st_mode):
            return False
        try:
            shutil.rmtree(name, dir_fd=parent_fd)
            return True
        except OSError:
            pass
    return False


def open_base(create):
    """The notes base. Returns (fd, None), (None, None) when absent, or (None, problem)."""
    base = notes_base()
    if create:
        try:
            os.mkdir(base, 0o700)
        except FileExistsError:
            pass
        except OSError as e:
            return None, f"cannot make {base}: {e.strerror}"
    try:
        fd = os.open(base, NOFOLLOW_DIR)
    except FileNotFoundError:
        return None, None
    except OSError:
        return None, f"{base} is a symlink or is not a folder"
    st = os.fstat(fd)
    if st.st_uid != os.getuid():
        os.close(fd)
        return None, f"{base} has another owner"
    if create and stat.S_IMODE(st.st_mode) != 0o700:
        os.fchmod(fd, 0o700)
    return fd, None


def sweep(root, root_fd, apply, skip=None):
    idle_before = time.time() - IDLE_SECONDS
    git_root = root if (root / ".git").exists() else None
    done = []
    for parts, prefix in GROUPS:
        fd, _ = open_dir(root_fd, parts)
        if fd is None:
            continue
        try:
            names = sorted(os.listdir(fd))
        except OSError:
            names = []
        for n in names:
            slug = n[len(prefix):] if n.startswith(prefix) else ""
            if not SLUG.fullmatch(slug) or slug == skip:
                continue
            rel = "/".join((*parts, n))
            s = scan(fd, n, str(root / rel), rel, git_root, idle_before)  # scan right before its own deletion
            if s is None or s.newest >= idle_before:
                continue
            if s.problem:
                print(f"gostack: not deleted: {rel}: {s.problem}")
            elif not apply:
                done.append(f"{rel} ({fmt_size(s.size)})")
            elif remove(fd, n):
                done.append(f"{rel} ({fmt_size(s.size)})")
            else:
                print(f"gostack: not deleted: {rel}: could not delete")
        os.close(fd)
    if done:
        more = f", +{len(done) - 5} more" if len(done) > 5 else ""
        print(f"gostack: {'deleted' if apply else 'would delete'} idle folders: {', '.join(done[:5])}{more}")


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
        print("gostack: could not update the git exclude file; add .gostack/ to it by hand")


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


def task_paths(root, slug):
    return {"notes": notes_base() / repo_key(root) / slug, "big": root / ".gostack" / "big" / slug,
            "rust": root / "target" / "scratch" / f"gostack-{slug}", "cpp": root / f"build-gostack-{slug}",
            "prereg": root / ".gostack" / "prereg" / f"{slug}.md"}


def cmd_start(slug):
    root = project_root(Path.cwd())
    paths = task_paths(root, slug)
    if any("\n" in str(p) for p in paths.values()):
        print("gostack: refused: a path holds a newline")
        return 1
    root_fd = os.open(root, NOFOLLOW_DIR)
    if can_delete():
        sweep(root, root_fd, True, skip=slug)
    else:
        print("gostack: Python 3.11 or newer is needed to delete idle folders: nothing deleted")
    base_fd, problem = open_base(True)
    if base_fd is None:
        print(f"gostack: refused: {problem}")
        return 1
    key_fd, problem = make_dir(base_fd, repo_key(root), 0o700)
    if key_fd is not None:
        nfd, problem = make_dir(key_fd, slug, 0o700)
    if key_fd is None or nfd is None:
        print(f"gostack: refused: {problem}")
        return 1
    fd, problem = root_fd, None
    for part in (".gostack", "big", slug):
        fd, problem = make_dir(fd, part)
        if fd is None:
            print(f"gostack: refused: .gostack/big/{slug}: {problem}")
            return 1
    os.utime(fd)  # a resumed task does not look idle
    add_excludes(root)
    for k in ("notes", "big", "rust", "cpp", "prereg"):
        print(f"{k}={paths[k]}")
    print(RULE)
    return 0


def summary_problem(nfd, notes):
    try:
        st = os.lstat("summary.md", dir_fd=nfd)
    except OSError:
        st = None
    if st is None or not stat.S_ISREG(st.st_mode) or st.st_size == 0:
        return f"write {notes}/summary.md first"
    if sum(st.st_size for st in kept_summaries(nfd).values()) > SUMMARY_CAP:
        return "summary files are over 1 MiB"
    return None


def kept_summaries(nfd):
    """Regular files at the top of the notes folder whose names start with summary: name -> lstat."""
    out = {}
    with os.scandir(nfd) as it:
        for e in it:
            if e.name.startswith("summary"):
                try:
                    st = e.stat(follow_symlinks=False)
                except FileNotFoundError:
                    continue
                if stat.S_ISREG(st.st_mode):
                    out[e.name] = st
    return out


def cmd_end(slug, apply):
    root = project_root(Path.cwd())
    key = repo_key(root)
    notes = notes_base() / key / slug
    if apply and not can_delete():
        print("gostack: not deleted: Python 3.11 or newer is needed to delete")
        return 1
    base_fd, problem = open_base(False)
    if problem:
        print(f"gostack: not deleted: {problem}")
        return 1
    nfd, problem = open_dir(base_fd, (key, slug)) if base_fd is not None else (None, None)
    if problem:
        print(f"gostack: not deleted: {notes}: {problem}")
        return 1
    problem = summary_problem(nfd, notes) if nfd is not None else f"write {notes}/summary.md first"
    if problem:
        print(f"gostack: not deleted: {problem}")
        return 1
    root_fd = os.open(root, NOFOLLOW_DIR)
    git_root = root if (root / ".git").exists() else None
    problems, found = [], []  # found: (label, parent fd, name, scan)
    for label, (parts, name, path) in zip(LABELS, big_roots(root, slug)):
        rel = str(path.relative_to(root))
        fd, problem = open_dir(root_fd, parts, through=str(path))
        if problem:
            problems.append(f"{rel}: {problem}")
        elif fd is not None:
            s = scan(fd, name, str(path), rel, git_root)
            if s is None:
                os.close(fd)
            elif s.problem:
                problems.append(f"{rel}: {s.problem}")
            else:
                found.append((label, fd, name, s))
    kfd, _ = open_dir(base_fd, (key,))
    s = scan(kfd, slug, os.path.join(os.path.realpath(notes_base()), key, slug), f"{key}/{slug}")
    if s is not None and s.problem:
        problems.append(f"{notes}: {s.problem}")
    if problems:
        for p in problems:
            print(f"gostack: not deleted: {p}")
        return 1
    keep = kept_summaries(nfd)
    extra = sorted(n for n in os.listdir(nfd) if n not in keep)
    if not found and not extra:
        print("gostack: nothing to delete")
        return 0
    if not apply:
        for label, _, _, s in found:
            print(f"gostack: would delete {s.rel} ({fmt_size(s.size)})")
        if extra:
            print(f"gostack: would delete from notes: {', '.join(extra)}")
        return 0
    deleted = []
    for label, fd, name, s in found:
        if not remove(fd, name):
            print(f"gostack: not deleted: {s.rel}: could not delete. Left: {', '.join(l for l, *_ in found if l not in deleted)}"
                  "; notes kept")
            return 1
        deleted.append(label)
    for n in extra:
        try:
            st = os.lstat(n, dir_fd=nfd)
            if stat.S_ISDIR(st.st_mode):
                if not remove(nfd, n):
                    print(f"gostack: not deleted: {key}/{slug}/{n}: could not delete")
                    return 1
            else:
                os.unlink(n, dir_fd=nfd)
        except FileNotFoundError:
            pass
        except OSError as e:
            print(f"gostack: not deleted: {key}/{slug}/{n}: {e.strerror}")
            return 1
    sizes = {l: s.size for l, _, _, s in found}
    parts = [f"{l} ({fmt_size(sizes[l])})" for l in deleted] + ([f"{len(extra)} notes files"] if extra else [])
    print(f"gostack: deleted {', '.join(parts)}; notes keeps {', '.join(sorted(keep))}")
    return 0


def cmd_sweep(apply):
    root = project_root(Path.cwd())
    if apply and not can_delete():
        print("gostack: not deleted: Python 3.11 or newer is needed to delete")
        return 1
    sweep(root, os.open(root, NOFOLLOW_DIR), apply)
    return 0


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
    if a.cmd == "start":
        return cmd_start(a.slug)
    if a.cmd == "end":
        return cmd_end(a.slug, a.apply)
    return cmd_sweep(a.apply)


if __name__ == "__main__":
    sys.exit(main())
