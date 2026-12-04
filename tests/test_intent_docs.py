"""Text wiring of the intent check before work. Run: python3 -m unittest discover -s tests -p 'test_*.py'"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GO = "skills/go/SKILL.md"
# T1: the rule sentences and strings of section 1. A change to the rule must also change these lines.
SECTION_1 = [
    "Under them, write the intent check as one line: `Missing: <items>` or `Missing: none`.",
    "Check the items in the flow's row of the table.",
    "An item is missing if it is not given and another reasonable value changes what the user gets.",
    "Given: the request, this conversation, or a loaded rule (CLAUDE.md, memory) states it; an approved proposal counts.",
    "Your own default does not fill a missing item.",
    "Do not ask about your steps, what the flow lets you choose, or what a run can settle.",
    "A thing that the request points to and that a search or a run can find (a name, an earlier conversation that is not on screen) is not missing: tell the first step to find it.",
    "If it finds several candidates or nothing, ask then.",
    "ask after you read the flow (section 3, step 3) and before any work",
    "If the tool does not exist (headless runs), ask as text and end your turn.",
    "After this, ask only at a key fork (principle.md section 1).",
    "AskUserQuestion",
    "at most 3 questions",
]
# T1b: parts of the first wording that must not come back. `a file`: a file is no source of a given value.
NOT_IN_SECTION_1 = [
    "(given | file <path> | guess)",
    "After you read the flow, check the intent",
    "a name that may mean several things",
    "and for the finish condition",
    "a file",
]
# T2: section 3. The first three come in this order.
STEP_1 = ("1. In your first reply, before any tool call, write the `Goal:`, `Finish condition:`, and `Missing:` lines "
          "(section 1). If nothing is missing, write the step list under them. Then run the command of section 2.")
STEP_2 = "2. Read the flow file"
STEP_3 = ("3. After the flow Read: if something is missing, ask (section 1); after the answers, write the goal lines and "
          "the step list before any call. If not, your next call is the")
OLD_RULES = ["ask before step 1", "Do not assume them", "If anything that the flow lists is unclear"]


def text(rel):
    return (ROOT / rel).read_text()


def section(md, number):
    m = re.search(rf"^## {number}\. .*?(?=^## |\Z)", md, re.S | re.M)
    assert m, f"no section {number}"
    return m.group(0)


def table_rows():
    """-> {flow file name: cells} of the flow table in section 3."""
    rows = {}
    for line in section(text(GO), 3).splitlines():
        m = re.search(r"\$\{CLAUDE_SKILL_DIR\}/flows/([\w-]+\.md)", line)
        if m:
            rows[m.group(1)] = [c.strip() for c in line.strip().strip("|").split("|")]
    return rows


class TestIntentDocs(unittest.TestCase):
    def test_section_1_states_the_intent_check(self):
        s1 = section(text(GO), 1)
        for sentence in SECTION_1:
            self.assertIn(sentence, s1)

    def test_section_1_drops_the_first_wording(self):
        s1 = section(text(GO), 1)
        for old in NOT_IN_SECTION_1:
            self.assertNotIn(old, s1)

    def test_section_3_asks_after_the_flow_read(self):
        s3 = section(text(GO), 3)
        for line in (STEP_1, STEP_3, "Before either, you may only make the checks that the flow or section 4 names",
                     "Do not read the user's files, search, or run anything else."):
            self.assertIn(line, s3)
        self.assertNotIn("After the intent check", s3)
        at = [s3.index(step) for step in (STEP_1, STEP_2, STEP_3)]
        self.assertEqual(at, sorted(at))

    def test_the_rule_is_in_one_place(self):
        files = [ROOT / "principle.md", *sorted((ROOT / "skills").rglob("*.md")), *sorted((ROOT / "agents").glob("*.md"))]
        for token in ("AskUserQuestion", "Missing:"):
            self.assertEqual([str(f.relative_to(ROOT)) for f in files if token in f.read_text()], [GO], token)
        for old in OLD_RULES:
            self.assertEqual([str(f.relative_to(ROOT)) for f in files if old in f.read_text()], [], old)

    def test_the_goal_lists_are_in_the_table_only(self):
        flows = sorted((ROOT / "skills/go/flows").glob("*.md"))
        self.assertEqual([f.name for f in flows if "The goal must cover" in f.read_text()], [])
        self.assertEqual(text(GO).count("The goal must cover"), 1)

    def test_each_table_row_has_a_flow_file_and_its_list(self):
        rows = table_rows()
        self.assertEqual(len(rows), 7)
        for name, cells in rows.items():
            self.assertEqual(len(cells), 3, name)
            self.assertTrue(all(cells), name)
            self.assertTrue((ROOT / "skills/go/flows" / name).is_file(), name)

    def test_document_rows_cover_what_the_reader_knows(self):
        rows = table_rows()
        self.assertIn("the reader and what they know, the occasion and the length", rows["make-doc.md"][-1])
        self.assertIn("Do not ask for a style or an outline.", rows["make-doc.md"][-1])
        self.assertIn("the reader and what they know", rows["write.md"][-1])
        self.assertIn("Choose the sources, the period, and the number of items yourself if the user does not give them.",
                      rows["investigate.md"][-1])
        self.assertNotIn("You choose the sources", rows["investigate.md"][-1])
        for flow in ("make-doc.md", "write.md"):
            self.assertNotIn("the reader and what they know", text(f"skills/go/flows/{flow}"))

    def test_experiment_asks_for_the_pass_bar(self):
        self.assertIn("the pass bar (the result that counts as good enough)", table_rows()["experiment.md"][-1])
        md = text("skills/go/flows/experiment.md")
        self.assertTrue(md.splitlines()[4].startswith("gostack deletes raw data in <big>"), md.splitlines()[4])
        step1 = next(l for l in md.splitlines() if l.startswith("1. Design:"))
        self.assertIn("the pass criteria (the pass bar in numbers)", step1)


if __name__ == "__main__":
    unittest.main()
