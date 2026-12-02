"""Tests for scripts/work.py. Run: python3 -m unittest discover -s tests -p 'test_*.py'

Every test works in a temp fixture project and a temp notes base (GOSTACK_NOTES_BASE).
The helper `run` needs a cwd and refuses a cwd inside this repo, so no test can run
`start`, `sweep` or `end` on the real project.
"""
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "work.py"
DAY = 24 * 3600
SHIFT = 3 * DAY  # sweep tests run the script 3 days ahead, so files made now are 3 days old by ctime
KEYS = ("notes", "big", "rust", "cpp", "prereg")


def git(cwd, *args, env=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    e.update(env or {})
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, env=e,
                          capture_output=True, text=True, check=True).stdout


def write(path, data=b"x"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode())
    return path


def repo(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q")
    write(path / "src" / "main.py", "print(1)\n")
    git(path, "add", "src/main.py")
    git(path, "commit", "-qm", "init")
    return path


def snap(path):
    """Relative path -> (kind, bytes or link target), walked without following symlinks. A top-level .git is skipped."""
    path = Path(path)
    out = {}
    for dp, dns, fns in os.walk(path, followlinks=False):
        if dp == str(path) and ".git" in dns:
            dns.remove(".git")
        for n in dns + fns:
            p = Path(dp) / n
            rel = str(p.relative_to(path))
            if p.is_symlink():
                out[rel] = ("link", os.readlink(p))
            elif p.is_dir():
                out[rel] = ("dir", None)
            else:
                out[rel] = ("file", p.read_bytes())
    return out


def age(path, days):
    """Set the mtime of the path and of every entry under it to now minus `days` (no symlink following)."""
    t = time.time() - days * DAY
    path = str(path)
    for dp, dns, fns in os.walk(path, topdown=False, followlinks=False):
        for n in dns + fns:
            os.utime(os.path.join(dp, n), (t, t), follow_symlinks=False)
    os.utime(path, (t, t), follow_symlinks=False)


def fresh(path, shift=SHIFT):
    """Make the path, and every entry under it, look changed just now to a script whose clock runs `shift` ahead."""
    t = time.time() + shift
    for dp, dns, fns in os.walk(str(path), followlinks=False):
        for n in dns + fns:
            os.utime(os.path.join(dp, n), (t, t), follow_symlinks=False)
    os.utime(str(path), (t, t), follow_symlinks=False)


def can_unshare():
    try:
        return subprocess.run(["unshare", "-rm", "true"], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.T = Path(self.tmp.name).resolve()
        self.base = self.T / "notes-base"
        self.out = self.T / "OUT"
        write(self.out / "o.txt", "outside")
        write(self.out / "h", "hard")

    def tearDown(self):
        self.tmp.cleanup()

    def env(self, extra=None, base=None):
        e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        e["GOSTACK_NOTES_BASE"] = str(self.base if base is None else base)
        e.update(extra or {})
        return e

    def argv(self, args, shift=0):
        """The command. With shift (seconds), the clock of the script runs that far ahead: the only way to age
        ctime, which no tool can set. The wrapper lives in the test; work.py has no switch for it."""
        if not shift:
            return [sys.executable, str(SCRIPT), *args]
        code = ("import runpy, sys, time\nt = time.time\nd = float(sys.argv[1])\ntime.time = lambda: t() + d\n"
                "sys.argv = sys.argv[2:]\nrunpy.run_path(sys.argv[0], run_name='__main__')")
        return [sys.executable, "-c", code, str(shift), str(SCRIPT), *args]

    def run_work(self, args, cwd, env=None, base=None, shift=0):
        cwd = Path(cwd)
        self.assertFalse(cwd.resolve().is_relative_to(ROOT), "a test must never run work.py in the real repo")
        return subprocess.run(self.argv(args, shift), cwd=cwd, env=self.env(env, base),
                              capture_output=True, text=True, timeout=120)

    def start(self, slug, cwd, env=None):
        r = self.run_work(["start", slug], cwd, env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        d = {}
        for line in r.stdout.splitlines():
            m = re.match(r"(%s)=(.*)$" % "|".join(KEYS), line)
            if m:
                d[m.group(1)] = Path(m.group(2))
        self.assertEqual(set(d), set(KEYS), r.stdout)
        return d

    def fixture(self, name="proj", slug="x"):
        """The fixture of design section 4.2. Returns (project, paths printed by start)."""
        p = repo(self.T / name)
        write(p / ".gostack" / "verify" / "index.md", "verify")
        write(p / ".gostack" / "style" / "pptx.md", "style")
        write(p / ".gostack" / "prereg" / f"{slug}.md", "prereg")
        git(p, "add", "-f", f".gostack/prereg/{slug}.md")
        git(p, "commit", "-qm", "prereg")
        write(p / ".gostack" / "audit" / "old.md", "old")
        paths = self.start(slug, p)
        big = paths["big"]
        write(big / "raw.log", "log")
        write(big / "sub" / "data.bin", b"\0" * 100)
        os.symlink(self.out, big / "link")
        os.link(self.out / "h", big / "hard")
        for other in ("xy", "y"):
            write(p / ".gostack" / "big" / other / "f", other)
        write(paths["rust"] / "a", "a")
        write(p / "target" / "scratch" / "gostack-xy" / "f", "xy")
        write(p / "target" / "scratch" / "mine" / "f", "mine")
        write(p / "target" / "debug" / "b", "b")
        write(paths["cpp"] / "c", "c")
        write(p / "build-gostack-xy" / "f", "xy")
        write(p / "build-foo" / "f", "foo")
        write(paths["notes"] / "summary.md", "# summary\n")
        write(paths["notes"] / "design.md", "design")
        return p, paths

    def task_dirs(self, p, slug="x"):
        return [p / ".gostack" / "big" / slug, p / "target" / "scratch" / f"gostack-{slug}", p / f"build-gostack-{slug}"]

    def without_task(self, before, p, slug="x"):
        gone = [str(d.relative_to(p)) for d in self.task_dirs(p, slug)]
        return {k: v for k, v in before.items() if not any(k == g or k.startswith(g + "/") for g in gone)}


class TestPaths(Base):
    """(a) The work folder of a repo."""

    def test_same_folder_name_and_slug_in_two_repos_differ(self):
        a = repo(self.T / "a" / "proj")
        b = repo(self.T / "b" / "proj")
        pa, pb = self.start("s", a), self.start("s", b)
        self.assertNotEqual(pa["notes"], pb["notes"])
        for p in (pa, pb):
            self.assertEqual(p["notes"].parent.parent, self.base)
            self.assertTrue(p["notes"].parent.name.startswith("proj-"))
        self.assertEqual(pa["big"], a / ".gostack" / "big" / "s")

    def test_same_repo_same_paths_from_any_path(self):
        root = repo(self.T / "root")
        (root / "src" / "deep").mkdir(parents=True)
        link = self.T / "L"
        os.symlink(root, link)
        got = [self.start("s", c) for c in (root, root / "src" / "deep", link, link / "src")]
        for g in got:
            self.assertEqual(g, got[0])
        self.assertTrue(str(got[0]["big"]).startswith(str(root.resolve())))

    def test_same_repo_same_paths_in_new_processes(self):
        root = repo(self.T / "root")
        self.assertEqual(self.start("s", root), self.start("s", root))

    def test_worktree_has_its_own_paths(self):
        root = repo(self.T / "root")
        git(root, "worktree", "add", "-q", str(self.T / "wt"))
        wt = self.T / "wt"
        a, b, c = self.start("s", root), self.start("s", wt), self.start("s", wt / "src")
        self.assertNotEqual(a["notes"], b["notes"])
        self.assertNotEqual(a["big"], b["big"])
        self.assertEqual(b, c)
        self.assertEqual(b["big"], wt / ".gostack" / "big" / "s")

    def test_non_git_folder_uses_its_real_path(self):
        plain = self.T / "plain"
        plain.mkdir()
        link = self.T / "plink"
        os.symlink(plain, link)
        a, b = self.start("s", plain), self.start("s", link)
        self.assertEqual(a, b)
        self.assertEqual(a["big"], plain / ".gostack" / "big" / "s")

    def test_git_env_does_not_change_paths(self):
        root = repo(self.T / "root")
        other = repo(self.T / "other")
        plain = self.start("s", root)
        env = {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)}
        self.assertEqual(plain, self.start("s", root, env))

    def test_bad_slug_exit_2_touches_nothing(self):
        root = repo(self.T / "root")
        before = snap(root)
        for slug in ["", ".", "..", "a/b", "../x", "/abs", "-a", "A", "a b", "a\nb", "a.b", "a" * 41]:
            for cmd in (["start", slug], ["end", slug, "--apply"]):
                r = self.run_work(cmd, root)
                self.assertEqual(r.returncode, 2, (cmd, r.stdout, r.stderr))
        self.assertFalse(self.base.exists())
        self.assertEqual(snap(root), before)
        self.assertEqual(self.run_work(["start", "a" * 40], root).returncode, 0)

    def test_unknown_command_exit_2(self):
        root = repo(self.T / "root")
        self.assertEqual(self.run_work(["frob"], root).returncode, 2)
        self.assertEqual(self.run_work([], root).returncode, 2)

    def test_notes_base_must_be_a_real_folder(self):
        root = repo(self.T / "root")
        target = self.T / "target"
        target.mkdir()
        link = self.T / "baselink"
        os.symlink(target, link)
        r = self.run_work(["start", "s"], root, base=link)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(list(target.iterdir()), [])
        f = write(self.T / "basefile", "x")
        r = self.run_work(["start", "s"], root, base=f)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(f.read_bytes(), b"x")

    def test_notes_folders_are_private(self):
        root = repo(self.T / "root")
        p = self.start("s", root)
        for d in (self.base, p["notes"].parent, p["notes"]):
            self.assertEqual(d.stat().st_mode & 0o777, 0o700, d)

    def test_repo_name_is_cleaned(self):
        root = repo(self.T / "my proj\tä")
        p = self.start("s", root)
        self.assertRegex(p["notes"].parent.name, r"[A-Za-z0-9._-]+-[0-9a-f]{12}")
        self.assertRegex(p["notes"].parent.name, r"my_proj__")

    def test_start_prints_the_rule_line_and_six_lines(self):
        root = repo(self.T / "root")
        r = self.run_work(["start", "s"], root)
        lines = r.stdout.splitlines()
        self.assertEqual([l.split("=")[0] for l in lines[-6:-1]], list(KEYS))
        self.assertTrue(lines[-1].startswith("rule: notes is in RAM."))
        self.assertIn("summary*", lines[-1])

    def test_rule_line_says_a_repo_in_big_is_deleted_with_it(self):
        root = repo(self.T / "root")
        r = self.run_work(["start", "s"], root)
        self.assertIn("A repo inside big is deleted with it", r.stdout.splitlines()[-1])

    def test_start_makes_the_tmp_folder_the_rule_names(self):
        root = repo(self.T / "root")
        p = self.start("s", root)
        self.assertTrue((p["big"] / "tmp").is_dir())

    def test_start_warns_when_the_slug_has_notes_from_an_earlier_task(self):
        root = repo(self.T / "root")
        p = self.start("s", root)
        r = self.run_work(["start", "s"], root)
        self.assertNotIn("slug reused", r.stdout)
        write(p["notes"] / "design.md", "earlier task")
        write(p["big"] / "data", "earlier data")
        before, nb = snap(root), snap(p["notes"])
        r = self.run_work(["start", "s"], root)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual([l for l in r.stdout.splitlines() if "slug reused" in l],
                         ["gostack: slug reused; notes from an earlier task are there"])
        self.assertEqual(snap(p["notes"]), nb)
        self.assertEqual({k: v for k, v in snap(root).items() if k in before}, before)

    def test_start_says_when_target_is_a_symlink(self):
        root = repo(self.T / "root")
        os.symlink(self.out, root / "target")
        r = self.run_work(["start", "s"], root)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn(f"gostack: not deleted: {root / 'target' / 'scratch' / 'gostack-s'} (target is a symlink)",
                      r.stdout.splitlines())
        self.assertEqual(snap(self.out), {"o.txt": ("file", b"outside"), "h": ("file", b"hard")})

    def test_start_output_is_capped_and_clean(self):
        root = repo(self.T / "root")
        big = root / ".gostack" / "big"
        big.mkdir(parents=True)
        for i in range(60):
            os.symlink(self.out, big / f"l{i}")
            os.utime(big / f"l{i}", (time.time(), time.time()), follow_symlinks=False)
        r = self.run_work(["start", "z"], root, shift=SHIFT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lines = r.stdout.splitlines()
        self.assertLessEqual(len([l for l in lines if l.startswith("gostack:")]), 6, r.stdout)
        self.assertIn("gostack: +", r.stdout)
        self.assertEqual([l.split("=")[0] for l in lines[-6:-1]], list(KEYS))

    def test_start_refuses_a_path_with_a_newline(self):
        root = repo(self.T / "a\nb")
        r = self.run_work(["start", "s"], root)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertFalse((root / ".gostack").exists())


class TestEnd(Base):
    """(b) `end` deletes only the task's folders and the non-summary notes."""

    def test_end_deletes_only_the_three_folders_of_the_task(self):
        p, paths = self.fixture()
        before, out_before = snap(p), snap(self.out)
        r = self.run_work(["end", "x", "--apply"], p)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(snap(p), self.without_task(before, p))
        self.assertEqual(snap(self.out), out_before)
        self.assertEqual((self.out / "h").read_bytes(), b"hard")
        for line in git(p, "status", "--porcelain").splitlines():
            self.assertNotIn("D", line[:2], line)
        self.assertTrue((p / ".gostack" / "prereg" / "x.md").exists())
        self.assertTrue((p / "src" / "main.py").exists())

    def test_end_dry_run_changes_nothing(self):
        p, paths = self.fixture()
        before, out_before, notes_before = snap(p), snap(self.out), snap(paths["notes"])
        r = self.run_work(["end", "x"], p)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(snap(p), before)
        self.assertEqual(snap(self.out), out_before)
        self.assertEqual(snap(paths["notes"]), notes_before)
        for needle in (".gostack/big/x", "target/scratch/gostack-x", "build-gostack-x"):
            self.assertTrue(any("would delete" in l and needle in l for l in r.stdout.splitlines()), (needle, r.stdout))

    def test_end_refuses_symlinks_all_or_nothing(self):
        def big_link(p, paths):
            shutil.rmtree(paths["big"])
            os.symlink(self.out, paths["big"])
            return []

        def moved(rel_parts, name):
            def f(p, paths):
                src = p.joinpath(*rel_parts)
                dst = self.T / name
                shutil.move(str(src), str(dst))
                os.symlink(dst, src)
                return [dst]
            return f

        def cpp_link(p, paths):
            shutil.rmtree(paths["cpp"])
            os.symlink(self.out, paths["cpp"])
            return []

        cases = {"big/x": big_link, ".gostack/big": moved((".gostack", "big"), "el1"),
                 ".gostack": moved((".gostack",), "el2"), "build-gostack-x": cpp_link,
                 "target": moved(("target",), "el3")}
        for i, (name, make) in enumerate(cases.items()):
            with self.subTest(name):
                p, paths = self.fixture(f"p{i}")
                extra = make(p, paths)
                before = snap(p)
                others = [snap(self.out), snap(paths["notes"])] + [snap(e) for e in extra]
                r = self.run_work(["end", "x", "--apply"], p)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertEqual(snap(p), before)
                self.assertEqual([snap(self.out), snap(paths["notes"])] + [snap(e) for e in extra], others)

    def test_end_target_symlink_without_task_folder_is_fine(self):
        p, paths = self.fixture()
        shutil.rmtree(paths["rust"])
        shutil.rmtree(p / "target" / "scratch" / "gostack-xy")
        el = self.T / "elsewhere"
        shutil.move(str(p / "target"), str(el))
        os.symlink(el, p / "target")
        el_before = snap(el)
        r = self.run_work(["end", "x", "--apply"], p)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(paths["big"].exists())
        self.assertFalse(paths["cpp"].exists())
        self.assertEqual(snap(el), el_before)

    def test_end_refuses_tracked_files_inside(self):
        p, paths = self.fixture()
        git(p, "add", "-f", ".gostack/big/x/raw.log")
        other = repo(self.T / "other")
        for env in (None, {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)}):
            before = snap(p)
            r = self.run_work(["end", "x", "--apply"], p, env)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertEqual(snap(p), before)
            self.assertIn("track", r.stdout)

    @unittest.skipUnless(can_unshare(), "unshare -rm does not work here")
    def test_end_refuses_a_mount_inside(self):
        p, paths = self.fixture()
        (paths["big"] / "m").mkdir()
        before, out_before = snap(p), snap(self.out)
        cmd = f'mount --bind "{self.out}" "{paths["big"] / "m"}" && exec "{sys.executable}" "{SCRIPT}" end x --apply'
        r = subprocess.run(["unshare", "-rm", "sh", "-c", cmd], cwd=p, env=self.env(), capture_output=True,
                           text=True, timeout=120)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("mount", r.stdout)
        self.assertEqual(snap(p), before)
        self.assertEqual(snap(self.out), out_before)

    def test_end_needs_the_summary_first(self):
        def none(s): s.unlink()
        def empty(s): s.write_bytes(b"")
        def link(s):
            s.unlink()
            os.symlink(self.out / "o.txt", s)
        def folder(s):
            s.unlink()
            s.mkdir()
        for i, mk in enumerate((none, empty, link, folder)):
            with self.subTest(mk.__name__):
                p, paths = self.fixture(f"p{i}")
                mk(paths["notes"] / "summary.md")
                before, nb, ob = snap(p), snap(paths["notes"]), snap(self.out)
                r = self.run_work(["end", "x", "--apply"], p)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("summary.md", r.stdout)
                self.assertEqual((snap(p), snap(paths["notes"]), snap(self.out)), (before, nb, ob))

    def test_end_refuses_summary_files_over_the_cap(self):
        p, paths = self.fixture()
        write(paths["notes"] / "summary.md", b"a" * ((1 << 20) + 1))
        before, nb = snap(p), snap(paths["notes"])
        r = self.run_work(["end", "x", "--apply"], p)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual((snap(p), snap(paths["notes"])), (before, nb))
        write(paths["notes"] / "summary.md", b"a" * (1 << 19))
        write(paths["notes"] / "summary-b.csv", b"b" * ((1 << 19) + 1))
        r = self.run_work(["end", "x", "--apply"], p)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(snap(p), before)

    def test_end_bad_slug_deletes_nothing(self):
        p, paths = self.fixture()
        before = snap(p)
        r = self.run_work(["end", "..", "--apply"], p)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(snap(p), before)

    def test_end_twice(self):
        p, paths = self.fixture()
        self.assertEqual(self.run_work(["end", "x", "--apply"], p).returncode, 0)
        r = self.run_work(["end", "x", "--apply"], p)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("nothing to delete", r.stdout)

    def test_end_from_another_project_deletes_nothing(self):
        p, paths = self.fixture()
        other = repo(self.T / "other")
        before, nb = snap(p), snap(paths["notes"])
        r = self.run_work(["end", "x", "--apply"], other)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual((snap(p), snap(paths["notes"])), (before, nb))

    def test_end_from_a_subfolder_is_the_same_task(self):
        p, paths = self.fixture()
        before = snap(p)
        r = self.run_work(["end", "x", "--apply"], p / "src")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(snap(p), self.without_task(before, p))

    def test_end_stops_when_a_delete_fails_and_keeps_the_rest(self):
        if os.getuid() == 0:
            self.skipTest("root deletes everything")
        p, paths = self.fixture()
        write(paths["big"] / "ro" / "f", "f")
        (paths["big"] / "ro").chmod(0o555)
        try:
            r = self.run_work(["end", "x", "--apply"], p)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("could not delete", r.stdout)
            self.assertTrue((paths["rust"] / "a").exists())
            self.assertTrue((paths["cpp"] / "c").exists())
            self.assertTrue((paths["notes"] / "design.md").exists())
            self.assertTrue((p / "src" / "main.py").exists())
        finally:
            (paths["big"] / "ro").chmod(0o755)

    def test_end_a_file_in_place_of_a_parent_means_absent(self):
        p, paths = self.fixture()
        shutil.rmtree(paths["rust"].parent.parent)
        write(p / "target", "i am a file")
        r = self.run_work(["end", "x", "--apply"], p)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((p / "target").read_bytes(), b"i am a file")
        self.assertFalse(paths["big"].exists())
        self.assertFalse(paths["cpp"].exists())

    def test_end_asks_the_outer_repo_when_a_nested_repo_is_the_project(self):
        # review2 a6: the nearest .git is a nested repo; the outer repo tracks a file in its big folder
        outer = repo(self.T / "outer")
        inner = outer / "inner"
        write(inner / ".gostack" / "big" / "x" / "tracked-by-outer.txt", "outer's file")
        git(outer, "add", "-f", "inner/.gostack/big/x/tracked-by-outer.txt")
        git(outer, "commit", "-qm", "outer tracks")
        git(inner, "init", "-q")
        paths = self.start("x", inner)
        write(paths["notes"] / "summary.md", "s")
        before = snap(inner)
        r = self.run_work(["end", "x", "--apply"], inner)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("track", r.stdout)
        self.assertEqual(snap(inner), before)
        self.assertEqual(git(outer, "status", "--porcelain").count(" D "), 0)

    def test_end_failed_delete_names_only_what_is_left(self):
        if os.getuid() == 0:
            self.skipTest("root deletes everything")
        p, paths = self.fixture()
        write(paths["rust"] / "ro" / "f", "f")
        (paths["rust"] / "ro").chmod(0o555)
        try:
            r = self.run_work(["end", "x", "--apply"], p)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertFalse(paths["big"].exists())
            left = re.search(r"Left: ([^;\n]*)", r.stdout).group(1)
            self.assertEqual(left, "rust, cpp")
        finally:
            (paths["rust"] / "ro").chmod(0o755)

    def test_end_output_is_capped_and_clean(self):
        p, paths = self.fixture()
        for i in range(200):
            write(paths["notes"] / f"n{i}.md", "n")
        write(paths["notes"] / "bad\x1b[31m\nname", "n")
        r = self.run_work(["end", "x"], p)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertLessEqual(len(r.stdout.splitlines()), 6, r.stdout)
        self.assertIn("more", r.stdout)
        self.assertNotRegex(r.stdout.replace("\n", ""), r"[\x00-\x1f\x7f]")
        r = self.run_work(["end", "x", "--apply"], p)
        self.assertLessEqual(len(r.stdout.splitlines()), 6, r.stdout)

    def test_end_refuses_when_a_folder_cannot_be_read(self):
        if os.getuid() == 0:
            self.skipTest("root reads everything")
        p, paths = self.fixture()
        locked = paths["big"] / "sub"
        locked.chmod(0)
        try:
            r = self.run_work(["end", "x", "--apply"], p)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertTrue(paths["big"].exists())
            self.assertTrue(paths["cpp"].exists())
        finally:
            locked.chmod(0o755)


class TestFinishedTask(Base):
    """(c) After `end --apply`, the base holds only summary files of the task."""

    def walk_files(self, d):
        return {str(Path(dp, n).relative_to(d)) for dp, dns, fns in os.walk(d) for n in fns + dns
                if Path(dp, n).is_symlink() or Path(dp, n).is_file()}

    def test_finished_task_leaves_only_summary_files(self):
        p = repo(self.T / "proj")
        paths = self.start("x", p)
        notes = paths["notes"]
        for name in ("design.md", "review.md", "repro/s.py", "repro/out.log", "table.csv", "summary.md",
                     "summary-table.csv"):
            write(notes / name, "data " + name)
        os.symlink(self.out, notes / "l")
        os.symlink(self.out / "o.txt", notes / "summary-link")
        write(paths["big"] / "raw.log", b"\0" * (3 << 20))
        write(paths["rust"] / "debug" / "a.o", "o")
        write(paths["cpp"] / "b.o", "o")
        out_before = snap(self.out)
        r = self.run_work(["end", "x", "--apply"], p)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        key = notes.parent.name
        self.assertEqual(self.walk_files(self.base), {f"{key}/x/summary.md", f"{key}/x/summary-table.csv"})
        self.assertEqual(sorted(os.listdir(notes)), ["summary-table.csv", "summary.md"])
        self.assertEqual(snap(self.out), out_before)
        for d in self.task_dirs(p):
            self.assertFalse(d.exists(), d)
        self.assertIn("summary.md", r.stdout)

    def test_end_keeps_other_tasks_and_other_repos_notes(self):
        p = repo(self.T / "proj")
        q = repo(self.T / "q")
        px, py = self.start("x", p), self.start("y", p)
        qx = self.start("x", q)
        for d in (px, py, qx):
            write(d["notes"] / "summary.md", "s")
            write(d["notes"] / "design.md", "d")
            write(d["big"] / "f", "f")
        py_before, qx_before = snap(py["notes"]), snap(qx["notes"])
        r = self.run_work(["end", "x", "--apply"], p)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(snap(py["notes"]), py_before)
        self.assertEqual(snap(qx["notes"]), qx_before)
        self.assertTrue((py["big"] / "f").exists())
        self.assertTrue((qx["big"] / "f").exists())
        self.assertFalse(px["big"].exists())
        self.assertFalse((px["notes"] / "design.md").exists())

    def test_start_writes_nothing_big_to_tmp(self):
        p = repo(self.T / "proj")
        paths = self.start("x", p)
        key = paths["notes"].parent.name
        self.assertEqual(set(snap(self.base)), {key, f"{key}/x"})
        for k in ("big", "rust", "cpp", "prereg"):
            self.assertTrue(str(paths[k]).startswith(str(p.resolve())), (k, paths[k]))

    def test_end_does_not_need_the_big_folders(self):
        p = repo(self.T / "proj")
        paths = self.start("x", p)
        write(paths["notes"] / "summary.md", "s")
        write(paths["notes"] / "design.md", "d")
        r = self.run_work(["end", "x", "--apply"], p)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(os.listdir(paths["notes"]), ["summary.md"])

    def test_end_dry_run_lists_the_notes_it_would_delete(self):
        p = repo(self.T / "proj")
        paths = self.start("x", p)
        write(paths["notes"] / "summary.md", "s")
        write(paths["notes"] / "design.md", "d")
        r = self.run_work(["end", "x"], p)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("design.md", r.stdout)
        self.assertEqual(sorted(os.listdir(paths["notes"])), ["design.md", "summary.md"])


class TestSweep(Base):
    """(d) The stale rule."""

    def mk(self, p, rel, days, name="f"):
        d = p / rel
        write(d / name, rel)
        age(d, days)
        return d

    def test_sweep_deletes_only_idle_gostack_folders(self):
        p = repo(self.T / "proj")
        go = [".gostack/big/a", "target/scratch/gostack-a", "build-gostack-a"]
        stay = ["build-foo", "target/scratch/mine", "target/debug", ".gostack/big/Not_Slug", ".gostack/audit",
                ".gostack/verify", ".gostack/style", ".gostack/prereg", "build-gostack-A", "target/scratch/gostack-"]
        for rel in go + stay:
            self.mk(p, rel, 2)
        write(p / ".gostack" / "big" / "README", "readme")
        age(p / ".gostack" / "big" / "README", 2)
        before = snap(p)
        r = self.run_work(["sweep", "--apply"], p, shift=SHIFT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(snap(p), {k: v for k, v in before.items() if not any(k == g or k.startswith(g + "/") for g in go)})

    def test_sweep_keeps_recent_trees(self):
        p = repo(self.T / "proj")
        fresh(self.mk(p, ".gostack/big/b", 0))
        c = self.mk(p, ".gostack/big/c", 2)
        deep = write(c / "d" / "e" / "g.txt", "deep")
        age(c, 2)
        fresh(deep)
        self.run_work(["sweep", "--apply"], p, shift=SHIFT)
        self.assertTrue((p / ".gostack/big/b").exists())
        self.assertTrue(deep.exists())

    def test_sweep_dry_run(self):
        p = repo(self.T / "proj")
        for rel in (".gostack/big/a", "target/scratch/gostack-a", "build-gostack-a"):
            self.mk(p, rel, 2)
        before = snap(p)
        r = self.run_work(["sweep"], p, shift=SHIFT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(snap(p), before)
        self.assertIn("would delete", r.stdout)
        self.assertIn(".gostack/big/a", r.stdout)

    def test_idle_limit_is_24_hours(self):
        # the files are old by mtime; only ctime (made now) decides, and the clock of the script runs 23 h or 25 h ahead
        for hours, gone in ((23, False), (25, True)):
            p = repo(self.T / f"proj{hours}")
            d = self.mk(p, ".gostack/big/a", 10)
            r = self.run_work(["sweep", "--apply"], p, shift=hours * 3600)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(d.exists(), not gone, hours)

    def test_a_copy_that_keeps_old_mtimes_is_live(self):
        # tar x, rsync -a and cp -a keep the source mtimes; the ctime shows the real time (review2 a1)
        p = repo(self.T / "proj")
        x = self.start("x", p)
        write(x["big"] / "sub" / "train.csv", "a,b\n")
        age(x["big"], 3)
        r = self.run_work(["start", "y"], p)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((x["big"] / "sub" / "train.csv").exists())
        self.assertNotIn("deleted idle", r.stdout)

    def test_a_task_that_writes_notes_is_live(self):
        p = repo(self.T / "proj")
        x, z = self.start("x", p), self.start("z", p)
        for d in (x, z):
            write(d["big"] / "f", "f")
            age(d["big"], 3)
            age(d["notes"], 3)
        write(x["notes"] / "design.md", "d")
        fresh(x["notes"])
        r = self.run_work(["start", "y"], p, shift=SHIFT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(x["big"].exists())
        self.assertFalse(z["big"].exists())

    def test_start_refreshes_the_notes_folder_too(self):
        p = repo(self.T / "proj")
        x = self.start("x", p)
        age(x["notes"], 5)
        self.start("x", p)
        self.assertGreater(x["notes"].stat().st_mtime, time.time() - 600)

    def test_resume_during_a_sweep_keeps_the_folder(self):
        # review2 a2: B scans x as idle, A resumes x while B waits in `git ls-files`, B must not delete it
        p = repo(self.T / "proj")
        x = self.start("x", p)
        write(x["big"] / "old.log", "day-old data")
        age(x["big"], 2)
        wrap = self.T / "bin"
        wrap.mkdir()
        (wrap / "git").write_text(f'#!/bin/sh\ncase "$*" in *ls-files*) sleep 2;; esac\nexec {shutil.which("git")} "$@"\n')
        (wrap / "git").chmod(0o755)
        slow = self.env({"PATH": f"{wrap}:{os.environ['PATH']}"})
        b = subprocess.Popen(self.argv(["start", "y"], SHIFT), cwd=p, env=slow, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True)
        time.sleep(1.0)  # B is inside `git ls-files` for big/x
        self.start("x", p)
        write(x["big"] / "new-result.log", "written by the resumed task")
        fresh(x["big"])  # the resumed task's writes, on the clock of B (3 days ahead)
        out, _ = b.communicate(timeout=60)
        self.assertEqual(b.returncode, 0, out)
        self.assertTrue((x["big"] / "new-result.log").exists(), out)
        self.assertTrue((x["big"] / "old.log").exists(), out)
        self.assertEqual(sorted(os.listdir(p / ".gostack" / "big")), ["x", "y"])  # no tombstone left

    def test_sweep_removes_a_stale_tombstone(self):
        p = repo(self.T / "proj")
        tomb = self.mk(p, ".gostack/big/a.del", 3)
        r = self.run_work(["sweep", "--apply"], p, shift=SHIFT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(tomb.exists())

    def test_sweep_exits_1_when_a_delete_fails(self):
        if os.getuid() == 0:
            self.skipTest("root deletes everything")
        p = repo(self.T / "proj")
        a = self.mk(p, ".gostack/big/a", 3)
        write(a / "ro" / "f", "f")
        age(a, 3)
        (a / "ro").chmod(0o555)
        try:
            r = self.run_work(["sweep", "--apply"], p, shift=SHIFT)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("could not delete", r.stdout)
            self.assertTrue((a.parent / "a.del" / "ro" / "f").exists())  # left as a tombstone; the next sweep retries
        finally:
            for ro in (a / "ro", a.parent / "a.del" / "ro"):
                if ro.exists():
                    ro.chmod(0o755)

    def test_sweep_prints_nothing_when_nothing_is_idle(self):
        p = repo(self.T / "proj")
        self.mk(p, ".gostack/big/a", 3)  # old by mtime, changed just now by ctime
        r = self.run_work(["sweep", "--apply"], p)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertTrue((p / ".gostack/big/a").exists())

    def test_start_keeps_its_own_task(self):
        p = repo(self.T / "proj")
        x = self.mk(p, ".gostack/big/x", 3)
        w = self.mk(p, ".gostack/big/w", 3)
        r = self.run_work(["start", "x"], p, shift=SHIFT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(w.exists())
        self.assertTrue((x / "f").exists())
        self.assertGreater(x.stat().st_mtime, time.time() - 600)
        self.assertIn("big/w", r.stdout)

    def test_sweep_skips_symlinks_and_tracked(self):
        p = repo(self.T / "proj")
        big = p / ".gostack" / "big"
        big.mkdir(parents=True)
        os.symlink(self.out, big / "l")
        os.utime(big / "l", (time.time() - 3 * DAY,) * 2, follow_symlinks=False)
        t = self.mk(p, ".gostack/big/t", 3)
        git(p, "add", "-f", ".gostack/big/t/f")
        out_before = snap(self.out)
        r = self.run_work(["sweep", "--apply"], p, shift=SHIFT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.islink(big / "l"))
        self.assertEqual(snap(self.out), out_before)
        self.assertTrue((t / "f").exists())
        self.assertTrue(any("not deleted" in l and ".gostack/big/t" in l for l in r.stdout.splitlines()), r.stdout)

    def test_future_mtime_is_not_idle(self):
        p = repo(self.T / "proj")
        f = self.mk(p, ".gostack/big/f", 3)
        future = time.time() + 10 * 365 * DAY
        os.utime(f / "f", (future, future))  # a future time counts as now
        self.run_work(["sweep", "--apply"], p, shift=SHIFT)
        self.assertTrue((f / "f").exists())

    def test_sweep_symlinked_group_is_skipped(self):
        p = repo(self.T / "proj")
        el = self.T / "el"
        write(el / "big" / "a" / "f", "a")
        age(el / "big" / "a", 3)
        (p / ".gostack").mkdir()
        os.symlink(el / "big", p / ".gostack" / "big")
        before = snap(el)
        r = self.run_work(["sweep", "--apply"], p, shift=SHIFT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(snap(el), before)

    def test_sweep_never_touches_other_tasks_notes(self):
        p = repo(self.T / "proj")
        paths = self.start("old", p)
        write(paths["notes"] / "design.md", "d")
        write(paths["big"] / "f", "f")
        age(paths["big"], 3)
        age(paths["notes"], 3)
        self.run_work(["sweep", "--apply"], p, shift=SHIFT)
        self.assertFalse(paths["big"].exists())
        self.assertEqual((paths["notes"] / "design.md").read_bytes(), b"d")

    def test_start_adds_ignore_lines_once(self):
        p = repo(self.T / "proj")
        paths = self.start("x", p)
        self.start("x", p)
        text = (p / ".git" / "info" / "exclude").read_text().splitlines()
        for line in (".gostack/", "/build-gostack-*/", "/target/scratch/gostack-*/"):
            self.assertEqual(text.count(line), 1, line)
        write(paths["big"] / "f", "f")
        write(paths["rust"] / "f", "f")
        write(paths["cpp"] / "f", "f")
        self.assertEqual(git(p, "status", "--porcelain"), "")

    def test_start_in_a_worktree_uses_the_common_exclude_file(self):
        p = repo(self.T / "proj")
        git(p, "worktree", "add", "-q", str(self.T / "wt"))
        wt = self.T / "wt"
        paths = self.start("x", wt)
        text = (p / ".git" / "info" / "exclude").read_text().splitlines()
        self.assertIn(".gostack/", text)
        write(paths["cpp"] / "f", "f")
        write(paths["rust"] / "f", "f")
        self.assertEqual(git(wt, "status", "--porcelain"), "")

    def test_start_refuses_a_symlinked_gostack(self):
        p = repo(self.T / "proj")
        os.symlink(self.out, p / ".gostack")
        out_before = snap(self.out)
        r = self.run_work(["start", "x"], p, shift=SHIFT)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(snap(self.out), out_before)

    def test_start_refuses_a_symlinked_big(self):
        p = repo(self.T / "proj")
        (p / ".gostack").mkdir()
        os.symlink(self.out, p / ".gostack" / "big")
        out_before = snap(self.out)
        r = self.run_work(["start", "x"], p, shift=SHIFT)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(snap(self.out), out_before)

    def test_start_refreshes_the_mtime_of_its_folder_only(self):
        p = repo(self.T / "proj")
        paths = self.start("x", p)
        age(paths["big"], 5)
        self.start("x", p)
        self.assertGreater(paths["big"].stat().st_mtime, time.time() - 600)


class TestConcurrent(Base):
    """Two runs at once delete no more than one run."""

    def big_fixture(self, name):
        p, paths = self.fixture(name)
        for i in range(40):
            for d in (paths["big"], paths["rust"], paths["cpp"]):
                write(d / f"d{i % 5}" / f"s{i % 3}" / f"f{i}", b"z" * 100)
        return p, paths

    def both(self, args, p, n=2, shift=0):
        procs = [subprocess.Popen(self.argv(args, shift), cwd=p, env=self.env(),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(n)]
        res = [(q.wait(), *q.communicate()) for q in procs]
        return res

    def test_two_ends_at_once(self):
        for i in range(6):
            p, paths = self.big_fixture(f"p{i}")
            before, out_before = snap(p), snap(self.out)
            for rc, so, se in self.both(["end", "x", "--apply"], p, 3):
                self.assertNotIn("Traceback", se)
                self.assertEqual(rc, 0, so + se)
            self.assertEqual(snap(p), self.without_task(before, p))
            self.assertEqual(snap(self.out), out_before)
            self.assertEqual(os.listdir(paths["notes"]), ["summary.md"])

    def test_two_sweeps_at_once(self):
        for i in range(6):
            p = repo(self.T / f"s{i}")
            for rel in (".gostack/big/a", "target/scratch/gostack-a", "build-gostack-a"):
                for j in range(30):
                    write(p / rel / f"d{j % 4}" / f"f{j}", "z")
                age(p / rel, 3)
            write(p / "build-foo" / "f", "foo")
            age(p / "build-foo", 3)
            before = snap(p)
            for rc, so, se in self.both(["sweep", "--apply"], p, 3, SHIFT):
                self.assertNotIn("Traceback", se)
                self.assertEqual(rc, 0, so + se)
            gone = (".gostack/big/a", "target/scratch/gostack-a", "build-gostack-a")
            self.assertEqual(snap(p), {k: v for k, v in before.items()
                                       if not any(k == g or k.startswith(g + "/") for g in gone)})


class TestRound2(Base):
    """review2.md round 2: tombstones (G1), a mount made while git runs (W1), the output cap (C1), put-back (T4)."""

    def slow_git(self):
        wrap = self.T / "bin"
        wrap.mkdir(exist_ok=True)
        (wrap / "git").write_text(f'#!/bin/sh\ncase "$*" in *ls-files*) sleep 2;; esac\nexec {shutil.which("git")} "$@"\n')
        (wrap / "git").chmod(0o755)
        return {"PATH": f"{wrap}:{os.environ['PATH']}"}

    def failed_sweep(self, p, rels):
        """Make each folder idle with a read-only subfolder, sweep +3 d: the delete fails. Returns the run."""
        for rel in rels:
            write(p / rel / "ro" / "f", "f")
            age(p / rel, 3)
            (p / rel / "ro").chmod(0o555)
        r = self.run_work(["sweep", "--apply"], p, shift=SHIFT)
        for dp, dns, _ in os.walk(p):
            for n in dns:
                os.chmod(os.path.join(dp, n), 0o755)
        return r

    def test_a_tombstone_is_git_ignored(self):
        if os.getuid() == 0:
            self.skipTest("root deletes everything")
        p = repo(self.T / "proj")
        self.start("x", p)
        shutil.rmtree(self.base)  # notes gone (reboot): only the folders count
        r = self.failed_sweep(p, ["build-gostack-x", "target/scratch/gostack-x", ".gostack/big/x"])
        self.assertIn("could not delete", r.stdout)
        self.assertEqual(git(p, "status", "--porcelain", "--untracked-files=all"), "")

    def test_a_tracked_tombstone_is_kept(self):
        if os.getuid() == 0:
            self.skipTest("root deletes everything")
        p = repo(self.T / "proj")
        rels = ["build-gostack-x", ".gostack/big/x"]
        self.failed_sweep(p, rels)
        tombs = [str(f.relative_to(p)) for rel in rels for f in (p / rel).parent.glob("*/ro/f")
                 if f.parent.parent.name != Path(rel).name]
        self.assertEqual(len(tombs), 2, tombs)
        git(p, "add", "-f", *tombs)
        git(p, "commit", "-qm", "an agent commits everything")
        r = self.run_work(["sweep", "--apply"], p, shift=SHIFT)
        self.assertEqual(git(p, "status", "--porcelain"), "", r.stdout)
        self.assertEqual(r.stdout.count("holds files that git tracks"), 2, r.stdout)

    def test_a_refused_folder_gets_no_tombstone(self):
        p = repo(self.T / "proj")
        t = write(p / ".gostack" / "big" / "t" / "f", "t")
        git(p, "add", "-f", ".gostack/big/t/f")
        age(t.parent, 3)
        self.run_work(["sweep", "--apply"], p, shift=SHIFT)
        self.assertEqual(os.listdir(p / ".gostack" / "big"), ["t"])

    def in_unshare(self, args, cwd, shift=0, name="x", delay=1):
        """Run work.py under `unshare -rm` with a slow git (2 s per ls-files); bind-mount OUT on
        <cwd>/.gostack/big/<name>/m `delay` seconds in."""
        m = cwd / ".gostack" / "big" / name / "m"
        m.mkdir()
        cmd = (f'{shlex.join(self.argv(args, shift))} & sleep {delay}; mount --bind "{self.out}" "{m}" || echo MOUNTFAIL; '
               f'wait $!')
        return subprocess.run(["unshare", "-rm", "sh", "-c", cmd], cwd=cwd, env=self.env(self.slow_git()),
                              capture_output=True, text=True, timeout=120)

    @unittest.skipUnless(can_unshare(), "unshare -rm does not work here")
    def test_sweep_does_not_delete_through_a_mount_made_while_git_runs(self):
        p = repo(self.T / "proj")
        write(p / ".gostack" / "big" / "x" / "f", "f")
        age(p / ".gostack" / "big" / "x", 3)
        out_before = snap(self.out)
        r = self.in_unshare(["sweep", "--apply"], p, SHIFT)
        self.assertNotIn("MOUNTFAIL", r.stdout)
        self.assertEqual(snap(self.out), out_before, r.stdout + r.stderr)
        self.assertIn("mount", r.stdout)
        self.assertTrue((p / ".gostack" / "big" / "x" / "f").exists())  # put back at its name

    @unittest.skipUnless(can_unshare(), "unshare -rm does not work here")
    def test_end_does_not_delete_through_a_mount_made_while_git_runs(self):
        p, paths = self.fixture()
        out_before = snap(self.out)
        r = self.in_unshare(["end", "x", "--apply"], p)
        self.assertNotIn("MOUNTFAIL", r.stdout)
        self.assertEqual(snap(self.out), out_before, r.stdout + r.stderr)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("mount", r.stdout)

    @unittest.skipUnless(can_unshare(), "unshare -rm does not work here")
    def test_sweep_does_not_delete_a_tombstone_through_a_mount_made_while_git_runs(self):
        p = repo(self.T / "proj")
        write(p / ".gostack" / "big" / "x.del" / "f", "f")
        age(p / ".gostack" / "big" / "x.del", 3)
        out_before = snap(self.out)
        r = self.in_unshare(["sweep", "--apply"], p, SHIFT, name="x.del")
        self.assertNotIn("MOUNTFAIL", r.stdout)
        self.assertEqual(snap(self.out), out_before, r.stdout + r.stderr)
        self.assertIn("mount", r.stdout)

    @unittest.skipUnless(can_unshare(), "unshare -rm does not work here")
    def test_end_does_not_delete_through_a_mount_made_after_its_scan(self):
        p, paths = self.fixture()
        out_before = snap(self.out)
        r = self.in_unshare(["end", "x", "--apply"], p, delay=3)  # big's scan is done; git runs for rust
        self.assertNotIn("MOUNTFAIL", r.stdout)
        self.assertEqual(snap(self.out), out_before, r.stdout + r.stderr)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("mount", r.stdout)

    def test_a_tombstone_next_to_its_idle_folder_is_cleared_in_one_sweep(self):
        p = repo(self.T / "proj")
        for n in ("x", "x.del"):
            write(p / ".gostack" / "big" / n / "f", n)
            age(p / ".gostack" / "big" / n, 3)
        r = self.run_work(["sweep", "--apply"], p, shift=SHIFT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(os.listdir(p / ".gostack" / "big"), [])

    def test_unreadable_mount_table_at_the_last_look_deletes_nothing(self):
        p = repo(self.T / "proj")
        a = write(p / ".gostack" / "big" / "a" / "f", "f")
        age(a.parent, 3)
        code = ("import builtins, runpy, sys, time\nt = time.time\ntime.time = lambda: t() + %d\n_o = builtins.open\n"
                "n = [0]\ndef op(f, *a, **k):\n    if f == '/proc/self/mountinfo':\n        n[0] += 1\n"
                "        if n[0] > 1: raise PermissionError(13, 'denied')\n    return _o(f, *a, **k)\n"
                "builtins.open = op\nsys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')") % SHIFT
        r = subprocess.run([sys.executable, "-c", code, str(SCRIPT), "sweep", "--apply"], cwd=p, env=self.env(),
                           capture_output=True, text=True, timeout=120)
        self.assertTrue(a.exists(), r.stdout + r.stderr)
        self.assertIn("mount table", r.stdout)
        self.assertEqual(r.returncode, 1, r.stdout)

    def idle_links(self, root, n=6):
        big = root / ".gostack" / "big"
        big.mkdir(parents=True, exist_ok=True)
        for i in range(n):
            os.symlink(self.out, big / f"l{i}")
            os.utime(big / f"l{i}", (time.time(),) * 2, follow_symlinks=False)

    def test_the_cap_does_not_hide_why_start_failed(self):
        root = repo(self.T / "root")
        self.idle_links(root)
        r = self.run_work(["start", "x"], root, base=write(self.T / "basefile", "x"), shift=SHIFT)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("gostack: refused", r.stdout)

    def test_the_cap_does_not_hide_the_reuse_warning(self):
        root = repo(self.T / "root")
        write(self.start("x", root)["notes"] / "design.md", "earlier task")
        self.idle_links(root)
        r = self.run_work(["start", "x"], root, shift=SHIFT)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("gostack: slug reused", r.stdout)

    def test_start_reports_a_tombstone_of_its_slug(self):
        if os.getuid() == 0:
            self.skipTest("root deletes everything")
        p = repo(self.T / "proj")
        self.failed_sweep(p, [".gostack/big/x"])
        before = snap(p)
        r = self.run_work(["start", "x"], p)
        self.assertEqual(r.returncode, 0, r.stdout)
        tomb = [l for l in r.stdout.splitlines() if "an earlier sweep left" in l]
        self.assertEqual(len(tomb), 1, r.stdout)
        self.assertIn(".gostack/big/x", tomb[0])
        self.assertEqual({k: v for k, v in snap(p).items() if k in before}, before)


if __name__ == "__main__":
    unittest.main()
