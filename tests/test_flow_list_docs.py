"""Text of the flow list that go writes before the first step. Run: python3 -m unittest discover -s tests -p 'test_*.py'"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GO = "skills/go/SKILL.md"
# The only text under skills/ that may name a todo or task tool.
NO_TODO = "Do not put the list in a todo or task tool, even if the session has one."


def text(rel):
    return (ROOT / rel).read_text()


def section_3():
    m = re.search(r"^## 3\. .*?(?=^## |\Z)", text(GO), re.S | re.M)
    assert m, "no section 3"
    return m.group(0)


def frontmatter(path, key):
    return re.search(rf"^{key}: (\S+)$", path.read_text().split("---")[1], re.M).group(1)


class TestFlowListDocs(unittest.TestCase):
    def test_section_3_states_the_list(self):
        s3 = section_3()
        for part in ("Right before the call for the first step", "`<n>. <step> (<who>)`",
                     "`1. Plan (general-purpose, opus, high)`", "Write a skipped step as its `n/a:` line",
                     "Update it at each step: when a later step starts, name it in one line.", NO_TODO):
            self.assertIn(part, s3)

    def test_no_skill_text_fills_a_todo_tool(self):
        for f in [ROOT / "principle.md", *(ROOT / "skills").rglob("*.md"), *(ROOT / "agents").glob("*.md")]:
            rest = f.read_text().replace(NO_TODO, "")
            self.assertNotRegex(rest, r"(?i)todo|task ?list|task tool|TaskCreate|TaskUpdate", str(f.relative_to(ROOT)))

    def test_the_old_wording_is_gone(self):
        for old in ("If the session has no todo tool", "Copy the flow steps into the todo list verbatim",
                    "Show the plan in 3 lines"):
            found = [str(f.relative_to(ROOT)) for f in (ROOT / "skills").rglob("*.md") if old in f.read_text()]
            self.assertEqual(found, [], old)
        self.assertIn("Show it as the numbered list above", text(GO))

    def test_the_agent_defaults_match_the_agent_files(self):
        m = re.search(r"If the call passes none, the agent file sets them: ([^.]+)\.", section_3())
        self.assertIsNotNone(m, "no defaults sentence")
        named, others = {}, None
        for clause in m.group(1).split(";"):
            who, model, effort = re.fullmatch(r"\s*(.+?) (\w+), (\w+)\s*", clause).groups()
            if who == "the other roles":
                others = (model, effort)
            else:
                for name in who.split(" and "):
                    named[name] = (model, effort)
        self.assertEqual(others, ("sonnet", "medium"))
        agents = {f.stem: (frontmatter(f, "model"), frontmatter(f, "effort")) for f in (ROOT / "agents").glob("*.md")}
        self.assertEqual(set(named) - set(agents), set(), "unknown agent in the sentence")
        for name, pair in agents.items():
            self.assertEqual(named.get(name, others), pair, name)


if __name__ == "__main__":
    unittest.main()
