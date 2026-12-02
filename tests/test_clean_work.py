"""Tests for scripts/clean_work.py. Run: python3 -m unittest discover -s tests -p 'test_*.py'

Every test builds its own project in a temp folder and passes PROJECT explicitly.
Files are a few KB. Large symlink targets are sparse files (no RAM use).
"""
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "clean_work.py"
DAY = 86400


def env_clean(**extra):
    env = {k: v for k, v in os.environ.items()
           if k != "CLAUDE_PROJECT_DIR" and not k.startswith("GIT_")}
    env.update(extra)
    return env


def run(*args, env=None, cwd=None):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True,
                          text=True, timeout=60, env=env or env_clean(), cwd=cwd)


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

    def clean(self, *args, apply=False):
        extra = ["--apply"] if apply else []
        return run(self.proj, *extra, *args)

    def slugs(self):
        return sorted(p.name for p in self.gs.iterdir() if p.is_dir() and not p.is_symlink())


class Usage(Base):
    def test_no_gostack_is_silent(self):
        (self.root / ".gostack").mkdir()  # parent folder: must not be touched
        self.task("x", {"a": 1}, 100)
        import shutil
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

    def test_gostack_symlink_is_resolved_once(self):
        real = self.root / "bigdisk"
        real.mkdir()
        self.gs.rmdir()
        os.symlink(real, self.gs)
        self.task("stale", {"a.log": 1}, 40)
        self.assertEqual(would(self.clean()), ["stale"])


if __name__ == "__main__":
    unittest.main()
