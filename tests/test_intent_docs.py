"""Text wiring of the intent check before work. Run: python3 -m unittest discover -s tests -p 'test_*.py'"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GO = "skills/go/SKILL.md"
# T1: the rule sentences and strings of section 1. A change to the rule must also change these lines.
SECTION_1 = [
    "A `guess` is missing if another reasonable value changes what the user gets.",
    "Your own default does not fill a missing item.",
    "If the tool does not exist (headless runs), ask as text and end your turn.",
    "Do not ask about your steps, what the flow lets you choose, or what a run can settle.",
    "`file <path>`: a file named in the request or this conversation states it",
    "After this, ask only at a key fork (principle.md section 1).",
    "a loaded rule (CLAUDE.md, memory), or a file that the flow has you check states it; an approved proposal counts.",
    "(given | file <path> | guess)",
    "`Missing: none`",
    "AskUserQuestion",
    "at most 3 questions",
]
OLD_RULES = ["ask before step 1", "Do not assume them", "If anything that the flow lists is unclear"]


def text(rel):
    return (ROOT / rel).read_text()


def section(md, number):
    m = re.search(rf"^## {number}\. .*?(?=^## |\Z)", md, re.S | re.M)
    assert m, f"no section {number}"
    return m.group(0)


class TestIntentDocs(unittest.TestCase):
    def test_section_1_states_the_intent_check(self):
        s1 = section(text(GO), 1)
        for sentence in SECTION_1:
            self.assertIn(sentence, s1)

    def test_section_3_puts_the_intent_check_before_the_next_call(self):
        self.assertIn("After the intent check (section 1), your next call is the AskUserQuestion call or the",
                      section(text(GO), 3))

    def test_the_rule_is_in_one_place(self):
        files = [ROOT / "principle.md", *sorted((ROOT / "skills").rglob("*.md")), *sorted((ROOT / "agents").glob("*.md"))]
        for token in ("AskUserQuestion", "Missing:"):
            self.assertEqual([str(f.relative_to(ROOT)) for f in files if token in f.read_text()], [GO], token)
        for old in OLD_RULES:
            self.assertEqual([str(f.relative_to(ROOT)) for f in files if old in f.read_text()], [], old)

    def test_document_flows_cover_what_the_reader_knows(self):
        make_doc = text("skills/go/flows/make-doc.md")
        self.assertIn("the reader and what they know, the occasion and the length", make_doc)
        self.assertIn("Do not ask for a style.", make_doc)
        self.assertIn("the reader and what they know", text("skills/go/flows/write.md"))

    def test_experiment_flow_asks_for_the_pass_bar(self):
        md = text("skills/go/flows/experiment.md")
        self.assertIn("the pass bar (the result that counts as good enough)", md.splitlines()[4])
        step1 = next(l for l in md.splitlines() if l.startswith("1. Design:"))
        self.assertIn("the pass criteria (the pass bar in numbers)", step1)


if __name__ == "__main__":
    unittest.main()
