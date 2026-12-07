"""Tests for scripts/flow_steps.py. Run: python3 -m unittest discover -s tests -p 'test_*.py'"""
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "flow_steps.py"

# A flow edit that changes a list must change this pin in the same commit.
GOLDEN = """\
diagnose.md
1. Measure (gostack:experiment; gostack:review) [if the problem is a measured number]
2. Cause (gostack:root-cause)
3. Fix (gostack:designer, opus, high; gostack:tdd; gostack:review) [if a change is needed]
4. Measure again (gostack:review) [if the problem is a measured number]
5. Gemini review (gostack:gemini-review) [if step 3 changed code]
6. Report
experiment.md
1. Design (gostack:designer, opus, high)
2. Prepare (gostack:experiment)
3. Review the script (gostack:review)
4. Run (gostack:experiment; gostack:swarm; gostack:experimenter, sonnet, medium)
5. Review the results (gostack:review)
6. Root cause (gostack:root-cause) [if the result is far from the reference and the cause is unclear]
7. Gemini review (gostack:gemini-review)
8. Report
feature.md
1. Reference (general-purpose, sonnet, medium; gostack:experiment; gostack:review) [if a reference program exists]
2. Design (gostack:designer, opus, high)
3. Build (gostack:tdd; gostack:swarm; gostack:implementer, sonnet, medium)
4. Review (gostack:review)
5. Gemini review (gostack:gemini-review)
6. Report
investigate.md
1. Search (gostack:swarm; general-purpose, sonnet, medium)
2. Run (gostack:experiment; gostack:review) [if a run can settle an open question]
3. Draft
4. Gemini review (gostack:gemini-review)
5. Report
make-doc.md
1. Plan (general-purpose, opus, medium)
2. Build (general-purpose, sonnet, medium)
3. Render
4. Check (gostack:review)
5. Report
refactor.md
1. Design (gostack:designer, opus, high)
2. Pin (gostack:implementer, sonnet, medium)
3. Change (gostack:implementer, sonnet, medium)
4. Prove equivalence (gostack:experiment; gostack:review)
5. Review (gostack:review)
6. Gemini review (gostack:gemini-review)
7. Report
write.md
1. Plan (general-purpose, opus, high)
2. Draft (general-purpose, sonnet, medium)
3. Check (gostack:review)
4. Gemini review (gostack:gemini-review)
5. Report
Agents: gostack:aggregator sonnet, medium; gostack:analyst sonnet, high; gostack:designer opus, high; \
gostack:experimenter sonnet, medium; gostack:implementer sonnet, medium; gostack:reviewer opus, high
"""

AGENTS = {"designer": ("opus", "high"), "implementer": ("sonnet", "medium")}


def run(*args):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True, text=True)


class TestRepoFlows(unittest.TestCase):
    def test_golden_output_of_the_repo_flows(self):
        r = run()
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertEqual(r.stdout, GOLDEN)

    def test_investigate_draft_is_kept_by_end(self):
        # `work.py end` keeps only the files in <notes> named summary*.
        text = (ROOT / "skills" / "go" / "flows" / "investigate.md").read_text()
        steps = dict(re.findall(r"^(\d+)\. (.*)$", text, re.M))
        path = re.search(r"`(<notes>/[^`]+)`", steps["3"])
        self.assertIsNotNone(path, steps["3"])
        self.assertTrue(Path(path[1]).name.startswith("summary"), path[1])
        self.assertIn("`gostack:gemini-review`", steps["4"])
        self.assertIn("`--path`", steps["4"])

    def test_investigate_gemini_step_rules(self):
        text = (ROOT / "skills" / "go" / "flows" / "investigate.md").read_text()
        step = dict(re.findall(r"^(\d+)\. (.*)$", text, re.M))["4"]
        for rule in ("and no other file", "a copy in `<big>`", "in place of a commit range",
                     "see the write succeed, then in a later message re-review"):
            with self.subTest(rule):
                self.assertIn(rule, step)


class TestFixtureFlows(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        (self.root / "agents").mkdir()
        (self.root / "skills" / "go" / "flows").mkdir(parents=True)
        for name, pair in AGENTS.items():
            self.agent(name, *pair)

    def agent(self, name, model, effort):
        (self.root / "agents" / f"{name}.md").write_text(
            f"---\nname: {name}\nmodel: {model}\neffort: {effort}\n---\n\nmodel: not-this\n")

    def flow(self, body):
        (self.root / "skills" / "go" / "flows" / "x.md").write_text(f"# Flow: x\n\n{body}\n")

    def lines(self, body):
        self.flow(body)
        r = run(str(self.root))
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        out = r.stdout.splitlines()
        self.assertEqual(out[0], "x.md")
        return out[1:-1]

    def test_general_purpose_agent_takes_the_model_and_effort_of_the_flow(self):
        self.assertEqual(self.lines("1. Plan: a `general-purpose` agent with `model: opus, effort: high`."),
                         ["1. Plan (general-purpose, opus, high)"])

    def test_refs_after_do_not_or_without_are_not_who(self):
        got = self.lines("3. Check: the `gostack:review` skill. Do not use the `gostack:tdd` skill.\n"
                         "4. Change: `gostack:implementer`, without the `gostack:tdd` skill.")
        self.assertEqual(got, ["3. Check (gostack:review)", "4. Change (gostack:implementer, sonnet, medium)"])

    def test_who_comes_from_the_lines_of_the_step_once_in_order(self):
        got = self.lines("1. Build: in order:\n   - the `gostack:tdd` skill.\n   - `gostack:designer`, then `gostack:tdd`.\n"
                         "2. Report: done.")
        self.assertEqual(got, ["1. Build (gostack:tdd; gostack:designer, opus, high)", "2. Report"])

    def test_a_step_without_a_label_fails(self):
        for body in ("1. If a reference program exists, in parallel:", "1. Do the plan of work: now.",
                     "1. Run `x`: now.", "1. Report the result.", "1. : now."):
            with self.subTest(body=body):
                self.flow(body)
                r = run(str(self.root))
                self.assertEqual(r.returncode, 1)
                self.assertEqual(r.stderr, "flow_steps: x.md step 1 has no label\n")

    def test_condition_is_printed_at_the_end(self):
        got = self.lines("2. Run: if a run can settle an open question, use the `gostack:experiment` skill.\n"
                         "3. Fix: if a change is needed:\n   - the `gostack:tdd` skill.")
        self.assertEqual(got, ["2. Run (gostack:experiment) [if a run can settle an open question]",
                               "3. Fix (gostack:tdd) [if a change is needed]"])

    def test_the_agent_files_set_model_and_effort(self):
        self.agent("designer", "opus", "xhigh")
        self.flow("1. Design: `gostack:designer`.")
        out = run(str(self.root)).stdout.splitlines()
        self.assertEqual(out[1:], ["1. Design (gostack:designer, opus, xhigh)",
                                   "Agents: gostack:designer opus, xhigh; gostack:implementer sonnet, medium"])


if __name__ == "__main__":
    unittest.main()
