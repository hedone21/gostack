"""Text wiring of the design rules: dependencies per slice, start order, length cap. Run: python3 -m unittest discover -s tests -p 'test_*.py'"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def text(rel):
    return (ROOT / rel).read_text()


def slices_item(md):
    m = re.search(r"^\s*- \*\*Slices\*\*:.*?(?=^\s*- \*\*|\Z)", md, re.S | re.M)
    assert m, "no Slices item"
    return m.group(0)


# R3: the rule blocks are pinned line by line. A change to a rule must also change these lines.
BUILD_LINES = [
    '- `one part`: the `gostack:tdd` skill directly. Golden tests come first. Do not send it back to the designer.',
    '- Independent slices (depend on none, change no file that another slice changes, share no state such as a GPU): start them together with the `gostack:swarm` skill, one `gostack:implementer` each. The aggregator integrates the code.',
    '- Other slices: the `gostack:tdd` skill, one at a time in the start order, each on a branch that holds the commits of the slices it depends on (merge them first if there are two), after those slices are complete. The main session creates the branches.',
    '- A design with slices but no start order goes back to the designer once; if it still has none, report to the user.',
]
DESIGNER_STEP3 = '3. Write the design to the output path, in at most 200 lines. Put only long tables and full signatures in `<name>-appendix.md` next to the design, and link the appendix from the design. Write the adversarial cases in the design file. Do not move them to the appendix. An implementer reads the parts of the appendix that its own slice needs. Include these sections:'
DESIGNER_SLICES = '- **Slices**: if the work is one part, the single line `one part` (no table, no start order); else a table slice | files | depends on | shared state, then the start order in one line (which start together, which after which). `files`: every file the slice changes. `depends on`: the slices whose changes it needs, or `none`. `shared state`: a branch, build folder, GPU, or lock that another slice also uses; `none` if empty. Only slices that depend on none, change no file that another slice changes, and share no state start together. If two slices change one file, one depends on the other.'


def build_section():
    return text("skills/go/flows/feature.md").split("3. Build:", 1)[1].split("4. Review", 1)[0]


class TestDesignerDocs(unittest.TestCase):
    def test_slices_table_has_a_depends_on_and_a_shared_state_column(self):
        item = slices_item(text("agents/designer.md"))
        self.assertIn("slice | files | depends on | shared state", item)
        self.assertIn("`files`: every file the slice changes.", item)
        self.assertIn("`depends on`: the slices whose changes it needs, or `none`.", item)

    def test_slices_item_has_a_one_part_form(self):
        item = slices_item(text("agents/designer.md"))
        self.assertIn("`one part`", item)
        self.assertIn("no table", item)
        self.assertIn("no start order", item)

    def test_slices_item_asks_for_a_start_order(self):
        item = slices_item(text("agents/designer.md"))
        self.assertIn("start order", item)
        self.assertIn("start together", item)

    def test_design_has_a_line_cap_and_an_appendix(self):
        md = text("agents/designer.md")
        self.assertIn("at most 200 lines", md)
        self.assertIn("-appendix.md", md)
        self.assertIn("only long tables and full signatures", md)
        self.assertIn("Write the adversarial cases in the design file. Do not move them to the appendix", md)
        for bad in ("never write", "non-rule", "Do not write a start order", "is the default"):
            self.assertNotIn(bad, md)

    def test_reply_names_the_start_order(self):
        reply = text("agents/designer.md").split("## Reply", 1)[1]
        self.assertIn("the start order of the slices", reply)
        self.assertNotIn("No start order", reply)

    def test_feature_flow_builds_by_the_start_order(self):
        build = build_section()
        self.assertIn("start order", build)
        self.assertIn("(depend on none, change no file that another slice changes, share no state such as a GPU): "
                      "start them together", build)
        self.assertNotIn("Ignore", build)
        self.assertNotIn("all slices together", build)

    def test_feature_flow_runs_dependent_slices_with_tdd_on_a_branch(self):
        build = build_section()
        self.assertRegex(build, r"gostack:tdd[^\n]*one at a time in the start order")
        self.assertIn("on a branch that holds the commits of the slices it depends on", build)
        self.assertIn("(merge them first if there are two), after those slices are complete.", build)
        self.assertIn("main session creates the branches", build)

    def test_one_part_design_needs_no_start_order(self):
        # R1: a one-part design has no start order. The flow must not send it back.
        self.assertIn("- `one part`: the `gostack:tdd` skill directly. Golden tests come first. "
                      "Do not send it back to the designer.", build_section())

    def test_design_with_slices_still_returns_a_missing_start_order_once(self):
        # R1: the send-back rule stays for a design with slices.
        self.assertIn("A design with slices but no start order goes back to the designer once; "
                      "if it still has none, report to the user.", build_section())

    def test_required_sentences_are_exact(self):
        # R3: check full sentences, not single words.
        item = slices_item(text("agents/designer.md"))
        for s in (
            "Only slices that depend on none, change no file that another slice changes, and share no state start together.",
            "If two slices change one file, one depends on the other.",
        ):
            self.assertIn(s, item)

    def test_no_text_cancels_the_start_order(self):
        # R3: block other words for "skip the start order" or "start all slices".
        feature = text("skills/go/flows/feature.md")
        designer = text("agents/designer.md")
        build = build_section()
        item = slices_item(designer)
        step3 = re.search(r"^3\. Write the design.*$", designer, re.M).group(0)
        for bad in ("at once", "every slice", "even if", "even a slice", "in parallel"):
            self.assertNotIn(bad, build, bad)
            self.assertNotIn(bad, item, bad)
            self.assertNotIn(bad, step3, bad)
        for md, rel in ((feature, "feature.md"), (designer, "designer.md")):
            for bad in ("Skip the start order", "skip the start order", "optional", "anywhere", "every slice"):
                self.assertNotIn(bad, md, f"{rel}: {bad}")

    def test_rule_blocks_are_pinned(self):
        # R3: a new sentence in a rule block fails, whatever the words.
        build = [l.strip() for l in build_section().splitlines() if l.strip()]
        self.assertEqual(build, BUILD_LINES)
        designer = text("agents/designer.md")
        step3 = re.search(r"^3\. Write the design.*$", designer, re.M)
        self.assertIsNotNone(step3, "no step 3")
        self.assertEqual(step3.group(0).strip(), DESIGNER_STEP3)
        self.assertEqual(" ".join(slices_item(designer).split()), DESIGNER_SLICES)

    def test_tdd_and_implementer_read_the_appendix(self):
        self.assertIn("If the design links an appendix, put its path in the brief.", text("skills/tdd/SKILL.md"))
        self.assertIn("If the design links an appendix, read the parts that your work needs.",
                      text("agents/implementer.md"))


if __name__ == "__main__":
    unittest.main()
