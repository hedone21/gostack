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
    '- One part: the `gostack:tdd` skill. Golden tests come first.',
    '- Independent slices in the design: the `gostack:swarm` skill with one `gostack:implementer` per slice. The aggregator integrates the code.',
    '- All other slices: the `gostack:tdd` skill, one slice at a time, in the order of the start order.',
    '- Follow the start order of the design. Start together only the independent slices. A slice is independent when the slice depends on none, changes no file that another slice changes, and shares no state. Two slices that share state, such as a GPU, run in sequence.',
    '- Start slice B when slice A is complete and committed, if B depends on A. Build B on the branch that holds the commits of A. If B depends on two slices, merge both slices into one branch first, and build B on that branch. The main session creates the branches.',
    '- A design with the single line `one part` has no start order. Build a one-part design with the `gostack:tdd` skill directly. Do not send a one-part design back to the designer.',
    '- If a design with slices has no start order, send the design back to the designer once. If the design still has no start order, report to the user.',
]
DESIGNER_STEP3 = '3. Write the design to the output path, in at most 200 lines. Put only long tables and full signatures in `<name>-appendix.md` next to the design, and link the appendix from the design. Write the adversarial cases in the design file. Do not move them to the appendix. An implementer reads the parts of the appendix that its own slice needs. Include these sections:'
DESIGNER_SLICES = '- **Slices**: if the work is one part, write the single line `one part`. Write no table and no start order. Otherwise list the parts of the work as a table: slice | files | depends on | shared state. `files` lists every file that the slice changes. `depends on` names the slices whose changes this slice needs, or `none`. `shared state` names a branch, build folder, GPU, or lock that another slice also uses, or `none`. A slice is independent only if it depends on none, changes no file that another slice changes, and shares no state. If two slices change the same file, write that one slice depends on the other. Then write the start order in one line: which slices start together, and which start after which. Only independent slices start together.'


def build_section():
    return text("skills/go/flows/feature.md").split("3. Build:", 1)[1].split("4. Review", 1)[0]


class TestDesignerDocs(unittest.TestCase):
    def test_slices_table_has_a_depends_on_and_a_shared_state_column(self):
        item = slices_item(text("agents/designer.md"))
        self.assertIn("slice | files | depends on | shared state", item)
        m = re.search(r"independent only if[^.]*\.", item)
        self.assertIsNotNone(m, "no independence definition")
        for part in ("depends on none", "changes no file that another slice changes", "shares no state"):
            self.assertIn(part, m.group(0))
        self.assertIn("`files` lists every file", item)
        self.assertIn("same file", item)
        self.assertIn("Only independent slices start together", item)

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
        build = text("skills/go/flows/feature.md").split("3. Build:", 1)[1].split("4. Review", 1)[0]
        self.assertIn("start order", build)
        self.assertIn("together", build)
        self.assertIn("Start slice B when", build)
        self.assertIn("Start together only the independent slices", build)
        self.assertIn("shares no state", build)
        self.assertIn("in sequence", build)
        self.assertNotIn("Ignore", build)
        self.assertNotIn("all slices together", build)

    def test_feature_flow_runs_dependent_slices_with_tdd_on_a_branch(self):
        build = text("skills/go/flows/feature.md").split("3. Build:", 1)[1].split("4. Review", 1)[0]
        self.assertRegex(build, r"(?s)gostack:swarm.*independent")
        self.assertIn("one slice at a time", build)
        self.assertRegex(build, r"gostack:tdd[^\n]*one slice at a time")
        self.assertIn("Start slice B when slice A is complete and committed", build)
        self.assertIn("branch that holds the commits of A", build)
        self.assertIn("merge both slices into one branch", build)
        self.assertIn("main session creates the branches", build)
        for pron in (" its ", "after it"):
            self.assertNotIn(pron, build)

    def test_feature_flow_returns_a_missing_start_order_once(self):
        build = text("skills/go/flows/feature.md").split("3. Build:", 1)[1].split("4. Review", 1)[0]
        self.assertIn("send the design back to the designer once", build)
        self.assertIn("report to the user", build)

    def test_one_part_design_needs_no_start_order(self):
        # R1: a one-part design has no start order. The flow must not send it back.
        build = build_section()
        self.assertIn("A design with the single line `one part` has no start order.", build)
        self.assertIn("Build a one-part design with the `gostack:tdd` skill directly.", build)
        self.assertIn("Do not send a one-part design back to the designer.", build)
        self.assertNotIn("If the design has no start order", build)

    def test_design_with_slices_still_returns_a_missing_start_order_once(self):
        # R1: the send-back rule stays for a design with slices.
        build = build_section()
        self.assertIn(
            "If a design with slices has no start order, send the design back to the designer once. "
            "If the design still has no start order, report to the user.",
            build,
        )

    def test_required_sentences_are_exact(self):
        # R3: check full sentences, not single words.
        item = slices_item(text("agents/designer.md"))
        for s in (
            "A slice is independent only if it depends on none, changes no file that another slice changes, and shares no state.",
            "If two slices change the same file, write that one slice depends on the other.",
            "Only independent slices start together.",
        ):
            self.assertIn(s, item)
        lines = [l for l in build_section().splitlines() if "Follow the start order" in l]
        self.assertEqual(len(lines), 1, "need exactly one start order line")
        self.assertEqual(
            lines[0].strip(),
            "- Follow the start order of the design. Start together only the independent slices. "
            "A slice is independent when the slice depends on none, changes no file that another slice changes, "
            "and shares no state. Two slices that share state, such as a GPU, run in sequence.",
        )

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
        for rel in ("skills/tdd/SKILL.md", "agents/implementer.md"):
            md = text(rel)
            self.assertIn("appendix", md, rel)
            self.assertIn("own slice", md, rel)
            self.assertIn("one part", md, rel)
        self.assertIn("appendix path", text("skills/tdd/SKILL.md"))


if __name__ == "__main__":
    unittest.main()
