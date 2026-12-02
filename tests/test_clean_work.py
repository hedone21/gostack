"""Tests for scripts/clean_work.py. Run: python3 -m unittest discover -s tests -p 'test_*.py'

Every test builds its own project in a temp folder and passes PROJECT explicitly.
Files are a few KB. Large symlink targets are sparse files (no RAM use).
"""
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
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

    def test_gostack_symlink_is_resolved_once(self):
        real = self.root / "bigdisk"
        real.mkdir()
        self.gs.rmdir()
        os.symlink(real, self.gs)
        self.task("stale", {"a.log": 1}, 40)
        self.assertEqual(would(self.clean()), ["stale"])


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

    def test_nested_keep_is_not_special(self):
        t = self.task("t", {"sub/keep/a": 1}, 40)
        self.clean(apply=True)
        self.assertFalse(t.exists())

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
