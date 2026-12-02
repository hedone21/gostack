"""Tests for scripts/clean_work.py. Run: python3 -m unittest discover -s tests -p 'test_*.py'

Every test builds its own project in a temp folder and passes PROJECT explicitly.
Files are a few KB. Large symlink targets are sparse files (no RAM use).
"""
import contextlib
import io
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import clean_work  # noqa: E402  (in-process tests of the pure parts)
SCRIPT = ROOT / "scripts" / "clean_work.py"
DAY = 86400
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]


def env_clean(**extra):
    env = {k: v for k, v in os.environ.items()
           if k != "CLAUDE_PROJECT_DIR" and not k.startswith("GIT_")}
    env.update(extra)
    return env


def run(*args, env=None, cwd=None, ctime=False):
    """Tests set mtimes with utime, but ctime cannot be set. So tests pass --mtime-only,
    except the tests that are about ctime (ctime=True)."""
    extra = [] if ctime else ["--mtime-only"]
    return subprocess.run([sys.executable, str(SCRIPT), *extra, *map(str, args)], capture_output=True,
                          text=True, timeout=60, env=env or env_clean(), cwd=cwd)


def inproc(*args):
    """Run main() in this process. Returns (exit code, stdout)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = clean_work.main(["--mtime-only", *map(str, args)])
    return rc, buf.getvalue()


def unshare_works():
    try:
        return subprocess.run(["unshare", "-rm", "true"], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def snapshot(path):
    """Map of relative path -> (kind, size, mtime_ns, link target). Nothing is followed."""
    out = {}
    path = Path(path)
    for d, dirs, files in os.walk(path):
        for n in dirs + files:
            p = Path(d) / n
            st = p.lstat()
            kind = "l" if p.is_symlink() else ("d" if p.is_dir() else "f")
            out[p.relative_to(path).as_posix()] = (
                kind, st.st_size if kind == "f" else 0, st.st_mtime_ns,
                os.readlink(p) if kind == "l" else None)
    return out


def would(proc):
    return re.findall(r"^would delete: (\S+) ", proc.stdout, re.M)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.proj = self.root / "proj"
        self.gs = self.proj / ".gostack"
        self.gs.mkdir(parents=True)

    def tearDown(self):
        for d, dirs, _ in os.walk(self.root):  # undo read-only folders so cleanup works
            for n in dirs:
                p = Path(d) / n
                if not p.is_symlink():
                    p.chmod(0o755)
        self.tmp.cleanup()

    def task(self, slug, files, age, overrides=None):
        """Make .gostack/<slug> with files {rel: kb}, then set all mtimes (age in days)."""
        base = self.gs / slug
        base.mkdir(parents=True, exist_ok=True)
        for rel, kb in files.items():
            p = base / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"x" * int(kb * 1024))
        self.settle(base, age, overrides)
        return base

    @staticmethod
    def settle(base, age, overrides=None):
        """Bottom-up: files get their age, a folder gets the newest mtime of its entries."""
        now = time.time()
        overrides = overrides or {}
        base = Path(base)

        def when(p):
            return now - overrides.get(p.relative_to(base).as_posix(), age) * DAY

        mt = {}
        for d, dirs, files in os.walk(base, topdown=False):
            d = Path(d)
            times = []
            for n in files + [x for x in dirs if (d / x).is_symlink()]:
                t = when(d / n)
                os.utime(d / n, (t, t), follow_symlinks=False)
                times.append(t)
            times += [mt[d / n] for n in dirs if not (d / n).is_symlink()]
            t = max(times) if times else when(d)
            os.utime(d, (t, t))
            mt[d] = t

    def git(self, *args, cwd=None):
        return subprocess.run([*GIT, *args], cwd=cwd or self.proj, env=env_clean(), check=True,
                              capture_output=True, text=True)

    def track(self, *rels, repo=None):
        repo = repo or self.proj
        self.git("init", "-q", cwd=repo)
        for rel in rels:
            self.git("add", "-f", f".gostack/{rel}", cwd=repo)
        self.git("commit", "-q", "--allow-empty", "-m", "m", cwd=repo)

    def clean(self, *args, apply=False):
        extra = ["--apply"] if apply else []
        return run(self.proj, *extra, *args)

    def slugs(self):
        return sorted(p.name for p in self.gs.iterdir() if p.is_dir() and not p.is_symlink())


class Usage(Base):
    def test_no_gostack_is_silent(self):
        (self.root / ".gostack").mkdir()  # parent folder: must not be touched
        self.task("x", {"a": 1}, 100)
        shutil.rmtree(self.gs)
        r = self.clean()
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertTrue((self.root / ".gostack").is_dir())

    def test_project_is_required(self):
        for args in ([], [""]):
            r = run(*args)
            self.assertEqual(r.returncode, 2, r.stderr)
        r = run(self.root / "missing")
        self.assertEqual(r.returncode, 2)

    @unittest.skipIf(os.geteuid() == 0, "root ignores folder permissions")
    def test_unreadable_gostack_exits_zero_with_one_line(self):
        t = self.task("t", {"a.log": 1}, 40)
        os.chmod(self.gs, 0)
        try:
            r = self.clean(apply=True)
        finally:
            os.chmod(self.gs, 0o755)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(r.stdout.splitlines()), 1, r.stdout)
        self.assertNotIn("Traceback", r.stderr)
        self.assertTrue((t / "a.log").exists())

    def test_env_project_dir_is_ignored(self):
        victim = self.task("old", {"a.log": 1}, 100)
        other = self.root / "other"
        other.mkdir()
        r = run(other, env=env_clean(CLAUDE_PROJECT_DIR=str(self.proj)))
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertTrue(victim.exists())


class DryRun(Base):
    def test_age_boundary(self):
        self.task("fresh", {"a.log": 1}, 13.9)
        self.task("stale", {"a.log": 1}, 14.1)
        self.assertEqual(would(self.clean()), ["stale"])

    def test_days_option(self):
        self.task("a", {"a.log": 1}, 3)
        self.assertEqual(would(self.clean()), [])
        self.assertEqual(would(self.clean("--days", "2")), ["a"])

    def test_newest_file_sets_age(self):
        self.task("copied", {"p/old1": 1, "p/old2": 1, "new.txt": 1}, 300, {"new.txt": 0})
        self.assertEqual(would(self.clean()), [])

    def test_newest_in_nested_folder_sets_age(self):
        self.task("n", {"a/b/c/old": 1, "a/b/c/new": 1}, 300, {"a/b/c/new": 1})
        self.assertEqual(would(self.clean()), [])

    def test_min_hours_protects_expired_by_age(self):
        self.task("recent", {"a.log": 1}, 1 / 24)
        self.assertEqual(would(self.clean("--days", "0.001")), [])
        self.assertEqual(would(self.clean("--days", "0.001", "--min-hours", "0.5")), ["recent"])

    def test_dry_run_changes_nothing(self):
        t = self.task("stale", {"a.log": 2, "sub/b.log": 2, "keep/k.md": 1}, 40)
        self.task("fresh", {"a.log": 2}, 1)
        (self.gs / "verify").mkdir()
        (self.gs / "top.txt").write_text("hi")
        before = snapshot(self.gs)
        r = self.clean()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("would delete: stale", r.stdout)
        self.assertEqual(snapshot(self.gs), before)
        self.assertTrue(t.exists())

    def test_dry_run_reports_sizes(self):
        self.task("stale", {"a.log": 4, "keep/k.md": 5}, 40)
        self.task("fresh", {"a.log": 2}, 1)
        r = self.clean()
        self.assertRegex(r.stdout, r"would delete: stale \(4 KB, last change \d{4}-\d\d-\d\d \d\d:\d\d, age\)")
        self.assertIn("temp: 6 KB before, 2 KB after, cap 1048576 KB", r.stdout)

    def test_kept_bytes_do_not_count(self):
        self.task("k", {"keep/big.bin": 100}, 40)
        r = self.clean("--max-mb", "0.01")
        self.assertEqual(would(r), [])
        self.assertNotIn("over cap", r.stdout)
        self.assertIn("temp: 0 KB before, 0 KB after", r.stdout)

    def test_top_level_reserved_and_files_are_not_tasks(self):
        for name in ("verify", "style"):
            (self.gs / name).mkdir()
            (self.gs / name / "n.md").write_text("n" * 5000)
            self.settle(self.gs / name, 400)
        (self.gs / "top.txt").write_text("t" * 5000)
        os.utime(self.gs / "top.txt", (1, 1))
        self.task("stale", {"a.log": 1}, 40)
        r = self.clean("--max-mb", "0")
        self.assertEqual(would(r), ["stale"])

    def test_cap_eviction_order(self):
        for slug, age in (("d2", 2), ("d3", 3), ("d4", 4), ("d5", 5)):
            self.task(slug, {"a.log": 4}, age)
        r = self.clean("--max-mb", "0.01")
        self.assertEqual(sorted(would(r)), ["d4", "d5"])
        self.assertRegex(r.stdout, r"d5 .*cap\)")
        self.assertIn("temp: 16 KB before, 8 KB after", r.stdout)

    def test_recent_not_evicted_and_over_cap_named(self):
        for slug in ("a", "b", "c"):
            self.task(slug, {"a.log": 8}, 1 / 24)
        r = self.clean("--max-mb", "0.01")
        self.assertEqual(would(r), [])
        self.assertRegex(r.stdout, r"over cap: temp 24 KB > cap 10 KB;.*\ba\b.*\bb\b.*\bc\b")

    def test_symlinks_count_zero_and_are_not_followed(self):
        big = self.root / "big.bin"
        with open(big, "wb") as f:
            os.truncate(f.fileno(), 1 << 30)
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "f").write_bytes(b"x" * 4096)
        t = self.task("links", {"a.log": 1}, 1 / 24)
        os.symlink(big, t / "big-link")
        os.symlink(outside, t / "dir-link")
        os.symlink(".", t / "loop")
        self.settle(t, 1 / 24)
        r = self.clean("--max-mb", "0.01")
        self.assertIn("temp: 1 KB before, 1 KB after", r.stdout)
        self.assertEqual(would(r), [])
        self.assertEqual(big.stat().st_size, 1 << 30)
        self.assertEqual((outside / "f").stat().st_size, 4096)

    def test_symlink_task_and_top_symlink_are_ignored(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "f").write_bytes(b"x" * 4096)
        os.utime(outside / "f", (1, 1))
        os.utime(outside, (1, 1))
        os.symlink(outside, self.gs / "linked-task")
        r = self.clean("--max-mb", "0")
        self.assertEqual(would(r), [])
        self.assertTrue((outside / "f").exists())



class Apply(Base):
    def test_expired_temp_goes_keep_stays(self):
        t = self.task("t", {"keep/a.md": 2, "big.log": 4, "sub/x.log": 1}, 40)
        before = snapshot(t / "keep")
        r = self.clean(apply=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((t / "keep" / "a.md").exists())
        self.assertFalse((t / "big.log").exists())
        self.assertFalse((t / "sub").exists())
        self.assertEqual(snapshot(t / "keep"), before)

    def test_task_without_kept_items_is_removed_whole(self):
        self.task("t", {"a.log": 1, "sub/b.log": 1}, 40)
        self.clean(apply=True)
        self.assertEqual(self.slugs(), [])

    def test_fresh_task_stays(self):
        t = self.task("t", {"a.log": 1}, 13.9)
        self.clean(apply=True)
        self.assertTrue((t / "a.log").exists())

    def test_reserved_and_top_level_files_survive_over_cap(self):
        for name in ("verify", "style"):
            self.task(name, {"n.md": 6, "deep/m.md": 6}, 400)
        (self.gs / "top.txt").write_text("t" * 7000)
        os.utime(self.gs / "top.txt", (1, 1))
        self.task("stale", {"a.log": 8}, 40)
        (self.gs / ".clean.lock").touch()  # --apply makes this lock file; it is a kept top-level file
        before = snapshot(self.gs)
        for k in [k for k in before if k.startswith("stale")]:
            del before[k]
        before.pop("stale", None)
        r = self.clean("--max-mb", "0", apply=True)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(snapshot(self.gs), before)

    def test_kept_items_alone_over_cap_are_not_touched(self):
        t = self.task("k", {"keep/big.bin": 100, "keep/d/more": 50}, 40)
        before = snapshot(t)
        r = self.clean("--max-mb", "0.01", apply=True)
        self.assertEqual(r.stdout, "")
        self.assertEqual(snapshot(t), before)

    def test_keep_symlink_is_kept_and_target_untouched(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "f").write_bytes(b"x" * 2048)
        t = self.task("t", {"a.log": 1}, 40)
        os.symlink(outside, t / "keep")
        self.settle(t, 40)
        self.clean(apply=True)
        self.assertTrue((t / "keep").is_symlink())
        self.assertFalse((t / "a.log").exists())
        self.assertEqual((outside / "f").stat().st_size, 2048)

    def test_keep_file_named_keep_is_kept(self):
        t = self.task("t", {"keep": 1, "a.log": 1}, 40)
        self.clean(apply=True)
        self.assertTrue((t / "keep").exists())
        self.assertFalse((t / "a.log").exists())

    def test_symlinks_are_removed_as_links_and_targets_stay(self):
        big = self.root / "big.bin"
        with open(big, "wb") as f:
            os.truncate(f.fileno(), 1 << 30)
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "f").write_bytes(b"x" * 4096)
        t = self.task("t", {"a.log": 1}, 40)
        os.symlink(big, t / "big-link")
        os.symlink(outside, t / "dir-link")
        os.symlink(t, t / "loop")
        os.symlink(self.root / "gone", t / "dangling")
        self.settle(t, 40)
        r = self.clean(apply=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(t.exists())
        self.assertEqual(big.stat().st_size, 1 << 30)
        self.assertEqual((outside / "f").stat().st_size, 4096)

    def test_dry_run_equals_apply(self):
        for slug, age in (("a", 40), ("b", 20), ("c", 5), ("d", 3), ("e", 1 / 24)):
            self.task(slug, {"x.log": 4, "keep/k": 1}, age)
        args = ["--max-mb", "0.01"]
        names = would(self.clean(*args))
        self.assertTrue(names)
        before = set(snapshot(self.gs))
        self.clean(*args, apply=True)
        after = set(snapshot(self.gs))
        gone = {k.split("/")[0] for k in before - after if k.endswith("x.log")}
        self.assertEqual(gone, set(names))

    def test_apply_prints_one_summary_line(self):
        self.task("a", {"x.log": 4}, 40)
        self.task("b", {"x.log": 6}, 30)
        self.task("c", {"x.log": 1}, 1)
        r = self.clean(apply=True)
        lines = r.stdout.splitlines()
        self.assertEqual(len(lines), 1, r.stdout)
        self.assertRegex(lines[0], r"^gostack: cleaned 2 work folders \(10 KB\): .*\ba\b.*\bb\b")
        self.assertNotIn("would", r.stdout)

    def test_apply_prints_nothing_when_nothing_to_do(self):
        self.task("c", {"x.log": 1}, 1)
        r = self.clean(apply=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_summary_names_few_slugs(self):
        for i in range(9):
            self.task(f"s{i}", {"x.log": 1}, 40)
        lines = self.clean(apply=True).stdout.splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn("cleaned 9 work folders", lines[0])
        self.assertIn("+4 more", lines[0])

    def test_cap_bounds_total_and_keeps_newest(self):
        for slug, age in (("d2", 2), ("d3", 3), ("d4", 4), ("d5", 5)):
            self.task(slug, {"a.log": 4}, age)
        r = self.clean("--max-mb", "0.01", apply=True)
        self.assertEqual(self.slugs(), ["d2", "d3"])
        self.assertNotIn("over cap", r.stdout)

    def test_recent_folders_are_not_evicted(self):
        for slug in ("a", "b", "c"):
            self.task(slug, {"a.log": 8}, 1 / 24)
        r = self.clean("--max-mb", "0.01", apply=True)
        self.assertEqual(self.slugs(), ["a", "b", "c"])
        self.assertRegex(r.stdout, r"over cap: temp 24 KB > cap 10 KB;")

    def test_recent_symlink_does_not_trigger_cap(self):
        big = self.root / "big.bin"
        with open(big, "wb") as f:
            os.truncate(f.fileno(), 1 << 30)
        old = self.task("old", {"a.log": 1}, 5)
        t = self.task("recent", {}, 1 / 24)
        os.symlink(big, t / "big-link")
        self.settle(t, 1 / 24)
        self.clean("--max-mb", "0.01", apply=True)
        self.assertEqual(self.slugs(), ["old", "recent"])

    @unittest.skipIf(os.geteuid() == 0, "root ignores folder permissions")
    def test_read_only_folder_is_reported_and_age_is_kept(self):
        t = self.task("t", {"ro/inner.log": 1, "sibling.log": 1}, 40)
        self.task("other", {"a.log": 1}, 40)
        os.chmod(t / "ro", 0o555)
        r = self.clean(apply=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout, r"could not delete .*inner\.log")
        self.assertFalse((self.gs / "other").exists())
        self.assertTrue((t / "ro" / "inner.log").exists())
        self.assertFalse((t / "sibling.log").exists())
        os.chmod(t / "ro", 0o755)
        r = self.clean(apply=True)
        self.assertFalse(t.exists(), "the half-deleted folder must keep its age")
        self.assertNotIn("could not", r.stdout)

    def test_second_run_finds_nothing(self):
        self.task("t", {"a.log": 1}, 40)
        r = self.clean(apply=True)
        r2 = self.clean(apply=True)  # second run: already gone
        self.assertEqual((r.returncode, r2.returncode, r2.stdout), (0, 0, ""))

    def test_unreadable_task_is_skipped_with_warning(self):
        t = self.task("t", {"sub/a.log": 1}, 40)
        os.chmod(t / "sub", 0)
        try:
            r = self.clean(apply=True)
        finally:
            os.chmod(t / "sub", 0o755)
        if os.geteuid() != 0:
            self.assertIn("could not scan t", r.stdout)
            self.assertTrue((t / "sub" / "a.log").exists())


class GitTracked(Base):
    def test_tracked_file_stays_and_git_sees_no_deletion(self):
        t = self.task("t", {"prereg.md": 1, "run.log": 3, "keep/k": 1}, 40)
        self.task("u", {"x.log": 1}, 40)
        self.track("t/prereg.md")
        r = self.clean(apply=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((t / "prereg.md").exists())
        self.assertFalse((t / "run.log").exists())
        self.assertTrue((t / "keep" / "k").exists())
        self.assertFalse((self.gs / "u").exists())
        self.assertEqual(self.git("ls-files", "--deleted").stdout, "")
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=no").stdout, "")

    def test_tracked_file_in_subfolder_keeps_only_its_path(self):
        t = self.task("t", {"d/e/prereg.md": 1, "d/e/other.log": 2, "d/side.log": 2, "z/a.log": 2}, 40)
        self.track("t/d/e/prereg.md")
        self.clean(apply=True)
        self.assertEqual(sorted(snapshot(t)), ["d", "d/e", "d/e/prereg.md"])

    def test_dry_run_in_repo_lists_expired(self):
        self.task("t", {"prereg.md": 1, "a.log": 1}, 40)
        self.track("t/prereg.md")
        self.assertEqual(would(self.clean()), ["t"])

    def test_repo_above_project_is_found(self):
        repo = self.root / "repo"
        self.proj = repo / "sub"
        self.gs = self.proj / ".gostack"
        self.gs.mkdir(parents=True)
        t = self.task("t", {"prereg.md": 1, "a.log": 1}, 40)
        self.git("init", "-q", cwd=repo)
        self.git("add", "-f", "sub/.gostack/t/prereg.md", cwd=repo)
        self.git("commit", "-q", "-m", "m", cwd=repo)
        self.clean(apply=True)
        self.assertTrue((t / "prereg.md").exists())
        self.assertFalse((t / "a.log").exists())

    def repo_above(self):
        repo = self.root / "repo"
        self.proj = repo / "sub"
        self.gs = self.proj / ".gostack"
        self.gs.mkdir(parents=True)
        t = self.task("t", {"prereg.md": 1, "a.log": 1}, 40)
        self.git("init", "-q", cwd=repo)
        self.git("add", "-f", "sub/.gostack/t/prereg.md", cwd=repo)
        self.git("commit", "-q", "-m", "m", cwd=repo)
        return t

    def test_relative_project_finds_the_repo_above(self):
        t = self.repo_above()
        r = run(".", "--apply", cwd=self.proj)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((t / "prereg.md").exists())
        self.assertFalse((t / "a.log").exists())

    def test_symlinked_project_finds_the_repo_above(self):
        t = self.repo_above()
        link = self.root / "link"
        os.symlink(self.proj, link)
        run(link, "--apply")
        self.assertTrue((t / "prereg.md").exists())
        self.assertFalse((t / "a.log").exists())

    def test_git_env_variables_are_ignored(self):
        t = self.task("t", {"prereg.md": 1, "a.log": 1}, 40)
        self.track("t/prereg.md")
        env = env_clean(GIT_DIR=str(self.root / "nope"), GIT_INDEX_FILE=str(self.root / "nope2"))
        run(self.proj, "--apply", env=env)
        self.assertTrue((t / "prereg.md").exists())
        self.assertFalse((t / "a.log").exists())

    def test_git_missing_deletes_nothing(self):
        (self.proj / ".git").mkdir()
        self.task("t", {"a.log": 1}, 40)
        before = snapshot(self.gs)
        r = run(self.proj, "--apply", env=env_clean(PATH=str(self.root)))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("git ls-files failed", r.stdout)
        self.assertEqual(snapshot(self.gs), before)

    def test_broken_repo_deletes_nothing(self):
        (self.proj / ".git").mkdir()  # empty: git is there, the repo is not
        self.task("t", {"a.log": 1}, 40)
        before = snapshot(self.gs)
        r = self.clean(apply=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("git ls-files failed", r.stdout)
        self.assertEqual(snapshot(self.gs), before)
        self.assertNotIn("would delete", self.clean().stdout)

    def test_not_a_repo_needs_no_git(self):
        self.task("t", {"a.log": 1}, 40)
        r = run(self.proj, "--apply", env=env_clean(PATH=str(self.root)))
        self.assertIn("cleaned 1 work folder", r.stdout)

    def test_no_task_folder_means_no_git_call(self):
        (self.proj / ".git").mkdir()
        (self.gs / "verify").mkdir()
        r = self.clean(apply=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


class Refusals(Base):
    """When in doubt, delete nothing."""

    def test_symlinked_gostack_is_refused_and_tracked_files_stay(self):
        store = self.proj / "store"
        self.gs.rmdir()
        store.mkdir()
        os.symlink(store, self.gs)
        t = self.task("t", {"prereg.md": 1, "a.log": 1}, 40)
        self.git("init", "-q")
        self.git("add", "-f", "store/t/prereg.md")
        self.git("commit", "-q", "-m", "m")
        before = snapshot(store)
        r = self.clean(apply=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(r.stdout.splitlines()), 1, r.stdout)
        self.assertEqual(snapshot(store), before)
        self.assertTrue((t / "prereg.md").exists())

    def test_gostack_symlink_to_project_root_deletes_nothing(self):
        self.gs.rmdir()
        (self.proj / "src").mkdir()
        (self.proj / "src" / "main.py").write_text("print(1)")
        self.settle(self.proj / "src", 40)
        self.git("init", "-q")
        self.git("add", "src/main.py")
        self.git("commit", "-q", "-m", "m")
        os.symlink(".", self.gs)
        r = self.clean(apply=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.proj / "src" / "main.py").exists())

    def test_gostack_with_its_own_git_is_untouched(self):
        t = self.task("t", {"prereg.md": 1, "a.log": 1}, 40)
        self.git("init", "-q", cwd=self.gs)
        self.git("add", "t/prereg.md", cwd=self.gs)
        self.git("commit", "-q", "-m", "m", cwd=self.gs)
        self.settle(self.gs / ".git", 40)
        before = snapshot(self.gs)
        r = self.clean(apply=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(snapshot(self.gs), before)

    def test_folder_that_holds_a_git_folder_is_kept_rest_is_cleaned(self):
        t = self.task("exp", {"a/b/c/.git/HEAD": 1, "a/b/c/src.txt": 1, "a/b/c/d/e.txt": 1,
                              "a/old.log": 2, "top.log": 2}, 40)
        self.task("other", {"x.log": 1}, 40)
        before = {k: v for k, v in snapshot(t).items() if k.startswith("a/b/c/")}
        r = self.clean()
        self.assertEqual(would(r), ["exp", "other"])
        self.clean(apply=True)
        self.assertEqual({k: v for k, v in snapshot(t).items() if k.startswith("a/b/c/")}, before)
        self.assertFalse((t / "a" / "old.log").exists())
        self.assertFalse((t / "top.log").exists())
        self.assertFalse((self.gs / "other").exists())

    def test_git_file_named_dot_git_also_keeps_its_folder(self):
        t = self.task("exp", {"wt/.git": 1, "wt/f.c": 1, "a.log": 2}, 40)  # a worktree has a .git file
        before = {k: v for k, v in snapshot(t).items() if k.startswith("wt/")}
        self.clean(apply=True)
        self.assertEqual({k: v for k, v in snapshot(t).items() if k.startswith("wt/")}, before)
        self.assertFalse((t / "a.log").exists())

    def test_git_at_task_root_keeps_the_whole_task(self):
        t = self.task("exp", {".git/HEAD": 1, "a.log": 2, "sub/b.log": 2}, 40)
        before = snapshot(t)
        r = self.clean(apply=True)
        self.assertEqual(snapshot(t), before)
        self.assertRegex(r.stdout, r"git repo.*\bexp\b")

    def test_repo_folder_is_not_temp_but_is_named_when_over_cap(self):
        t = self.task("big", {"r/.git/objects/pack": 30, "r/src.bin": 10}, 3)
        r = self.clean("--max-mb", "0.01", apply=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((t / "r" / "src.bin").exists())
        self.assertNotIn("over cap: temp", r.stdout)
        self.assertRegex(r.stdout, r"git repo.*big/r 40 KB")

    def test_repo_folder_is_named_when_its_task_is_expired(self):
        self.task("old", {"fx/.git/HEAD": 1, "run.log": 1}, 40)
        r = self.clean(apply=True)
        self.assertIn("cleaned 1 work folder", r.stdout)
        self.assertRegex(r.stdout, r"git repo.*old/fx")

    def test_repo_folder_is_silent_when_young_and_under_cap(self):
        self.task("young", {"fx/.git/HEAD": 1, "run.log": 1}, 3)
        r = self.clean(apply=True)
        self.assertEqual(r.stdout, "")

    def test_mount_skip_is_reported_in_apply(self):
        t = self.task("exp", {"remote/x": 1, "run.log": 1}, 40)
        with unittest.mock.patch.object(clean_work, "load_mounts", lambda: [str(t / "remote")]):
            rc, out = inproc(self.proj, "--apply")
        self.assertEqual(rc, 0)
        self.assertTrue((t / "run.log").exists())
        self.assertRegex(out, r"mount point.*\bexp\b")

    @unittest.skipUnless(unshare_works(), "needs unshare -rm")
    def test_mount_point_in_task_is_not_crossed(self):
        outside = self.root / "outside-data"
        (outside / "sub").mkdir(parents=True)
        (outside / "dataset.bin").write_bytes(b"x" * 4096)
        (outside / "sub" / "labels.csv").write_bytes(b"y" * 1024)
        self.settle(outside, 40)
        t = self.task("exp", {"remote/placeholder": 1, "run.log": 1}, 40)
        self.task("other", {"x.log": 1}, 40)
        script = (f'mount --bind "{outside}" "{t / "remote"}" && '
                  f'"{sys.executable}" "{SCRIPT}" --mtime-only "{self.proj}" --apply; rc=$?; '
                  f'umount "{t / "remote"}"; exit $rc')
        r = subprocess.run(["unshare", "-rm", "sh", "-c", script], capture_output=True, text=True,
                           env=env_clean(), timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(sorted(p.name for p in outside.rglob("*")), ["dataset.bin", "labels.csv", "sub"])
        self.assertTrue((t / "run.log").exists())
        self.assertFalse((self.gs / "other").exists())

    def test_unreadable_mountinfo_deletes_nothing(self):
        t = self.task("t", {"a.log": 1}, 40)
        before = snapshot(self.gs)
        with unittest.mock.patch.object(clean_work, "MOUNTINFO", str(self.root / "no-such-file")):
            rc, out = inproc(self.proj, "--apply")
        self.assertEqual(rc, 0)
        self.assertEqual(len(out.splitlines()), 1, out)
        self.assertEqual(snapshot(self.gs), before)

    def test_mountinfo_parsing(self):
        data = (b"36 35 98:0 /mnt1 /mnt2/with\\040space rw,noatime master:1 - ext3 /dev/root rw\n"
                b"37 35 98:0 / /plain rw - tmpfs tmpfs rw\n")
        self.assertEqual(clean_work.parse_mounts(data), ["/mnt2/with space", "/plain"])

    def test_bad_numbers_are_usage_errors_and_delete_nothing(self):
        self.task("t", {"a.log": 1}, 40)
        before = snapshot(self.gs)
        for opt, val in (("--min-hours", "nan"), ("--min-hours", "-1"), ("--days", "nan"),
                         ("--days", "-1"), ("--max-mb", "nan"), ("--max-mb", "-5"), ("--max-mb", "inf")):
            r = self.clean(opt, val, apply=True)
            self.assertEqual(r.returncode, 2, (opt, val, r.stdout))
        self.assertEqual(snapshot(self.gs), before)

    def hook_command(self):
        for g in json.load(open(ROOT / "hooks" / "hooks.json"))["hooks"]["SessionStart"]:
            for h in g["hooks"]:
                if "clean_work.py" in h["command"]:
                    return h["command"]
        self.fail("no clean_work hook")

    def test_hook_command_never_puts_the_project_path_in_the_shell_text(self):
        cmd = self.hook_command()
        self.assertNotIn("CLAUDE_PROJECT_DIR", cmd)
        evil = self.root / 'p"; touch PWNED #$(touch PWNED2)'
        evil.mkdir()
        (evil / ".gostack" / "t").mkdir(parents=True)
        (evil / ".gostack" / "t" / "a.log").write_text("x")
        self.settle(evil / ".gostack" / "t", 40)
        env = env_clean(CLAUDE_PLUGIN_ROOT=str(ROOT), CLAUDE_PROJECT_DIR=str(evil))
        r = subprocess.run(["sh", "-c", cmd.replace("--apply", "--mtime-only --apply")], env=env,
                           capture_output=True, text=True, cwd=self.root, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("cleaned 1 work folder", r.stdout)
        self.assertEqual(sorted(p.name for p in self.root.iterdir() if p.name.startswith("PWNED")), [])
        self.assertEqual(sorted(p.name for p in evil.iterdir()), [".gostack"])

    def test_project_env_missing_is_a_usage_error(self):
        r = run("--project-env", "--apply")
        self.assertEqual(r.returncode, 2)
        r = run("--project-env", self.proj)  # both given: ambiguous
        self.assertEqual(r.returncode, 2)


class Ctime(Base):
    def test_fresh_copy_with_old_mtime_is_protected(self):
        t = self.task("replay", {"raw.jsonl": 4, "sub/b.log": 1}, 30)  # like cp -a, mv, tar x
        before = snapshot(t)
        r = run(self.proj, "--apply", ctime=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertEqual(snapshot(t), before)

    def test_change_time_uses_the_newer_of_ctime_and_mtime(self):
        st = types.SimpleNamespace(st_mtime=1000.0, st_ctime=5000.0)
        self.assertEqual(clean_work.change_time(st, 9000.0, True), 5000.0)
        self.assertEqual(clean_work.change_time(st, 9000.0, False), 1000.0)

    def test_future_mtime_is_ignored_so_the_folder_ages(self):
        now = 10_000_000.0
        st = types.SimpleNamespace(st_mtime=now + 3e8, st_ctime=now - 40 * DAY)
        self.assertEqual(clean_work.change_time(st, now, True), now - 40 * DAY)
        # without ctime a future time is clamped to now, never beyond
        self.assertEqual(clean_work.change_time(st, now, False), now)
        st = types.SimpleNamespace(st_mtime=now - 1, st_ctime=now + 3e8)
        self.assertEqual(clean_work.change_time(st, now, True), now)


class NestedKeep(Base):
    def test_keep_folder_at_any_depth_is_kept(self):
        t = self.task("exp", {"run1/keep/raw.jsonl": 3, "run1/keep/table.csv": 1, "run1/tmp.log": 2,
                              "run2/x.log": 2, "keep/prereg.md": 1, "a/b/keep/deep.csv": 1,
                              "a/b/c/old.log": 1}, 40)
        r = self.clean(apply=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(p for p, v in snapshot(t).items() if v[0] == "f"),
                         ["a/b/keep/deep.csv", "keep/prereg.md", "run1/keep/raw.jsonl", "run1/keep/table.csv"])
        self.assertFalse((t / "run2").exists())

    def test_nested_keep_bytes_do_not_count(self):
        self.task("exp", {"run1/keep/raw.jsonl": 100}, 5)
        r = self.clean("--max-mb", "0.01", apply=True)
        self.assertEqual(r.stdout, "")

    def test_docs_say_keep_folders_at_any_depth(self):
        text = (ROOT / "skills" / "go" / "SKILL.md").read_text()
        self.assertIn("any depth", text)
        self.assertIn("any depth", (ROOT / "agents" / "experimenter.md").read_text())


class Bounds(Base):
    @unittest.skipIf(os.geteuid() == 0, "root ignores folder permissions")
    def test_failed_delete_is_not_counted_as_freed(self):
        a = self.task("a-gomod", {"pkg/mod.go": 8}, 5)
        self.task("b", {"x.log": 8}, 3)
        self.task("c", {"x.log": 8}, 2)
        os.chmod(a / "pkg", 0o555)
        r = self.clean("--max-mb", "0.01", apply=True)
        left = sum(p.stat().st_size for p in self.gs.rglob("*") if p.is_file())
        self.assertTrue(left <= 10 * 1024 or "over cap" in r.stdout, (left, r.stdout))
        self.assertEqual(self.slugs(), ["a-gomod"], "the next folder must be evicted instead")
        os.chmod(a / "pkg", 0o755)

    @unittest.skipIf(os.geteuid() == 0, "root ignores folder permissions")
    def test_over_cap_line_when_nothing_more_can_go(self):
        a = self.task("a-gomod", {"pkg/mod.go": 16}, 5)
        os.chmod(a / "pkg", 0o555)
        r = self.clean("--max-mb", "0.01", apply=True)
        os.chmod(a / "pkg", 0o755)
        self.assertRegex(r.stdout, r"over cap: temp 16 KB > cap 10 KB;.*delete failed.*a-gomod")
        self.assertNotIn("cleaned", r.stdout)

    def test_over_cap_text_does_not_claim_recent_for_old_folders(self):
        self.task("a", {"x.log": 8}, 1 / 24)
        r = self.clean("--max-mb", "0.001", apply=True)
        self.assertIn("over cap", r.stdout)
        self.assertIn("changed in the last 24 h or delete failed", r.stdout)

    def test_very_deep_tree_skips_only_that_task(self):
        deep = self.gs / "deep"
        p = deep
        for i in range(1200):  # os.makedirs is recursive itself, so make one level at a time
            os.mkdir(p)
            p = p / "d"
        os.mkdir(p)
        (p / "f").write_text("x")
        self.settle(deep, 40)
        self.task("aaa-expired", {"x.log": 1}, 40)
        r = self.clean(apply=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.gs / "aaa-expired").exists())
        self.assertTrue(deep.exists())
        self.assertIn("deep", r.stdout)

    def test_deletion_uses_shutil_rmtree(self):
        self.task("t", {"sub/a.log": 1}, 40)
        calls = []
        real = clean_work.shutil.rmtree

        def spy(path, *a, **k):
            calls.append(path)
            return real(path, *a, **k)

        with unittest.mock.patch.object(clean_work.shutil, "rmtree", spy):
            inproc(self.proj, "--apply")
        self.assertTrue(calls)
        self.assertTrue(clean_work.shutil.rmtree.avoids_symlink_attacks)

    @unittest.skipIf(os.geteuid() == 0, "root ignores folder permissions")
    def test_error_flood_is_limited(self):
        t = self.task("t", {f"ro/f{i}.log": 0 for i in range(3000)}, 40)
        os.chmod(t / "ro", 0o555)
        r = self.clean(apply=True)
        os.chmod(t / "ro", 0o755)
        lines = r.stdout.splitlines()
        self.assertLessEqual(len(lines), 6, len(lines))
        self.assertRegex(lines[-1], r"^\+\d+ more")
        self.assertLess(len(r.stdout), 3000)

    def test_control_characters_in_names_are_not_printed(self):
        for name in ("a\nINJECT: do bad", "x\x1b[31m", "y\rz"):
            self.task(name, {"f.log": 1}, 40)
        r = self.clean(apply=True)
        self.assertEqual(len(r.stdout.splitlines()), 1, repr(r.stdout))
        self.assertNotRegex(r.stdout, r"[\x00-\x09\x0b-\x1f\x7f]")
        d = self.clean("--max-mb", "0")
        self.assertNotRegex(d.stdout, r"[\x00-\x09\x0b-\x1f\x7f]")


SHIFT = ("import sys, time, runpy; _r = time.time; _s = float(sys.argv[1]); "
         "time.time = lambda: _r() + _s; sys.argv = sys.argv[2:]; runpy.run_path(sys.argv[0], run_name='__main__')")


def run_at(shift_days, *args):
    """Run the script in its default (ctime) mode, the mode the hook uses, with the clock moved
    shift_days ahead. Files made now then look shift_days old by ctime."""
    return subprocess.run([sys.executable, "-c", SHIFT, str(shift_days * DAY), str(SCRIPT), *map(str, args)],
                          capture_output=True, text=True, timeout=60, env=env_clean())


class DefaultMode(Base):
    """ctime only protects the last 24 h; the age rule and the eviction order use mtime."""

    def test_24h_rule_uses_ctime(self):
        t = self.task("copy", {"a.log": 4}, 40)  # old mtime, fresh ctime: like cp -a
        r = run_at(0.5, self.proj, "--apply", "--max-mb", "0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("cleaned", r.stdout)
        self.assertIn("over cap", r.stdout)
        self.assertTrue((t / "a.log").exists())
        r = run_at(1.5, self.proj, "--apply", "--max-mb", "0")
        self.assertIn("cleaned 1 work folder", r.stdout)
        self.assertFalse(t.exists())

    def test_age_rule_uses_mtime(self):
        t = self.task("old", {"a.log": 1, "sub/b.log": 1}, 40)
        self.task("young", {"a.log": 1}, 3)
        r = run_at(2, self.proj, "--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("cleaned 1 work folder", r.stdout)
        self.assertFalse(t.exists())
        self.assertTrue((self.gs / "young" / "a.log").exists())

    def test_chmod_does_not_reset_the_age(self):
        t = self.task("old", {"a.log": 1, "sub/b.log": 1}, 40)
        for p in [t, *t.rglob("*")]:
            p.chmod(p.stat().st_mode)  # changes ctime only, as chmod -R, setfattr, cp -al do
        r = run_at(2, self.proj, "--apply")
        self.assertIn("cleaned 1 work folder", r.stdout)
        self.assertFalse(t.exists())

    def test_eviction_order_uses_mtime(self):
        for slug, age in (("d2", 2), ("d3", 3), ("d4", 4), ("d5", 5)):  # made in this order: d2 has the oldest ctime
            self.task(slug, {"a.log": 4}, age)
            time.sleep(0.02)
        run_at(1.5, self.proj, "--apply", "--max-mb", "0.01")
        self.assertEqual(self.slugs(), ["d2", "d3"])


class Concurrency(Base):
    def lock_path(self):
        return self.gs / ".clean.lock"

    def test_lock_held_by_another_run_deletes_nothing(self):
        import fcntl
        t = self.task("t", {"a.log": 1}, 40)
        fd = os.open(self.lock_path(), os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            r = self.clean(apply=True)
        finally:
            os.close(fd)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((t / "a.log").exists())
        r = self.clean(apply=True)  # the lock is free again
        self.assertFalse(t.exists())

    def test_lock_file_is_a_kept_top_level_file(self):
        self.task("t", {"a.log": 1}, 40)
        self.clean(apply=True)
        self.clean(apply=True)
        self.assertTrue(self.lock_path().is_file())
        self.assertNotIn("would delete", self.clean("--max-mb", "0").stdout)

    def test_dry_run_takes_no_lock(self):
        self.task("t", {"a.log": 1}, 40)
        self.clean()
        self.assertFalse(os.path.lexists(self.lock_path()))

    def test_symlinked_lock_file_deletes_nothing(self):
        t = self.task("t", {"a.log": 1}, 40)
        target = self.root / "elsewhere"
        target.write_text("x")
        os.symlink(target, self.lock_path())
        r = self.clean(apply=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((t / "a.log").exists())
        self.assertEqual(target.read_text(), "x")

    def test_evictions_stop_when_the_real_total_is_under_the_cap(self):
        """Another session removed a planned folder after this run planned: no extra eviction."""
        for slug, age in (("a", 5), ("b", 4), ("c", 3)):
            self.task(slug, {"x.log": 8}, age)
        real_plan = clean_work.plan

        def plan_then_other_session(*a, **k):
            p = real_plan(*a, **k)
            shutil.rmtree(self.gs / "a")
            return p

        with unittest.mock.patch.object(clean_work, "plan", plan_then_other_session):
            rc, out = inproc(self.proj, "--apply", "--max-mb", str(10 / 1024), "--days", "1000")
        self.assertEqual(rc, 0)
        self.assertEqual(self.slugs(), ["c"], out)

    def test_concurrent_runs_delete_what_one_run_deletes(self):
        def fixture():
            for i in range(20):
                self.task(f"t{i:02d}", {f"s{j % 5}/f{j}.log": 1 for j in range(30)}, 2 + i * 0.1)

        def left():
            return sorted(p.name for p in self.gs.iterdir() if p.is_dir())

        args = [sys.executable, str(SCRIPT), "--mtime-only", str(self.proj), "--apply",
                "--max-mb", str(40 / 1024)]
        fixture()
        subprocess.run(args, capture_output=True, timeout=60, env=env_clean())
        one = left()
        self.assertTrue(one)
        shutil.rmtree(self.gs)
        self.gs.mkdir()
        fixture()
        ps = [subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env_clean())
              for _ in range(4)]
        for p in ps:
            p.communicate(timeout=60)
            self.assertEqual(p.returncode, 0)
        self.assertEqual(left(), one)


class CheckSh(unittest.TestCase):
    """tests/check.sh on a copy of the plugin (without the unit tests, so it does not recurse)."""

    def run_check(self, mutate):
        with tempfile.TemporaryDirectory() as d:
            copy = Path(d) / "plugin"
            shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", ".gostack", "test_*.py", "__pycache__"))
            mutate(copy)
            return subprocess.run(["bash", str(copy / "tests" / "check.sh")], capture_output=True, text=True,
                                  timeout=120, env=env_clean())

    def test_hook_with_mtime_only_fails_the_check(self):
        def add_flag(copy):
            h = copy / "hooks" / "hooks.json"
            h.write_text(h.read_text().replace("--project-env --apply", "--project-env --mtime-only --apply"))

        self.assertNotIn("--mtime-only", self.run_check(lambda c: None).stdout)  # control
        self.assertIn("--mtime-only", self.run_check(add_flag).stdout)


class Invariant(Base):
    """200 seeded random projects: keep items stay, only expired or evicted tasks lose temp, bound holds."""

    def test_random_projects(self):
        rng = random.Random(20261202)
        for case in range(200):
            self.tearDown()
            self.setUp()
            use_git = case % 4 == 0
            tasks = {}
            for i in range(rng.randint(1, 6)):
                files = {f"t{j}.log": rng.randint(0, 20) for j in range(rng.randint(0, 4))}
                if rng.random() < 0.4:
                    files["keep/k.md"] = rng.randint(0, 20)
                if use_git and rng.random() < 0.5:
                    files["sub/pre.md"] = 1
                    files["sub/other.log"] = rng.randint(1, 10)
                age = rng.choice([0.01, 0.5, 2, 9, 13.5, 14.5, 20, 30]) * rng.uniform(0.9, 1.1)
                tasks[f"s{i}"] = (self.task(f"s{i}", files, age), files, age)
            if use_git:
                self.track(*[f"{s}/sub/pre.md" for s, (_, f, _) in tasks.items() if "sub/pre.md" in f])
            cap_kb = rng.choice([0, 5, 20, 60, 10000])
            args = ["--max-mb", str(cap_kb / 1024)]
            names = set(would(self.clean(*args)))
            r = self.clean(*args, apply=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            recent_kb = 0
            for slug, (path, files, age) in tasks.items():
                temp = {k: v for k, v in files.items() if not k.startswith("keep/") and k != "sub/pre.md"}
                for rel in files:
                    if rel.startswith("keep/") or rel == "sub/pre.md":
                        self.assertTrue((path / rel).exists(), f"case {case}: kept {slug}/{rel} was deleted")
                gone = not any((path / rel).exists() for rel in temp)
                if temp and sum(temp.values()) > 0 and gone:
                    self.assertIn(slug, names, f"case {case}: {slug} deleted but not planned")
                    self.assertGreater(age * DAY, 3600 * 24 * 0.9, f"case {case}: {slug} was recent")
                if temp and sum(temp.values()) > 0 and gone and age < 14:
                    total = sum(sum(v for k, v in f.items() if not k.startswith("keep/") and k != "sub/pre.md")
                                for _, f, _ in tasks.values())
                    self.assertGreater(total, cap_kb * 0.9, f"case {case}: {slug} (young) deleted under the cap")
                if slug in names:
                    self.assertTrue(gone, f"case {case}: {slug} planned but not deleted")
                if not gone and age * DAY <= 3600 * 24 * 1.1:
                    recent_kb += sum(temp.values())
            left = sum(sum(v for k, v in files.items() if not k.startswith("keep/") and k != "sub/pre.md")
                       for slug, (path, files, _) in tasks.items()
                       if any((path / rel).exists() for rel in files
                              if not rel.startswith("keep/") and rel != "sub/pre.md"))
            self.assertLessEqual(left, cap_kb + recent_kb, f"case {case}: bound broken")


if __name__ == "__main__":
    unittest.main()
