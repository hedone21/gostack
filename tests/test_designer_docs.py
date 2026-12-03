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

    def test_tdd_and_implementer_read_the_appendix(self):
        for rel in ("skills/tdd/SKILL.md", "agents/implementer.md"):
            md = text(rel)
            self.assertIn("appendix", md, rel)
            self.assertIn("own slice", md, rel)
            self.assertIn("one part", md, rel)
        self.assertIn("appendix path", text("skills/tdd/SKILL.md"))


if __name__ == "__main__":
    unittest.main()
