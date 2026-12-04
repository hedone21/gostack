"""Text of the flow list that go writes before the first call. Run: python3 -m unittest discover -s tests -p 'test_*.py'"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GO = "skills/go/SKILL.md"
# The only text under skills/ that may name a todo or task tool.
NO_TODO = "Do not put the list in a todo or task tool, even if the session has one."
CMD = 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/flow_steps.py"'


def text(rel):
    return (ROOT / rel).read_text()


def section_3():
    m = re.search(r"^## 3\. .*?(?=^## |\Z)", text(GO), re.S | re.M)
    assert m, "no section 3"
    return m.group(0)


class TestFlowListDocs(unittest.TestCase):
    def test_the_list_is_in_the_first_reply(self):
        s3 = section_3()
        for part in ("1. In your first reply, before any tool call, write the `Goal:`, `Finish condition:`, and "
                     "`Missing:` lines (section 1). If nothing is missing, write the step list under them. "
                     "Then run the command of section 2.\n",
                     "3. After the flow Read: if something is missing, ask (section 1); after the answers, write the "
                     "goal lines and the step list before any call. If not, your next call"):
            self.assertIn(part, s3)

    def test_section_3_states_the_list(self):
        s3 = section_3()
        for part in ('The step list: copy the flow\'s lines from "Flow steps" below, unchanged, without the `[if ...]` part.',
                     "If the request already shows that a step's input does not exist or its `[if ...]` does not hold, "
                     "write that line as `<n>. n/a: <step> - <reason>`; a step skipped later gets its `n/a:` line then.",
                     "Each call passes the model and effort of its line: decide any change (principle.md section 4) "
                     "before you write the list, and write it in the line.",
                     "When a later step starts, name it in one line.", NO_TODO,
                     "- Write each skipped step once, as its own line in exactly this form: `n/a: <step> - <reason>`. "
                     "The line starts with `n/a:` (a list marker before it is fine). The report repeats these lines.",
                     "If no flow fits, build a plan from the same agents and skills. Write it as the step list, with an "
                     "agent's model and effort from the `Agents:` line, and continue.",
                     f"Flow steps (made from the flow files when this skill loads):\n\n!`{CMD}`\n\n"
                     "If this block is not a list of steps, write the step list after the flow Read instead, "
                     "before the first call."):
            self.assertIn(part, s3)

    def test_the_injected_command_never_holds_task_text(self):
        # Task text must never reach a shell: one `!` command in go, a fixed string.
        t = text(GO)
        self.assertEqual(re.findall(r"!`([^`]*)`", t), [CMD])
        self.assertNotIn("```!", t)
        self.assertEqual(re.findall(r"\$(?!\{CLAUDE_(?:PLUGIN_ROOT|SKILL_DIR)\})", t), [])

    def test_the_permission_names_only_the_injected_command(self):
        # No `:*` and no `python3:*`: another python3 command, or this one with arguments, still asks.
        front = text(GO).split("---")[1]
        self.assertEqual(re.findall(r"(?m)^allowed-tools: (.*)$", front), [f"Bash({CMD})"])

    def test_no_skill_text_fills_a_todo_tool(self):
        for f in [ROOT / "principle.md", *(ROOT / "skills").rglob("*.md"), *(ROOT / "agents").glob("*.md")]:
            rest = f.read_text().replace(NO_TODO, "")
            self.assertNotRegex(rest, r"(?i)todo|task ?list|task tool|TaskCreate|TaskUpdate", str(f.relative_to(ROOT)))

    def test_the_old_wording_is_gone(self):
        for old in ("If the session has no todo tool", "Copy the flow steps into the todo list verbatim",
                    "Show the plan in 3 lines", "Right before the call for the first step",
                    "If the call passes none, the agent file sets them", "Show it as the numbered list above"):
            found = [str(f.relative_to(ROOT)) for f in (ROOT / "skills").rglob("*.md") if old in f.read_text()]
            self.assertEqual(found, [], old)


if __name__ == "__main__":
    unittest.main()
