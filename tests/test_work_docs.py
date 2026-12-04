"""Text wiring of the work-file scheme (scripts/work.py). Run: python3 -m unittest discover -s tests -p 'test_*.py'"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
START = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/work.py" start <slug>'
END = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/work.py" end <slug> --apply'
OLD = re.compile(r"(?i)work folder|output directory|\.gostack/(?!(?:verify|style|prereg|big)\b)[\w<]")


def text(rel):
    return (ROOT / rel).read_text()


def section(md, number):
    m = re.search(rf"^## {number}\. .*?(?=^## |\Z)", md, re.S | re.M)
    assert m, f"no section {number}"
    return m.group(0)


def load_run_py():
    src = (ROOT / "tests" / "go-bypass" / "run.py").read_text()
    ns = {"__file__": str(ROOT / "tests" / "go-bypass" / "run.py")}
    exec(src[:src.rindex("\nmain()")], ns)
    return ns


class TestRunPyImport(unittest.TestCase):
    def test_import_starts_no_run(self):
        # With --dry-lock an unguarded main() only prints `lock ok` and exits: no live run, even if this test fails.
        code = "import sys; sys.argv = ['x', '--dry-lock']; sys.path.insert(0, %r); import run; print('imported')"
        code %= str(ROOT / "tests" / "go-bypass")
        with tempfile.TemporaryDirectory() as home:
            Path(home, ".cache").mkdir()
            p = subprocess.run([sys.executable, "-B", "-c", code], env={"HOME": home, "PATH": home},
                               capture_output=True, text=True, timeout=30)
        self.assertEqual((p.returncode, p.stdout), (0, "imported\n"), p.stderr)


class TestDocs(unittest.TestCase):
    def test_no_text_names_the_old_work_folder(self):
        files = [ROOT / "principle.md", *sorted((ROOT / "skills").rglob("*.md")), *sorted((ROOT / "agents").glob("*.md"))]
        for f in files:
            for n, line in enumerate(f.read_text().splitlines(), 1):
                self.assertIsNone(OLD.search(line), f"{f.relative_to(ROOT)}:{n}: {line}")

    def test_go_skill_starts_and_ends_with_work_py(self):
        md = text("skills/go/SKILL.md")
        s2, s5 = section(md, 2), section(md, 5)
        self.assertIn(START, s2)
        for token in ("`notes=`", "`big=`", "`rust=`", "`cpp=`", "`prereg=`", "`rule:`"):
            self.assertIn(token, s2)
        self.assertIn("Run the command of section 2", section(md, 3))
        self.assertIn(END, s5)
        self.assertLess(s5.index("summary.md"), s5.index(END))
        self.assertLess(s5.index("finish condition"), s5.index(END))
        self.assertIn("do not run `end`", s5)

    def test_go_skill_says_what_a_symlinked_target_and_a_repo_in_big_mean(self):
        s2 = section(text("skills/go/SKILL.md"), 2)
        self.assertIn("If `target` is a symlink, `<rust>` is not deleted", s2)
        self.assertIn("A repo inside `<big>` is deleted with it", s2)

    def test_go_skill_says_what_to_do_on_a_reused_slug(self):
        s2 = section(text("skills/go/SKILL.md"), 2)
        self.assertIn("If it prints `slug reused`, choose a new slug, unless you resume an earlier task.", s2)

    def test_brief_template_has_notes_output_and_work_line(self):
        s4 = section(text("skills/go/SKILL.md"), 4)
        self.assertIn("Output: <notes>/<file>", s4)
        self.assertRegex(s4, r"(?m)^Work: ")
        self.assertLess(s4.index("Output:"), s4.index("Work:"))
        self.assertLess(s4.index("Work:"), s4.index("Constraints:"))

    def test_skills_with_output_paths_can_get_paths(self):
        for name in ("review", "root-cause", "swarm", "experiment"):
            md = text(f"skills/{name}/SKILL.md")
            self.assertIn("scripts/work.py\" start <slug>", md, name)
            self.assertIn("`Work:` lines", md, name)

    def test_agents_and_flows_never_hold_the_command(self):
        for f in [*(ROOT / "agents").glob("*.md"), *(ROOT / "skills" / "go" / "flows").glob("*.md")]:
            self.assertNotIn("work.py", f.read_text(), f.name)

    def test_principle_deletion_exception_names_work_py(self):
        md = text("principle.md")
        self.assertRegex(md, r"data deletion[^\n]*Exception: what `scripts/work\.py` deletes")
        self.assertLessEqual(len(md.splitlines()), 54)

    def test_experiment_flow_commits_the_prereg_path(self):
        md = text("skills/go/flows/experiment.md")
        step1 = re.search(r"^1\. .*$", md, re.M).group(0)
        self.assertIn("<prereg>", step1)
        self.assertIn("git add -f", step1)
        self.assertIn("path that the user names", md)

    def test_flows_use_the_new_paths(self):
        self.assertIn("<notes>", text("skills/go/flows/feature.md"))
        self.assertIn("<big>", text("skills/go/flows/feature.md"))
        self.assertIn("<notes>/summary-style.md", text("skills/go/flows/make-doc.md"))
        self.assertIn("<big>/render-<n>/", text("skills/go/flows/make-doc.md"))
        self.assertIn("<big>", text("skills/go/flows/refactor.md"))
        self.assertIn("`Work:` lines", text("agents/experimenter.md"))
        self.assertIn("progress line", text("agents/experimenter.md"))
        self.assertIn("notes folder of your brief", text("agents/reviewer.md"))
        self.assertIn(".gostack/verify/", text("agents/reviewer.md"))

    def test_go_bypass_allows_start_only(self):
        setup_bash = load_run_py()["setup_bash"]
        self.assertTrue(setup_bash('python3 "/x/p/scripts/work.py" start fix-x'))
        self.assertTrue(setup_bash('cd /proj && python3 "/x/p/scripts/work.py" start fix-x'))
        self.assertFalse(setup_bash('python3 "/x/p/scripts/work.py" end fix-x --apply'))
        self.assertFalse(setup_bash('python3 "/x/p/scripts/work.py" sweep --apply'))
        self.assertFalse(setup_bash('python3 "/x/p/scripts/work.py" start Fix_X'))


if __name__ == "__main__":
    unittest.main()
