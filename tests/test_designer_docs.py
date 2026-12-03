"""Text wiring of the design rules: dependencies per slice, start order, length cap. Run: python3 -m unittest discover -s tests -p 'test_*.py'"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def text(rel):
    return (ROOT / rel).read_text()


def slices_item(md):
    m = re.search(r"^   - \*\*Slices\*\*:.*?(?=^   - \*\*|\Z)", md, re.S | re.M)
    assert m, "no Slices item"
    return m.group(0)


class TestDesignerDocs(unittest.TestCase):
    def test_slices_table_has_a_depends_on_and_a_shared_state_column(self):
        item = slices_item(text("agents/designer.md"))
        self.assertIn("slice | files | depends on | shared state", item)
        self.assertIn("independent only if it depends on none and shares no state", item)

    def test_slices_item_asks_for_a_start_order(self):
        item = slices_item(text("agents/designer.md"))
        self.assertIn("start order", item)
        self.assertIn("start together", item)

    def test_design_has_a_line_cap_and_an_appendix(self):
        md = text("agents/designer.md")
        self.assertIn("at most 200 lines", md)
        self.assertIn("-appendix.md", md)

    def test_reply_names_the_start_order(self):
        reply = text("agents/designer.md").split("## Reply", 1)[1]
        self.assertIn("start order", reply)

    def test_feature_flow_builds_by_the_start_order(self):
        build = text("skills/go/flows/feature.md").split("3. Build:", 1)[1].split("4. Review", 1)[0]
        self.assertIn("start order", build)
        self.assertIn("together", build)
        self.assertIn("after", build)


if __name__ == "__main__":
    unittest.main()
